from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import jieba
from elasticsearch.helpers import bulk

from app.category_classifier import classify_page
from app.config import DATA_DIR, ES_INDEX, PAGES_JSONL
from app.search_service import get_es


LINK_SCORES_PATH = DATA_DIR / "link_scores.json"


def read_pages(path: Path = PAGES_JSONL) -> list[dict]:
    pages: list[dict] = []
    if not path.exists():
        return pages
    skipped = 0
    with path.open("r", encoding="utf-8", errors="replace") as fp:
        for line_no, line in enumerate(fp, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                skipped += 1
                continue
            if isinstance(item, dict):
                pages.append(item)
            else:
                skipped += 1
    if skipped:
        print(f"跳过非页面或无法解析的 JSONL 记录：{skipped}")
    return pages


def attach_link_scores(pages: list[dict]) -> list[dict]:
    if LINK_SCORES_PATH.exists():
        try:
            scores = json.loads(LINK_SCORES_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            scores = {}
        if scores:
            for page in pages:
                item = scores.get(page.get("url"), {})
                page["link_score"] = float(item.get("link_score", page.get("link_score") or 0.0))
                page["inlink_count"] = int(item.get("inlink_count", page.get("inlink_count") or 0))
                page["pagerank"] = float(item.get("pagerank", page.get("pagerank") or 0.0))
            print(f"已读取链接分析结果：{LINK_SCORES_PATH}")
            return pages

    inlinks: Counter[str] = Counter()
    urls = {page.get("url") for page in pages}
    for page in pages:
        for link in page.get("out_links", []) or []:
            if link in urls:
                inlinks[link] += 1
    max_in = max(inlinks.values(), default=1)
    for page in pages:
        page["link_score"] = round(inlinks[page.get("url", "")] / max_in, 4)
    return pages


def _tokenize(text: str, limit: int = 4000) -> str:
    if not text:
        return ""
    tokens = [token.strip() for token in jieba.lcut(text[:limit]) if token.strip()]
    return " ".join(tokens)


def attach_token_fields(pages: list[dict]) -> list[dict]:
    for page in pages:
        page["title_tokens"] = _tokenize(page.get("title") or "", limit=500)
        page["content_tokens"] = _tokenize(page.get("content") or "", limit=8000)
        page["anchor_tokens"] = _tokenize(page.get("anchor_text") or "", limit=2000)
        page["category"] = classify_page(
            page.get("url", ""),
            page.get("title", ""),
            page.get("content", ""),
            page.get("doc_type", "html"),
        )
        page.setdefault("click_prior_score", 0.0)
    return pages


def actions(pages: Iterable[dict]) -> Iterable[dict]:
    for page in pages:
        url = page.get("url", "")
        doc_id = hashlib.sha1(url.encode("utf-8")).hexdigest()
        yield {"_op_type": "index", "_index": ES_INDEX, "_id": doc_id, "_source": page}


def main() -> None:
    parser = argparse.ArgumentParser(description="Index pages into Elasticsearch")
    parser.add_argument("--input", type=Path, default=PAGES_JSONL, help="JSONL 输入文件，默认 data/pages.jsonl")
    args = parser.parse_args()

    es = get_es()
    if not es.ping():
        raise SystemExit("Elasticsearch 未启动，请先运行：docker compose up -d")
    if not es.indices.exists(index=ES_INDEX):
        raise SystemExit("索引不存在，请先运行：python scripts/create_index.py")

    pages = attach_token_fields(attach_link_scores(read_pages(args.input)))
    if not pages:
        raise SystemExit(f"没有可索引数据：{args.input}，可先运行 scripts/demo_data.py 或 scripts/crawl.py")

    ok, errors = bulk(es, actions(pages), stats_only=False, raise_on_error=False)
    if errors:
        print(f"索引完成但有 {len(errors)} 条错误")
    print(f"已写入 Elasticsearch：{ok} 条，输入文件：{args.input}")


if __name__ == "__main__":
    main()
