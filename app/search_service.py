from __future__ import annotations

from typing import Any

from elasticsearch import Elasticsearch
from elasticsearch.exceptions import ConnectionError as ESConnectionError

from app.category_classifier import category_match_score
from app.click_feedback import click_prior_scores
from app.config import DOCUMENT_TYPES, ELASTICSEARCH_URL, ES_INDEX
from app.database import db, now_iso
from app.models import SearchParams
from app.query_expansion import expand_query, expanded_strings
from app.query_router import QueryRoute, route_query
from app.ranking import (
    anchor_match_score,
    content_match_score,
    dynamic_final_score,
    explain_result,
    freshness_score,
    normalize_text_score,
    score_detail,
    title_match_score,
    user_profile_score,
)
from app.snippet import build_snippet
from app.user_profile import extract_profile_keywords, get_user_profile, update_user_profile


def get_es() -> Elasticsearch:
    return Elasticsearch(ELASTICSEARCH_URL, request_timeout=10)


def check_es() -> tuple[bool, str]:
    try:
        es = get_es()
        return bool(es.ping()), ""
    except Exception as exc:
        return False, str(exc)


def log_query(user_id: int | None, query: str, query_type: str, result_count: int) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO query_logs(user_id, query, query_type, timestamp, result_count) VALUES (?, ?, ?, ?, ?)",
            (user_id, query, query_type, now_iso(), result_count),
        )


def log_click(user_id: int | None, url: str, title: str | None = None) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO click_logs(user_id, url, title, timestamp) VALUES (?, ?, ?, ?)",
            (user_id, url, title, now_iso()),
        )
    if user_id and title:
        update_user_profile(user_id, extract_profile_keywords(title, limit=5), delta=0.7)


