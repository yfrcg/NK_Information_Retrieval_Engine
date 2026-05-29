from __future__ import annotations

import json
import math
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DATA_DIR
from app.models import SearchParams
from app.search_service import SearchService


EVAL_QUERIES_PATH = DATA_DIR / "eval_queries.json"
EVAL_RESULTS_PATH = DATA_DIR / "eval_results.json"

EVAL_USER = {
    "id": 0,
    "username": "eval_user",
    "interests": "科研,人工智能,计算机,教务,招生,奖学金,就业,校园生活,研究生,图书馆,推免",
}

MODES = {
    "bm25_only": {
        "use_expansion": False,
        "use_rerank": False,
        "use_personal": False,
        "use_category": False,
        "use_click_prior": False,
        "user": None,
    },
    "expansion": {
        "use_expansion": True,
        "use_rerank": False,
        "use_personal": False,
        "use_category": False,
        "use_click_prior": False,
        "user": None,
    },
    "rerank": {
        "use_expansion": True,
        "use_rerank": True,
        "use_personal": False,
        "use_category": False,
        "use_click_prior": False,
        "user": None,
    },
    "rerank_plus_category": {
        "use_expansion": True,
        "use_rerank": True,
        "use_personal": False,
        "use_category": True,
        "use_click_prior": False,
        "user": None,
    },
    "rerank_plus_personal": {
        "use_expansion": True,
        "use_rerank": True,
        "use_personal": True,
        "use_category": True,
        "use_click_prior": True,
        "user": EVAL_USER,
    },
}


def load_queries() -> list[dict]:
    if not EVAL_QUERIES_PATH.exists():
        raise SystemExit(f"评测查询文件不存在：{EVAL_QUERIES_PATH}")
    return json.loads(EVAL_QUERIES_PATH.read_text(encoding="utf-8"))


def strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "")


def relevance_grade(result: dict, item: dict) -> int:
    keywords = item.get("manual_relevant_keywords") or item.get("relevant_keywords") or item.get("keywords") or [item["query"]]
    target_category = item.get("category")
    text = " ".join(
        [
            result.get("plain_title") or "",
            strip_tags(result.get("snippet") or ""),
            result.get("url") or "",
            result.get("site") or "",
            result.get("doc_type") or "",
            result.get("category") or "",
        ]
    )
    keyword_hit = any(keyword and keyword in text for keyword in keywords)
    category_hit = bool(target_category and result.get("category") == target_category)
    if keyword_hit and category_hit:
        return 2
    if keyword_hit or category_hit:
        return 1
    return 0


def dcg(grades: list[int], k: int = 10) -> float:
    score = 0.0
    for index, grade in enumerate(grades[:k], start=1):
        score += (2**grade - 1) / math.log2(index + 1)
    return score


def metrics(results: list[dict], item: dict) -> dict:
    grades = [relevance_grade(result, item) for result in results[:10]]
    binary = [1 if grade > 0 else 0 for grade in grades]
    ideal = sorted(grades, reverse=True)
    first_hit = next((idx for idx, hit in enumerate(binary, start=1) if hit), None)
    ndcg10 = dcg(grades, 10) / max(dcg(ideal, 10), 1e-9)
    return {
        "precision_at_5": round(sum(binary[:5]) / max(min(len(results), 5), 1), 4),
        "precision_at_10": round(sum(binary[:10]) / max(min(len(results), 10), 1), 4),
        "mrr": round(1 / first_hit, 4) if first_hit else 0.0,
        "ndcg_at_10": round(ndcg10, 4),
        "top5_hits": int(sum(binary[:5])),
        "top10_hits": int(sum(binary[:10])),
    }


def evaluate_query(service: SearchService, item: dict, mode_name: str, options: dict) -> dict:
    query = item["query"]
    start = time.perf_counter()
    payload = service.search(
        SearchParams(q=query, query_type=item.get("query_type", "normal"), size=10),
        user=options["user"],
        use_expansion=options["use_expansion"],
        use_rerank=options["use_rerank"],
        use_personal=options["use_personal"],
        use_category=options["use_category"],
        use_click_prior=options["use_click_prior"],
    )
    elapsed_ms = (time.perf_counter() - start) * 1000
    results = payload.get("results", [])
    row = {
        "mode": mode_name,
        "query": query,
        "category": item.get("category"),
        "manual_relevant_keywords": item.get("manual_relevant_keywords", []),
        "expanded_terms": payload.get("expanded_terms", []),
        "route": payload.get("route", {}),
        "result_count": payload.get("total", 0),
        "returned_count": len(results),
        "response_ms": round(elapsed_ms, 2),
        "top_titles": [result.get("plain_title") for result in results[:5]],
    }
    row.update(metrics(results, item))
    return row


def summarize(rows: list[dict]) -> dict[str, dict]:
    by_mode: dict[str, list[dict]] = {}
    for row in rows:
        by_mode.setdefault(row["mode"], []).append(row)
    summary: dict[str, dict] = {}
    for mode, items in by_mode.items():
        n = max(len(items), 1)
        summary[mode] = {
            "query_count": len(items),
            "precision_at_5": round(sum(item["precision_at_5"] for item in items) / n, 4),
            "precision_at_10": round(sum(item["precision_at_10"] for item in items) / n, 4),
            "mrr": round(sum(item["mrr"] for item in items) / n, 4),
            "ndcg_at_10": round(sum(item["ndcg_at_10"] for item in items) / n, 4),
            "avg_response_ms": round(sum(item["response_ms"] for item in items) / n, 2),
            "avg_result_count": round(sum(item["result_count"] for item in items) / n, 2),
        }
    return summary


def print_markdown_table(summary: dict[str, dict]) -> None:
    print("| mode | P@5 | P@10 | MRR | NDCG@10 | avg ms | avg results |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for mode, item in summary.items():
        print(
            f"| {mode} | {item['precision_at_5']:.4f} | {item['precision_at_10']:.4f} | "
            f"{item['mrr']:.4f} | {item['ndcg_at_10']:.4f} | "
            f"{item['avg_response_ms']:.2f} | {item['avg_result_count']:.2f} |"
        )


def main() -> None:
    service = SearchService()
    queries = load_queries()
    rows: list[dict] = []
    try:
        for mode_name, options in MODES.items():
            for item in queries:
                rows.append(evaluate_query(service, item, mode_name, options))
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc

    summary = summarize(rows)
    print_markdown_table(summary)
    output = {"summary": summary, "details": rows}
    EVAL_RESULTS_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"评测结果已保存：{EVAL_RESULTS_PATH}")


if __name__ == "__main__":
    main()
