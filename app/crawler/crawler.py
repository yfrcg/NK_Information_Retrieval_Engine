from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree

import requests
from requests import RequestException

from app.config import (
    DEFAULT_DELAY,
    DEFAULT_SEEDS,
    DOCS_DIR,
    PAGES_JSONL,
    REQUEST_TIMEOUT,
    SNAPSHOT_DIR,
    USER_AGENT,
    ensure_dirs,
)
from app.crawler.doc_extract import extract_document_text
from app.crawler.frontier import FrontierStore
from app.crawler.parser import parse_html
from app.crawler.url_utils import (
    doc_type_from_url,
    get_site,
    is_allowed_url,
    is_document_url,
    normalize_url,
    safe_filename,
)
from app.database import now_iso

logger = logging.getLogger(__name__)
OUTPUT_LOCK = threading.Lock()


def _is_sitemap_or_robots(url: str) -> bool:
    lower = url.lower().split("?", 1)[0]
    return lower.endswith("sitemap.xml") or lower.endswith("robots.txt") or "sitemap" in lower


def _priority_for_url(url: str) -> int:
    lower = url.lower()
    if _is_sitemap_or_robots(url):
        return 45
    if any(token in lower for token in ["/tzgg", "/ggtz", "/notice", "/xwzx", "/news", "/ywsd", "/list"]):
        return 80
    if is_document_url(url):
        return 60
    if any(token in lower for token in ["/info/", "/system/"]):
        return 55
    return 30


class HostRateLimiter:
    def __init__(self, delay: float) -> None:
        self.delay = delay
        self._lock = threading.Lock()
        self._last_seen: dict[str, float] = {}

    def wait(self, site: str) -> None:
        if self.delay <= 0:
            return
        with self._lock:
            now = time.monotonic()
            last = self._last_seen.get(site, 0.0)
            sleep_for = max(0.0, self.delay - (now - last))
            if sleep_for > 0:
                time.sleep(sleep_for)
            self._last_seen[site] = time.monotonic()


def _request_get(session: requests.Session, url: str, max_redirects: int = 5) -> requests.Response:
    current = url
    for _ in range(max_redirects + 1):
        response = session.get(current, timeout=REQUEST_TIMEOUT, allow_redirects=False)
        if response.status_code not in {301, 302, 303, 307, 308}:
            return response
        location = response.headers.get("Location", "")
        next_url = normalize_url(location, base_url=current)
        if not next_url or not is_allowed_url(next_url):
            raise RequestException(f"invalid or denied redirect: {current} -> {location}")
        current = next_url
    raise RequestException(f"too many redirects: {url}")


