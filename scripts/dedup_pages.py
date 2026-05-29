from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DATA_DIR, PAGES_JSONL

OUTPUT_PATH = DATA_DIR / "pages_dedup.jsonl"
REPORT_PATH = DATA_DIR / "dedup_report.json"


def normalize_url(url: str) -> str:
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return url.strip()
    query_pairs = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
    normalized = parsed._replace(
        scheme=parsed.scheme.lower(),
        netloc=parsed.netloc.lower(),
        fragment="",
        query=urlencode(sorted(query_pairs)),
    )
    text = urlunparse(normalized)
    return text.rstrip("/")


def normalize_title(title: str) -> str:
    text = re.sub(r"\s+", "", title or "").lower()
    text = re.sub(r"[^\w\u4e00-\u9fff]+", "", text)
    return text


def content_fingerprint(content: str) -> str:
    text = re.sub(r"\s+", "", content or "")
    if not text:
        return ""
    # 真实网页常带重复导航，取前后片段组合，降低完全无关页面碰撞概率。
    sample = text[:1200] + text[-800:]
    return hashlib.sha1(sample.encode("utf-8", errors="ignore")).hexdigest()


def read_pages(path: Path) -> list[dict]:
    pages: list[dict] = []
    if not path.exists():
        return pages
    with path.open("r", encoding="utf-8", errors="ignore") as fp:
        for line_no, line in enumerate(fp, start=1):
            if not line.strip():
                continue
            try:
                pages.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"跳过无法解析的 JSONL 行：{line_no}")
    return pages


def quality_score(page: dict) -> tuple[int, int, int]:
    return (
        len(page.get("content") or ""),
        len(page.get("title") or ""),
        len(page.get("out_links") or []),
    )


def deduplicate(pages: list[dict]) -> tuple[list[dict], dict]:
    by_url: dict[str, dict] = {}
    removed_by_url = 0
    for page in pages:
        key = normalize_url(page.get("url") or "")
        if not key:
            removed_by_url += 1
            continue
        old = by_url.get(key)
        if old is None or quality_score(page) > quality_score(old):
            if old is not None:
                removed_by_url += 1
            by_url[key] = page
        else:
            removed_by_url += 1

    title_seen: set[str] = set()
    hash_seen: set[str] = set()
    deduped: list[dict] = []
    removed_by_title = 0
    removed_by_content = 0

    for page in sorted(by_url.values(), key=lambda item: normalize_url(item.get("url") or "")):
        title_key = normalize_title(page.get("title") or "")
        content_key = content_fingerprint(page.get("content") or "")
        if title_key and title_key in title_seen:
            removed_by_title += 1
            continue
        if content_key and content_key in hash_seen:
            removed_by_content += 1
            continue
        if title_key:
            title_seen.add(title_key)
        if content_key:
            hash_seen.add(content_key)
        deduped.append(page)

    report = {
        "input_path": str(PAGES_JSONL),
        "output_path": str(OUTPUT_PATH),
        "input_count": len(pages),
        "output_count": len(deduped),
        "removed_total": len(pages) - len(deduped),
        "removed_by_url": removed_by_url,
        "removed_by_title": removed_by_title,
        "removed_by_content_hash": removed_by_content,
    }
    return deduped, report


def main() -> None:
    pages = read_pages(PAGES_JSONL)
    deduped, report = deduplicate(pages)
    OUTPUT_PATH.write_text(
        "\n".join(json.dumps(page, ensure_ascii=False) for page in deduped) + ("\n" if deduped else ""),
        encoding="utf-8",
    )
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
