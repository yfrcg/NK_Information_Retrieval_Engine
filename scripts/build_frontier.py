from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import BASE_DIR, DEFAULT_SEEDS, PAGES_JSONL
from app.crawler.frontier import FrontierStore
from app.crawler.url_utils import get_site, is_allowed_url, is_document_url, normalize_url


COMMON_PATHS = [
    "/",
    "/index.htm",
    "/index.html",
    "/index.shtml",
    "/robots.txt",
    "/sitemap.xml",
    "/tzgg/",
    "/ggtz/",
    "/xwzx/",
    "/news/",
    "/notice/",
    "/info/",
]


def priority_for_url(url: str) -> int:
    lower = url.lower()
    if lower.endswith("robots.txt") or "sitemap" in lower:
        return 45
    if any(token in lower for token in ["/tzgg", "/ggtz", "/notice", "/xwzx", "/news", "/ywsd", "/list"]):
        return 80
    if is_document_url(url):
        return 60
    if any(token in lower for token in ["/info/", "/system/"]):
        return 55
    return 30


def read_pages(path: Path) -> tuple[set[str], list[str], Counter[str]]:
    seen_urls: set[str] = set()
    out_links: list[str] = []
    sites: Counter[str] = Counter()
    if not path.exists():
        return seen_urls, out_links, sites
    with path.open("r", encoding="utf-8", errors="ignore") as fp:
        for line in fp:
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            url = normalize_url(item.get("url", ""))
            if url:
                seen_urls.add(url)
                sites[get_site(url)] += 1
            for link in item.get("out_links", []) or []:
                normalized = normalize_url(link)
                if normalized and is_allowed_url(normalized):
                    out_links.append(normalized)
    return seen_urls, out_links, sites


def failed_info_prefixes(store: FrontierStore, threshold: int = 80) -> set[tuple[str, str]]:
    prefixes: Counter[tuple[str, str]] = Counter()
    with store.connect() as conn:
        rows = conn.execute("SELECT url FROM frontier WHERE status = 'failed'").fetchall()
    info_re = re.compile(r"^https?://([^/]+)/info/(\d+)/\d+\.htm(?:\?.*)?$")
    for row in rows:
        match = info_re.match(row["url"])
        if match:
            host, category = match.groups()
            prefixes[(host, category)] += 1
    log_dir = BASE_DIR / "logs"
    for path in log_dir.glob("crawl-*.err.log"):
        with path.open("r", encoding="utf-8", errors="ignore") as fp:
            for line in fp:
                if "404 Client Error" not in line or "ERROR request failed:" not in line:
                    continue
                url = line.split("ERROR request failed:", 1)[1].split(" (", 1)[0].strip()
                match = info_re.match(url)
                if match:
                    host, category = match.groups()
                    prefixes[(host, category)] += 1
    return {key for key, count in prefixes.items() if count >= threshold}


def _gap_and_tail_numbers(values: list[int], gap_limit: int, tail: int, max_per_group: int) -> list[int]:
    unique = sorted(set(values))
    generated: list[int] = []
    for left, right in zip(unique, unique[1:]):
        gap = right - left
        if 1 < gap <= gap_limit:
            generated.extend(range(left + 1, right))
        if len(generated) >= max_per_group:
            return generated[:max_per_group]
    if len(unique) >= 5 and unique[-1] - unique[-5] <= gap_limit * 2:
        generated.extend(range(unique[-1] + 1, unique[-1] + tail + 1))
    return generated[:max_per_group]