class SearchService:
    def __init__(self) -> None:
        self.es = get_es()

    def search(
        self,
        params: SearchParams,
        user: dict | None = None,
        *,
        use_expansion: bool = True,
        use_rerank: bool = True,
        use_personal: bool = True,
        use_category: bool = True,
        use_click_prior: bool = True,
        recall_size: int = 100,
    ) -> dict[str, Any]:
        route = route_query(params.q, params.query_type)
        expanded_terms = expand_query(params.q, params.query_type) if use_expansion else []
        query = self._build_query(params, route, expanded_terms)
        fetch_size = max(params.size, min(max(recall_size, params.page * params.size), 100))
        try:
            response = self.es.search(index=ES_INDEX, query=query, from_=0, size=fetch_size, highlight=self._highlight())
        except ESConnectionError as exc:
            raise RuntimeError("Elasticsearch 未启动，请先运行 docker compose up -d") from exc
        except Exception as exc:
            raise RuntimeError(f"搜索失败：{exc}") from exc

        hits = response.get("hits", {})
        max_score = hits.get("max_score") or 1.0
        profile = get_user_profile(user["id"]) if user and use_personal else {}
        hit_list = hits.get("hits", [])
        urls = [hit.get("_source", {}).get("url", "") for hit in hit_list]
        click_priors = click_prior_scores(urls) if use_click_prior else {}
        results = [
            self._format_hit(
                hit,
                max_score,
                user,
                params.q,
                expanded_terms,
                route,
                profile,
                click_priors.get(hit.get("_source", {}).get("url", ""), 0.0),
                use_rerank=use_rerank,
                use_personal=use_personal,
                use_category=use_category,
            )
            for hit in hit_list
        ]
        if use_rerank:
            results.sort(key=lambda item: item["final_score"], reverse=True)
        start = max(params.page - 1, 0) * params.size
        page_results = results[start : start + params.size]
        total = hits.get("total", {}).get("value", len(results))
        log_query(user["id"] if user else None, params.q, params.query_type, total)
        if user:
            update_user_profile(user["id"], extract_profile_keywords(params.q, expanded_strings(expanded_terms)), delta=1.0)
        return {
            "total": total,
            "results": page_results,
            "raw_query": query,
            "route": route.as_dict(),
            "expanded_terms": expanded_terms,
        }

    def _build_query(self, params: SearchParams, route: QueryRoute, expanded_terms: list[dict]) -> dict[str, Any]:
        q = (params.q or "").strip()
        filters: list[dict[str, Any]] = []
        if params.site:
            filters.append({"term": {"site.keyword": params.site}})
        if params.doc_type:
            filters.append({"term": {"doc_type.keyword": params.doc_type}})

        if params.query_type == "document":
            filters.append({"terms": {"doc_type.keyword": sorted(DOCUMENT_TYPES)}})

        if not q:
            return {"bool": {"must": {"match_all": {}}, "filter": filters}}

        if route.intent == "phrase":
            must: dict[str, Any] = {
                "multi_match": {
                    "query": q.strip('"'),
                    "type": "phrase",
                    "fields": self._weighted_fields(route),
                }
            }
            should = self._expanded_should(expanded_terms, route)
            if should:
                must = {"bool": {"must": [must], "should": should}}
        elif route.intent == "wildcard":
            pattern = q or "*"
            if not pattern.startswith("*"):
                pattern = "*" + pattern
            if not pattern.endswith("*"):
                pattern = pattern + "*"
            must = {
                "bool": {
                    "should": [
                        {"wildcard": {"title.raw": {"value": pattern, "boost": 4}}},
                        {"wildcard": {"content.raw": {"value": pattern}}},
                        {"wildcard": {"anchor_text.raw": {"value": pattern, "boost": 2}}},
                    ],
                    "minimum_should_match": 1,
                }
            }
        else:
            should = [self._multi_match(q, route, boost=1.0)]
            should.extend(self._expanded_should(expanded_terms, route))
            must = {"bool": {"should": should, "minimum_should_match": 1}}

        return {"bool": {"must": must, "filter": filters}}

    def _weighted_fields(self, route: QueryRoute) -> list[str]:
        title_boost = max(route.title_weight * 20, 1.0)
        anchor_boost = max(route.anchor_weight * 16, 1.0)
        content_boost = max(route.content_weight * 10, 1.0)
        return [
            f"title^{title_boost:.2f}",
            f"title_tokens^{max(title_boost * 0.9, 1.0):.2f}",
            f"anchor_text^{anchor_boost:.2f}",
            f"anchor_tokens^{max(anchor_boost * 0.9, 1.0):.2f}",
            f"content^{content_boost:.2f}",
            f"content_tokens^{max(content_boost * 0.9, 1.0):.2f}",
            "url^0.5",
        ]

    def _multi_match(self, q: str, route: QueryRoute, boost: float) -> dict[str, Any]:
        body: dict[str, Any] = {
            "query": q,
            "fields": self._weighted_fields(route),
            "type": "best_fields",
            "boost": boost,
        }
        if route.intent == "exact":
            body["operator"] = "and"
        return {"multi_match": body}

    def _expanded_should(self, expanded_terms: list[dict], route: QueryRoute) -> list[dict[str, Any]]:
        return [self._multi_match(str(item["term"]), route, boost=0.45 * float(item.get("weight", 0.5))) for item in expanded_terms[:5]]

    def _highlight(self) -> dict[str, Any]:
        return {
            "pre_tags": ["<mark>"],
            "post_tags": ["</mark>"],
            "fields": {"title": {}, "content": {"fragment_size": 120, "number_of_fragments": 2}, "anchor_text": {}},
        }

    def _format_hit(
        self,
        hit: dict[str, Any],
        max_score: float,
        user: dict | None,
        query_text: str,
        expanded_terms: list[dict],
        route: QueryRoute,
        profile: dict[str, float],
        click_prior_score: float,
        *,
        use_rerank: bool,
        use_personal: bool,
        use_category: bool,
    ) -> dict[str, Any]:
        src = hit.get("_source", {})
        title = src.get("title", "") or src.get("url", "")
        content = src.get("content", "") or ""
        anchor_text = src.get("anchor_text", "") or ""
        text = " ".join([title, content, anchor_text])
        raw_bm25 = hit.get("_score") or 0.0
        bm25 = normalize_text_score(raw_bm25, max_score)
        title_score = title_match_score(title, query_text, expanded_terms)
        content_score = content_match_score(content, anchor_text, query_text, expanded_terms)
        anchor_score = anchor_match_score(anchor_text, query_text, expanded_terms)
        link_score = float(src.get("link_score") or 0.0)
        fresh = freshness_score(src.get("publish_time"), src.get("crawled_at"))
        profile_score = user_profile_score(text, user.get("interests") if user and use_personal else "", profile if use_personal else {})
        category = src.get("category") or "other"
        cat_score = category_match_score(route.intent, category) if use_category else 0.0
        final = (
            dynamic_final_score(bm25, title_score, content_score, anchor_score, link_score, fresh, profile_score, cat_score, click_prior_score, route)
            if use_rerank
            else bm25
        )
        detail = score_detail(bm25, title_score, link_score, fresh, profile_score, final, content_score, anchor_score, cat_score, click_prior_score)
        explain = explain_result(
            query_text,
            title,
            content,
            anchor_text,
            link_score,
            fresh,
            profile_score,
            user.get("interests") if user else "",
            expanded_terms,
        )
        highlight = hit.get("highlight", {})
        snippet = build_snippet(content or title or anchor_text, query_text, expanded_terms)
        return {
            "id": hit.get("_id"),
            "url": src.get("url"),
            "title": (highlight.get("title") or [title])[0],
            "plain_title": title,
            "snippet": snippet,
            "site": src.get("site"),
            "doc_type": src.get("doc_type", "html"),
            "category": category,
            "publish_time": src.get("publish_time"),
            "crawled_at": src.get("crawled_at"),
            "snapshot_path": src.get("snapshot_path"),
            "source_page": src.get("source_page"),
            "link_score": link_score,
            "text_score": raw_bm25,
            "bm25_score": bm25,
            "freshness_score": fresh,
            "user_interest_score": profile_score,
            "user_profile_score": profile_score,
            "final_score": final,
            "score_detail": detail,
            "explain": explain,
            "expanded_terms": expanded_terms,
            "route_intent": route.intent,
            "click_prior_score": click_prior_score,
        }
