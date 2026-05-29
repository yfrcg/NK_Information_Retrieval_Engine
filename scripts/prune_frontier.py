from __future__ import annotations

import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import BASE_DIR, FRONTIER_DB_PATH
from app.crawler.url_utils import is_allowed_url


def group_key(url: str) -> str | None:
    info = re.match(r"^https?://([^/]+)/info/(\d+)/\d+\.htm", url)
    if info:
        host, category = info.groups()
        return f"info|{host}|{category}"
    system = re.match(r"^https?://([^/]+)/([^/]+)/system/(\d{4})/\d{2}/\d{2}/\d+\.shtml", url)
    if system:
        host, section, year = system.groups()
        return f"system|{host}|{section}|{year}"
    list_page = re.match(r"^https?://([^/]+)/(.*?/)?list\d*\.htm", url)
    if list_page:
        host, parent = list_page.groups()
        return f"list|{host}|{parent or ''}"
    return None


def key_to_like(key: str) -> str | None:
    parts = key.split("|")
    if parts[0] == "info":
        return f"%://{parts[1]}/info/{parts[2]}/%"
    if parts[0] == "system":
        return f"%://{parts[1]}/{parts[2]}/system/{parts[3]}/%"
    if parts[0] == "list":
        return f"%://{parts[1]}/{parts[2]}list%"
    return None


def main() -> None:
    threshold = 5
    conn = sqlite3.connect(FRONTIER_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        failed = conn.execute("SELECT url FROM frontier WHERE status = 'failed'").fetchall()
        counts: Counter[str] = Counter()
        for row in failed:
            key = group_key(row["url"])
            if key:
                counts[key] += 1
        for path in (BASE_DIR / "logs").glob("crawl-*.err.log"):
            with path.open("r", encoding="utf-8", errors="ignore") as fp:
                for line in fp:
                    if "404 Client Error" not in line or "ERROR request failed:" not in line:
                        continue
                    url = line.split("ERROR request failed:", 1)[1].split(" (", 1)[0].strip()
                    key = group_key(url)
                    if key:
                        counts[key] += 1

        deleted = 0
        pruned_groups = []
        for key, count in counts.items():
            if count < threshold:
                continue
            like = key_to_like(key)
            if not like:
                continue
            cur = conn.execute("DELETE FROM frontier WHERE status = 'pending' AND url LIKE ?", (like,))
            deleted += cur.rowcount
            pruned_groups.append((key, count, cur.rowcount))

        denied_rows = conn.execute("SELECT url FROM frontier WHERE status = 'pending'").fetchall()
        denied_urls = [row["url"] for row in denied_rows if not is_allowed_url(row["url"])]
        for url in denied_urls:
            conn.execute("DELETE FROM frontier WHERE status = 'pending' AND url = ?", (url,))
        deleted += len(denied_urls)
        conn.commit()

        print(f"删除 pending URL：{deleted}")
        print(f"按失败分组清理：{pruned_groups[:30]}")
        print(f"按当前过滤规则清理：{len(denied_urls)}")
        rows = conn.execute("SELECT status, COUNT(*) AS c FROM frontier GROUP BY status").fetchall()
        print({row["status"]: int(row["c"]) for row in rows})
    finally:
        conn.close()


if __name__ == "__main__":
    main()
