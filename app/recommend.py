from __future__ import annotations

import json
import jieba
from elasticsearch import Elasticsearch

from app.config import ES_INDEX, PAGES_JSONL
from app.database import db
from app.search_service import get_es


def suggestions(prefix: str, limit: int = 8) -> list[str]:
    prefix = (prefix or "").strip()
    candidates: list[str] = []
    with db() as conn:
        if prefix:
            rows = conn.execute(
                """
                SELECT query, COUNT(*) AS c FROM query_logs
                WHERE query LIKE ?
                GROUP BY query ORDER BY c DESC, MAX(timestamp) DESC LIMIT ?
                """,
                (prefix + "%", limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT query, COUNT(*) AS c FROM query_logs GROUP BY query ORDER BY c DESC LIMIT ?",
                (limit,),
            ).fetchall()
    candidates.extend(row["query"] for row in rows)
    return candidates[:limit]


def recommend_by_url(url: str, limit: int = 5, es: Elasticsearch | None = None) -> list[dict]:
    es = es or get_es()
    try:
        found = es.search(index=ES_INDEX, query={"term": {"url.keyword": url}}, size=1)
        hits = found.get("hits", {}).get("hits", [])
        if not hits:
            return _recommend_from_jsonl(url, limit)
        src = hits[0]["_source"]
        text = " ".join([src.get("title", ""), src.get("content", "")])
        keywords = [w for w in jieba.lcut(text) if len(w.strip()) >= 2][:20]
        if not keywords:
            return _recommend_from_jsonl(url, limit)
        response = es.search(
            index=ES_INDEX,
            query={
                "bool": {
                    "must_not": [{"term": {"url.keyword": url}}],
                    "should": [{"match": {"title": {"query": " ".join(keywords), "boost": 3}}}, {"match": {"content": " ".join(keywords)}}],
                    "minimum_should_match": 1,
                }
            },
            size=limit,
        )
        results = [
            {
                "title": hit["_source"].get("title"),
                "url": hit["_source"].get("url"),
                "site": hit["_source"].get("site"),
                "doc_type": hit["_source"].get("doc_type"),
            }
            for hit in response.get("hits", {}).get("hits", [])
        ]
        return results or _recommend_from_jsonl(url, limit)
    except Exception:
        return _recommend_from_jsonl(url, limit)


def _recommend_from_jsonl(url: str, limit: int = 5) -> list[dict]:
    """ES 推荐不可用时，用本地 pages.jsonl 做关键词重合度兜底。"""
    if not PAGES_JSONL.exists():
        return []
    pages: list[dict] = []
    with PAGES_JSONL.open("r", encoding="utf-8", errors="replace") as fp:
        for line in fp:
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                pages.append(item)
    current = next((page for page in pages if page.get("url") == url), None)
    if not current:
        return []
    current_words = {w for w in jieba.lcut(" ".join([current.get("title", ""), current.get("content", "")])) if len(w.strip()) >= 2}
    scored: list[tuple[int, dict]] = []
    for page in pages:
        if page.get("url") == url:
            continue
        words = {w for w in jieba.lcut(" ".join([page.get("title", ""), page.get("content", "")])) if len(w.strip()) >= 2}
        overlap = len(current_words & words)
        if overlap:
            scored.append((overlap, page))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {"title": page.get("title"), "url": page.get("url"), "site": page.get("site"), "doc_type": page.get("doc_type")}
        for _score, page in scored[:limit]
    ]