class NKUCrawler:
    def __init__(
        self,
        seeds: Iterable[str] | None = None,
        max_pages: int = 200,
        delay: float = DEFAULT_DELAY,
        output_path: Path = PAGES_JSONL,
        download_docs: bool = True,
        duration_seconds: float | None = None,
    ) -> None:
        ensure_dirs()
        self.seeds = list(seeds or DEFAULT_SEEDS)
        self.max_pages = max_pages
        self.delay = delay
        self.output_path = output_path
        self.download_docs = download_docs
        self.duration_seconds = duration_seconds
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.visited: set[str] = set()
        self.queued: set[str] = set()
        self.success_count = 0
        self.failure_count = 0
        self.skipped_invalid_links = 0
        self.failure_reasons: dict[str, int] = {}
        self.force_discovery: set[str] = set()

    def _append_records(self, records: Iterable[dict]) -> None:
        with OUTPUT_LOCK:
            with self.output_path.open("a", encoding="utf-8") as fp:
                for item in records:
                    fp.write(json.dumps(item, ensure_ascii=False) + "\n")

    def _load_existing_state(self) -> tuple[set[str], list[str], int]:
        visited: set[str] = set()
        candidates: list[str] = []
        total_records = 0
        if not self.output_path.exists():
            return visited, candidates, total_records
        try:
            with self.output_path.open("r", encoding="utf-8", errors="ignore") as fp:
                for line in fp:
                    if not line.strip():
                        continue
                    total_records += 1
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    url = normalize_url(item.get("url", ""))
                    if url:
                        visited.add(url)
                    for link in item.get("out_links", []) or []:
                        normalized = normalize_url(link)
                        if normalized and normalized not in visited and is_allowed_url(normalized):
                            candidates.append(normalized)
        except OSError as exc:
            logger.warning("failed to read existing crawl state: %s", exc)
        return visited, candidates, total_records

    def _discovery_urls_from_visited(self, limit_sites: int = 80) -> list[str]:
        paths = [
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
            "/list.htm",
            "/list.html",
            "/list.shtml",
        ]
        urls: list[str] = []
        hosts: list[str] = []
        seen_hosts: set[str] = set()
        for url in sorted(self.visited):
            try:
                from urllib.parse import urlparse

                parsed = urlparse(url)
            except Exception:
                continue
            host = parsed.netloc.lower()
            if host and host not in seen_hosts:
                hosts.append(host)
                seen_hosts.add(host)
            if len(hosts) >= limit_sites:
                break
        for host in hosts:
            for path in paths:
                candidate = normalize_url(f"https://{host}{path}")
                if candidate and is_allowed_url(candidate):
                    urls.append(candidate)
        for seed in self.seeds:
            normalized = normalize_url(seed)
            if normalized and is_allowed_url(normalized):
                urls.append(normalized)
        return list(dict.fromkeys(urls))

    def _record_failure(self, category: str, url: str, exc: Exception) -> None:
        self.failure_count += 1
        self.failure_reasons[category] = self.failure_reasons.get(category, 0) + 1
        logger.error("%s failed: %s (%s)", category, url, exc)

    def run(self) -> int:
        queue: deque[str] = deque()
        existing_urls, existing_candidates, existing_records = self._load_existing_state()
        self.visited.update(existing_urls)
        for url in existing_candidates:
            if url not in self.visited and url not in self.queued:
                queue.append(url)
                self.queued.add(url)
        for seed in self.seeds:
            url = normalize_url(seed)
            if url and url not in self.visited and is_allowed_url(url):
                queue.append(url)
                self.queued.add(url)
        if not queue:
            for url in self._discovery_urls_from_visited():
                queue.append(url)
                self.queued.add(url)
                self.force_discovery.add(url)
        logger.info("resume state: existing_records=%s visited_urls=%s initial_queue=%s", existing_records, len(self.visited), len(queue))

        count = 0
        started_at = time.monotonic()
        while queue and count < self.max_pages:
            if self.duration_seconds and time.monotonic() - started_at >= self.duration_seconds:
                logger.info("crawl duration reached: %.1f seconds", self.duration_seconds)
                break
            url = queue.popleft()
            self.queued.discard(url)
            if (url in self.visited and url not in self.force_discovery) or not is_allowed_url(url):
                continue
            self.force_discovery.discard(url)
            self.visited.add(url)
            try:
                record, links, skipped_links = self.fetch_one(url)
                self.skipped_invalid_links += skipped_links
                if record:
                    self._append_records([record])
                    count += 1
                    self.success_count += 1
                    if self.success_count % 100 == 0:
                        logger.info("crawl progress: new_success=%s queue=%s failures=%s", self.success_count, len(queue), self.failure_count)
                for link, _anchor in links:
                    if link not in self.visited and link not in self.queued and is_allowed_url(link):
                        queue.append(link)
                        self.queued.add(link)
            except RequestException as exc:
                self._record_failure("request", url, exc)
            except ValueError as exc:
                self._record_failure("url_parse", url, exc)
            except Exception as exc:
                self._record_failure("parse_or_unknown", url, exc)
            time.sleep(self.delay)
        self._print_summary()
        return count

    def _print_summary(self) -> None:
        total_records = 0
        if self.output_path.exists():
            try:
                with self.output_path.open("r", encoding="utf-8", errors="ignore") as fp:
                    total_records = sum(1 for line in fp if line.strip())
            except OSError:
                total_records = 0
        logger.info(
            "crawl summary: success=%s failure=%s skipped_invalid_links=%s pages_jsonl_records=%s",
            self.success_count,
            self.failure_count,
            self.skipped_invalid_links,
            total_records,
        )
        if self.failure_reasons:
            logger.info("failure reasons: %s", self.failure_reasons)
        print(f"成功抓取数量：{self.success_count}")
        print(f"失败数量：{self.failure_count}")
        print(f"跳过非法链接数量：{self.skipped_invalid_links}")
        print(f"当前 pages.jsonl 总记录数：{total_records}")
        if self.failure_reasons:
            print(f"失败原因统计：{self.failure_reasons}")

    def fetch_one(self, url: str) -> tuple[dict | None, list[tuple[str, str]], int]:
        if is_document_url(url):
            return self.fetch_document(url, source_page=None), [], 0

        response = _request_get(self.session, url)
        response.raise_for_status()
        final_url = normalize_url(response.url)
        if final_url and not is_allowed_url(final_url):
            logger.info("skip redirected external or denied url: %s -> %s", url, final_url)
            return None, [], 0
        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type and "<html" not in response.text[:500].lower():
            return None, [], 0

        response.encoding = response.encoding or response.apparent_encoding
        html = response.text
        snapshot_name = safe_filename(url, ".html")
        snapshot_path = SNAPSHOT_DIR / snapshot_name
        snapshot_path.write_text(html, encoding="utf-8", errors="ignore")

        parsed = parse_html(html, url)
        doc_links: list[tuple[str, str]] = []
        page_links: list[tuple[str, str]] = []
        for link, anchor in parsed.links:
            if not is_allowed_url(link):
                continue
            if is_document_url(link):
                doc_links.append((link, anchor))
            else:
                page_links.append((link, anchor))

        record = {
            "url": url,
            "title": parsed.title or url,
            "content": parsed.content,
            "anchor_text": parsed.anchor_text,
            "out_links": [link for link, _ in page_links + doc_links],
            "site": get_site(url),
            "doc_type": "html",
            "publish_time": parsed.publish_time,
            "crawled_at": now_iso(),
            "snapshot_path": str(snapshot_path.relative_to(Path.cwd())) if snapshot_path.is_relative_to(Path.cwd()) else str(snapshot_path),
            "source_page": None,
            "link_score": 0.0,
        }

        document_records = []
        for doc_url, anchor in doc_links[:10]:
            doc_record = self.fetch_document(doc_url, source_page=url, anchor_text=anchor)
            if doc_record:
                document_records.append(doc_record)
        if document_records:
            self._append_records(document_records)

        return record, page_links, parsed.skipped_links

    def fetch_document(self, url: str, source_page: str | None, anchor_text: str = "") -> dict | None:
        doc_type = doc_type_from_url(url)
        crawled_at = now_iso()
        title = Path(url.split("?")[0]).name or url
        local_path = ""
        content = anchor_text
        if self.download_docs:
            try:
                response = _request_get(self.session, url)
                response.raise_for_status()
                filename = safe_filename(url, "." + doc_type)
                path = DOCS_DIR / filename
                path.write_bytes(response.content)
                local_path = str(path.relative_to(Path.cwd())) if path.is_relative_to(Path.cwd()) else str(path)
                content = extract_document_text(path, doc_type) or anchor_text
            except Exception as exc:
                logger.warning("document download or parse failed: %s %s", url, exc)
                content = anchor_text

        return {
            "url": url,
            "title": title,
            "content": content,
            "anchor_text": anchor_text,
            "out_links": [],
            "site": get_site(url),
            "doc_type": doc_type,
            "publish_time": None,
            "crawled_at": crawled_at,
            "snapshot_path": local_path,
            "source_page": source_page,
            "link_score": 0.0,
        }


