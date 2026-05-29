from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DATA_DIR, PAGES_JSONL
from app.crawler.url_utils import normalize_url


OUTPUT_PATH = DATA_DIR / "pages_dedup.jsonl"


def canonical_url(url: str) -> str:
    normalized = normalize_url(url)
    if not normalized:
        return url.strip()
    lower = normalized.lower()
    for suffix in ("/index.shtml", "/index.html", "/index.htm"):
        if lower.endswith(suffix):
            return normalized[: -len(suffix)] + "/"
    if normalized.endswith("/") and normalized.count("/") > 2:
        return normalized.rstrip("/")
    return normalized


def read_pages(path: Path) -> list[dict]:
    pages: list[dict] = []
    if not path.exists():
        return pages
    skipped = 0
    with path.open("r", encoding="utf-8", errors="replace") as fp:
        for line in fp:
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


def choose_better(old: dict, new: dict) -> dict:
    old_len = len(old.get("content") or "")
    new_len = len(new.get("content") or "")
    if new_len > old_len:
        return new
    if new_len == old_len and str(new.get("crawled_at") or "") > str(old.get("crawled_at") or ""):
        return new
    return old


def deduplicate(pages: list[dict]) -> list[dict]:
    by_url: dict[str, dict] = {}
    for page in pages:
        key = canonical_url(page.get("url", ""))
        if not key:
            continue
        page["url"] = key
        if key in by_url:
            by_url[key] = choose_better(by_url[key], page)
        else:
            by_url[key] = page
    urls = set(by_url)
    for page in by_url.values():
        links = []
        for link in page.get("out_links") or []:
            canonical = canonical_url(link)
            if canonical in urls and canonical not in links:
                links.append(canonical)
        page["out_links"] = links
    return list(by_url.values())


def write_jsonl(path: Path, pages: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as fp:
        for page in pages:
            fp.write(json.dumps(page, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Deduplicate data/pages.jsonl by canonical URL")
    parser.add_argument("--input", type=Path, default=PAGES_JSONL)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--in-place", action="store_true", help="backup pages.jsonl then replace it with deduplicated output")
    args = parser.parse_args()

    pages = read_pages(args.input)
    deduped = deduplicate(pages)
    output = args.input if args.in_place else args.output
    if args.in_place and args.input.exists():
        backup = args.input.with_suffix(f".backup-{datetime.now().strftime('%Y%m%d%H%M%S')}.jsonl")
        shutil.copy2(args.input, backup)
        print(f"已备份原始数据：{backup}")
    write_jsonl(output, deduped)
    print(f"去重前：{len(pages)}")
    print(f"去重后：{len(deduped)}")
    print(f"输出文件：{output}")


if __name__ == "__main__":
    main()
