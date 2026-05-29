from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DATA_DIR, DOCUMENT_TYPES, PAGES_JSONL, SNAPSHOT_DIR
from app.database import db


STATS_PATH = DATA_DIR / "crawl_stats.json"


def _load_pages() -> list[dict]:
    pages: list[dict] = []
    if not PAGES_JSONL.exists():
        return pages
    with PAGES_JSONL.open("r", encoding="utf-8", errors="ignore") as fp:
        for line in fp:
            if not line.strip():
                continue
            try:
                pages.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return pages


def _valid_times(pages: list[dict]) -> list[str]:
    values: list[str] = []
    for page in pages:
        value = page.get("crawled_at") or page.get("publish_time")
        if not value:
            continue
        try:
            datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            continue
        values.append(str(value))
    return sorted(values)


def main() -> None:
    pages = _load_pages()
    sites = Counter(page.get("site") for page in pages)
    doc_types = Counter(page.get("doc_type") for page in pages)
    html_pages = [page for page in pages if page.get("doc_type", "html") == "html"]
    docs = [page for page in pages if page.get("doc_type") in DOCUMENT_TYPES]
    content_lengths = [len(page.get("content") or "") for page in pages]
    times = _valid_times(pages)
    snapshot_count = len([p for p in SNAPSHOT_DIR.glob("*") if p.is_file() and p.name != ".gitkeep"])

    stats = {
        "total_records": len(pages),
        "total_web_pages": len(html_pages),
        "total_documents": len(docs),
        "total_snapshots": snapshot_count,
        "site_counts": dict(sites.most_common()),
        "doc_type_counts": dict(doc_types.most_common()),
        "avg_content_length": round(mean(content_lengths), 2) if content_lengths else 0,
        "crawl_time_range": {"start": times[0] if times else None, "end": times[-1] if times else None},
    }

    print(f"总记录数：{stats['total_records']}")
    print(f"总网页数：{stats['total_web_pages']}")
    print(f"总文档数：{stats['total_documents']}")
    print(f"总快照数：{stats['total_snapshots']}")
    print(f"平均正文长度：{stats['avg_content_length']}")
    print(f"抓取时间范围：{stats['crawl_time_range']['start']} -> {stats['crawl_time_range']['end']}")
    print("各来源站点页面数：")
    for site, count in sites.most_common():
        print(f"  {site}: {count}")
    print("各 doc_type 数量：")
    for doc_type, count in doc_types.most_common():
        print(f"  {doc_type}: {count}")
    try:
        with db() as conn:
            q_count = conn.execute("SELECT COUNT(*) AS c FROM query_logs").fetchone()["c"]
            u_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        stats["sqlite"] = {"users": u_count, "query_logs": q_count}
        print(f"用户数：{u_count}")
        print(f"查询日志数：{q_count}")
    except Exception as exc:
        stats["sqlite_error"] = str(exc)
        print(f"SQLite 统计暂不可用：{exc}")
    STATS_PATH.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"统计结果已保存：{STATS_PATH}")


if __name__ == "__main__":
    main()