def pattern_candidates(
    path: Path,
    window: int = 30,
    max_candidates: int = 30000,
    blocked_info_prefixes: set[tuple[str, str]] | None = None,
) -> list[str]:
    info_groups: dict[tuple[str, str, str, str], list[int]] = {}
    system_groups: dict[tuple[str, str, str, str, str, str], list[tuple[int, int]]] = {}
    if not path.exists():
        return []

    info_re = re.compile(r"^(https?)://([^/]+)/info/(\d+)/(\d+)\.htm(?:\?.*)?$")
    system_re = re.compile(r"^(https?)://([^/]+)(/.+?/system/)(\d{4})/(\d{2})/(\d{2})/(\d+)\.shtml(?:\?.*)?$")
    with path.open("r", encoding="utf-8", errors="ignore") as fp:
        for line in fp:
            if not line.strip():
                continue
            try:
                url = json.loads(line).get("url", "")
            except json.JSONDecodeError:
                continue
            m = info_re.match(url)
            if m:
                scheme, host, cat, num = m.groups()
                info_groups.setdefault((scheme, host, cat, str(len(num))), []).append(int(num))
                continue
            m = system_re.match(url)
            if m:
                scheme, host, prefix, year, month, day, num = m.groups()
                system_groups.setdefault((scheme, host, prefix, year, month, day), []).append((int(num), len(num)))

    candidates: list[str] = []
    blocked_info_prefixes = blocked_info_prefixes or set()
    for (scheme, host, cat, width_text), values in sorted(info_groups.items(), key=lambda item: len(item[1]), reverse=True):
        if (host, cat) in blocked_info_prefixes or len(set(values)) < 5:
            continue
        width = int(width_text)
        numbers = _gap_and_tail_numbers(values, gap_limit=8, tail=min(window, 20), max_per_group=80)
        for number in numbers:
            candidates.append(f"{scheme}://{host}/info/{cat}/{number:0{width}d}.htm")
            if len(candidates) >= max_candidates:
                return list(dict.fromkeys(candidates))

    for (scheme, host, prefix, year, month, day), items in sorted(system_groups.items(), key=lambda item: len(item[1]), reverse=True):
        if len({number for number, _width in items}) < 5:
            continue
        values = [number for number, _width in items]
        width = max(width for _number, width in items)
        numbers = _gap_and_tail_numbers(values, gap_limit=5, tail=min(window, 10), max_per_group=50)
        for number in numbers:
            candidates.append(f"{scheme}://{host}{prefix}{year}/{month}/{day}/{number:0{width}d}.shtml")
            if len(candidates) >= max_candidates:
                return list(dict.fromkeys(candidates))
    return list(dict.fromkeys(candidates))


def host_entries(hosts: list[str]) -> list[str]:
    urls: list[str] = []
    for host in hosts:
        for path in COMMON_PATHS:
            normalized = normalize_url(f"https://{host}{path}")
            if normalized and is_allowed_url(normalized):
                urls.append(normalized)
    return urls


def host_from_url(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except ValueError:
        return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="从已有抓取数据构建持久化 frontier")
    parser.add_argument("--input", type=Path, default=PAGES_JSONL)
    parser.add_argument("--reset", action="store_true", help="清空旧 frontier 后重新构建")
    parser.add_argument("--site-limit", type=int, default=300, help="从已有数据中取多少个站点生成栏目入口")
    parser.add_argument("--include-fetched", action="store_true", help="把已有 pages.jsonl URL 标记为 fetched，避免重复抓")
    parser.add_argument("--pattern-expand", action="store_true", help="根据已有 info/system URL 连续编号生成候选 URL")
    parser.add_argument("--pattern-window", type=int, default=30, help="编号扩展窗口大小")
    parser.add_argument("--max-pattern-candidates", type=int, default=30000, help="最多生成多少个模式候选 URL")
    parser.add_argument("--failed-prefix-threshold", type=int, default=80, help="失败超过该阈值的 info 栏目不再生成编号候选")
    args = parser.parse_args()

    store = FrontierStore()
    blocked_prefixes = failed_info_prefixes(store, threshold=args.failed_prefix_threshold)
    if args.reset:
        store.reset()

    seen_urls, out_links, sites = read_pages(args.input)
    seed_urls = [normalize_url(url) for url in DEFAULT_SEEDS]
    seed_urls = [url for url in seed_urls if url and is_allowed_url(url)]
    seed_hosts = [host_from_url(url) for url in seed_urls if host_from_url(url)]
    top_hosts = [site for site, _count in sites.most_common(args.site_limit) if site]
    hosts = list(dict.fromkeys(seed_hosts + top_hosts))

    fetched_count = store.mark_existing_fetched(seen_urls) if args.include_fetched else 0
    pending_outlinks = [link for link in out_links if not (args.include_fetched and link in seen_urls)]
    added_outlinks = 0
    for priority in [80, 60, 55, 45, 30]:
        added_outlinks += store.add_many([url for url in pending_outlinks if priority_for_url(url) == priority], depth=1, priority=priority)

    entry_urls = host_entries(hosts)
    added_entries = store.add_many(entry_urls, depth=0, priority=35)
    added_entries += store.add_many(seed_urls, depth=0, priority=70)

    added_patterns = 0
    if args.pattern_expand:
        candidates = pattern_candidates(
            args.input,
            window=args.pattern_window,
            max_candidates=args.max_pattern_candidates,
            blocked_info_prefixes=blocked_prefixes,
        )
        candidates = [url for url in candidates if not (args.include_fetched and url in seen_urls)]
        added_patterns = store.add_many(candidates, depth=2, priority=50)

    print(f"已有 URL 数：{len(seen_urls)}")
    print(f"已有站点数：{len(sites)}")
    print(f"标记 fetched：{fetched_count}")
    print(f"新增出链 pending：{added_outlinks}")
    print(f"新增入口 pending：{added_entries}")
    print(f"新增模式候选 pending：{added_patterns}")
    print(f"跳过高失败 info 栏目数：{len(blocked_prefixes)}")
    print(f"frontier 状态：{store.stats()}")


if __name__ == "__main__":
    main()
