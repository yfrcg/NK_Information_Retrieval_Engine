from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from bs4 import BeautifulSoup

from app.crawler.url_utils import normalize_url


@dataclass
class ParsedPage:
    title: str
    content: str
    anchor_text: str
    links: list[tuple[str, str]]
    publish_time: str | None = None
    skipped_links: int = 0


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_html(html: str, base_url: str) -> ParsedPage:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "iframe"]):
        tag.decompose()

    title = _clean_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
    main = soup.find("main") or soup.find("article") or soup.body or soup
    content = _clean_text(main.get_text(" ", strip=True))

    links: list[tuple[str, str]] = []
    anchors: list[str] = []
    skipped_links = 0
    for a in soup.find_all("a"):
        try:
            href = normalize_url(a.get("href", ""), base_url=base_url)
        except Exception:
            href = ""
        text = _clean_text(a.get_text(" ", strip=True))
        if href:
            links.append((href, text))
        else:
            skipped_links += 1
        if href and text:
            anchors.append(text)

    publish_time = None
    for selector in [
        ("meta", {"property": "article:published_time"}),
        ("meta", {"name": "publishdate"}),
        ("meta", {"name": "date"}),
    ]:
        tag = soup.find(*selector)
        if tag and tag.get("content"):
            publish_time = tag.get("content")
            break

    return ParsedPage(title=title, content=content, anchor_text=" ".join(anchors), links=links, publish_time=publish_time, skipped_links=skipped_links)


def iter_seed_urls(seeds: Iterable[str]) -> list[str]:
    urls: list[str] = []
    for seed in seeds:
        normalized = normalize_url(seed)
        if normalized:
            urls.append(normalized)
    return urls
