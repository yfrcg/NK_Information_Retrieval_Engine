from __future__ import annotations

import hashlib
import posixpath
import re
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse, urlunparse

from app.config import ALLOWED_DOMAIN_SUFFIX, CRAWL_ALLOWED_SITES, CRAWL_DENY_EXTENSIONS, CRAWL_DENY_PATTERNS, DOC_EXTENSIONS


SKIP_PREFIXES = ("javascript:", "mailto:", "tel:", "data:")


def _looks_like_url_or_path(href: str) -> bool:
    lower = href.lower()
    if lower.startswith(("http://", "https://", "//", "/", "./", "../", "?")):
        return True
    if any(
        lower.endswith(ext)
        for ext in [
            ".html",
            ".htm",
            ".shtml",
            ".shtm",
            ".jsp",
            ".php",
            ".asp",
            ".aspx",
            ".pdf",
            ".doc",
            ".docx",
            ".xls",
            ".xlsx",
        ]
    ):
        return True
    # 允许 system/2023/xx.shtml 这类相对路径；纯标题文本通常没有斜杠且含空白。
    if "/" in href and not any(ch.isspace() for ch in href):
        return True
    return False


def normalize_url(href: str | None, base_url: str | None = None) -> str:
    if not href:
        return ""
    href = str(href).strip().replace("\n", "").replace("\r", "").replace("\t", "")
    href = href.rstrip("]})>")
    if not href or href == "#":
        return ""
    lower = href.lower()
    if lower.startswith(SKIP_PREFIXES) or "void(0)" in lower:
        return ""
    if not _looks_like_url_or_path(href):
        return ""

    try:
        joined = urljoin(base_url or "", href)
        joined, _fragment = urldefrag(joined)
        parsed = urlparse(joined)
    except (TypeError, ValueError):
        return ""

    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    try:
        parsed.netloc.encode("ascii")
    except UnicodeEncodeError:
        return ""
    if any(ch.isspace() for ch in parsed.netloc):
        return ""
    try:
        netloc = parsed.netloc.lower()
        path = parsed.path or "/"
        if "/../" in path or path.endswith("/.."):
            path = posixpath.normpath(path)
            if not path.startswith("/"):
                path = "/" + path
        lower_path = path.lower()
        for marker in (".htm", ".html", ".shtml", ".jsp", ".psp"):
            pos = lower_path.find(marker)
            if pos >= 0:
                tail = lower_path[pos + len(marker) :]
                if tail and not tail.startswith(("/", ";")):
                    return ""
        return urlunparse((parsed.scheme.lower(), netloc, path, "", parsed.query, ""))
    except ValueError:
        return ""


def is_allowed_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    host = parsed.netloc.lower().split(":")[0]
    domain_ok = host == ALLOWED_DOMAIN_SUFFIX or host.endswith("." + ALLOWED_DOMAIN_SUFFIX)
    if not domain_ok:
        return False
    if CRAWL_ALLOWED_SITES and host not in CRAWL_ALLOWED_SITES:
        return False
    return not is_denied_url(url)


def is_denied_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return True
    lower = url.lower()
    if any(pattern.lower() in lower for pattern in CRAWL_DENY_PATTERNS):
        return True
    deny_regexes = [
        r"news\.nankai\.edu\.cn/(nkyw|qqxy|zhxw|zttj|xwzt)/system/(201[0-9]|2020)/",
        r"/info/[^0-9/]",
        r"/info/\d+/(http|https|www\.)",
    ]
    if any(re.search(pattern, lower) for pattern in deny_regexes):
        return True
    suffix = Path(parsed.path).suffix.lower()
    return suffix in CRAWL_DENY_EXTENSIONS


def get_site(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except ValueError:
        return ""


def is_document_url(url: str) -> bool:
    try:
        return Path(urlparse(url).path).suffix.lower() in DOC_EXTENSIONS
    except ValueError:
        return False


def doc_type_from_url(url: str) -> str:
    try:
        suffix = Path(urlparse(url).path).suffix.lower().lstrip(".")
    except ValueError:
        suffix = ""
    return suffix or "html"


def safe_filename(url: str, suffix: str = ".html") -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return f"{digest}{suffix}"