class FrontierCrawler:
    def __init__(
        self,
        max_pages: int = 1000,
        workers: int = 8,
        per_host_delay: float = DEFAULT_DELAY,
        output_path: Path = PAGES_JSONL,
        duration_seconds: float | None = None,
    ) -> None:
        self.max_pages = max_pages
        self.workers = max(1, workers)
        self.output_path = output_path
        self.duration_seconds = duration_seconds
        self.frontier = FrontierStore()
        self.frontier.requeue_stale()
        self.rate_limiter = HostRateLimiter(per_host_delay)
        self.success_count = 0
        self.failure_count = 0
        self.skipped_count = 0
        self.discovered_count = 0
        self._count_lock = threading.Lock()

    def _extract_discovery_links(self, url: str, text: str) -> list[str]:
        if url.lower().endswith("robots.txt"):
            links = []
            for line in text.splitlines():
                if line.lower().startswith("sitemap:"):
                    links.append(normalize_url(line.split(":", 1)[1].strip()))
            return [link for link in links if link]

        found: list[str] = []
        try:
            root = ElementTree.fromstring(text.encode("utf-8"))
            for elem in root.iter():
                if elem.tag.lower().endswith("loc") and elem.text:
                    normalized = normalize_url(elem.text.strip())
                    if normalized:
                        found.append(normalized)
        except ElementTree.ParseError:
            for match in re.findall(r"https?://[^\s<>'\"]+", text):
                normalized = normalize_url(match)
                if normalized:
                    found.append(normalized)
        return found

    def _process_discovery_file(self, url: str) -> int:
        session = requests.Session()
        session.headers.update({"User-Agent": USER_AGENT})
        response = _request_get(session, url)
        response.raise_for_status()
        response.encoding = response.encoding or response.apparent_encoding
        links = self._extract_discovery_links(url, response.text)
        added = 0
        for link in links:
            if is_allowed_url(link):
                added += self.frontier.add_url(link, depth=0, priority=_priority_for_url(link))
        return added

    def _crawl_one(self, item_url: str, depth: int, site: str) -> int:
        if not is_allowed_url(item_url):
            self.frontier.mark_skipped(item_url, "denied by crawl rules")
            return 0
        self.rate_limiter.wait(site)
        if _is_sitemap_or_robots(item_url):
            try:
                added = self._process_discovery_file(item_url)
                self.frontier.mark_fetched(item_url)
                with self._count_lock:
                    self.discovered_count += added
                return 0
            except Exception as exc:
                self.frontier.mark_failed(item_url, str(exc), retry_limit=0)
                with self._count_lock:
                    self.failure_count += 1
                logger.error("discovery failed: %s (%s)", item_url, exc)
                return 0

        crawler = NKUCrawler(max_pages=1, delay=0, output_path=self.output_path)
        try:
            record, links, skipped_links = crawler.fetch_one(item_url)
            added = 0
            for link, _anchor in links:
                if is_allowed_url(link):
                    added += self.frontier.add_url(link, depth=depth + 1, priority=_priority_for_url(link))
            if record:
                crawler._append_records([record])
                with self._count_lock:
                    self.success_count += 1
                    self.skipped_count += skipped_links
                    self.discovered_count += added
                self.frontier.mark_fetched(item_url)
                return 1
            self.frontier.mark_skipped(item_url, "no indexable record")
            with self._count_lock:
                self.skipped_count += skipped_links
                self.discovered_count += added
            return 0
        except RequestException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            retry_limit = 0 if status_code in {403, 404, 410} else 2
            self.frontier.mark_failed(item_url, str(exc), retry_limit=retry_limit)
            with self._count_lock:
                self.failure_count += 1
            logger.error("request failed: %s (%s)", item_url, exc)
            return 0
        except Exception as exc:
            self.frontier.mark_failed(item_url, str(exc))
            with self._count_lock:
                self.failure_count += 1
            logger.error("crawl failed: %s (%s)", item_url, exc)
            return 0

    def run(self) -> int:
        started_at = time.monotonic()
        futures: set[Future[int]] = set()
        submitted = 0
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            while submitted < self.max_pages:
                if self.duration_seconds and time.monotonic() - started_at >= self.duration_seconds:
                    logger.info("frontier crawl duration reached: %.1f seconds", self.duration_seconds)
                    break
                while len(futures) < self.workers and submitted < self.max_pages:
                    item = self.frontier.claim_next()
                    if not item:
                        break
                    futures.add(pool.submit(self._crawl_one, item.url, item.depth, item.site))
                    submitted += 1
                if not futures:
                    break
                done, futures = wait(futures, timeout=1.0, return_when=FIRST_COMPLETED)
                for future in done:
                    future.result()
                if self.success_count and self.success_count % 200 == 0:
                    logger.info(
                        "frontier progress: success=%s submitted=%s failures=%s discovered=%s stats=%s",
                        self.success_count,
                        submitted,
                        self.failure_count,
                        self.discovered_count,
                        self.frontier.stats(),
                    )

        for future in futures:
            future.cancel()
        stats = self.frontier.stats()
        print(f"成功抓取数量：{self.success_count}")
        print(f"失败数量：{self.failure_count}")
        print(f"跳过/非正文数量：{self.skipped_count}")
        print(f"新增 frontier URL：{self.discovered_count}")
        print(f"frontier 状态：{stats}")
        return self.success_count


def crawl(
    max_pages: int = 200,
    delay: float = DEFAULT_DELAY,
    seeds: Iterable[str] | None = None,
    duration_seconds: float | None = None,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    return NKUCrawler(seeds=seeds, max_pages=max_pages, delay=delay, duration_seconds=duration_seconds).run()


def crawl_with_frontier(
    max_pages: int = 1000,
    workers: int = 8,
    per_host_delay: float = DEFAULT_DELAY,
    duration_seconds: float | None = None,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    return FrontierCrawler(
        max_pages=max_pages,
        workers=workers,
        per_host_delay=per_host_delay,
        duration_seconds=duration_seconds,
    ).run()
