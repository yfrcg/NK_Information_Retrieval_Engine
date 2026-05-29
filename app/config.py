from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = DATA_DIR / "docs"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
PAGES_JSONL = DATA_DIR / "pages.jsonl"
DB_PATH = DATA_DIR / "nku_search.db"
FRONTIER_DB_PATH = DATA_DIR / "crawl_frontier.sqlite"

ELASTICSEARCH_URL = "http://localhost:9200"
ES_INDEX = "nku_pages"

DEFAULT_SEEDS = [
    "https://news.nankai.edu.cn",
    "https://www.nankai.edu.cn",
    "https://graduate.nankai.edu.cn",
    "https://jwc.nankai.edu.cn",
    "https://lib.nankai.edu.cn",
]

ALLOWED_DOMAIN_SUFFIX = "nankai.edu.cn"
USER_AGENT = "NKU-Web-Search-Engine-HW4/1.0 (+course demo crawler)"
REQUEST_TIMEOUT = 12
DEFAULT_DELAY = 1.0

INTEREST_TAGS = [
    "科研",
    "人工智能",
    "计算机",
    "教务",
    "招生",
    "奖学金",
    "就业",
    "校园生活",
]

DOCUMENT_TYPES = {"pdf", "doc", "docx", "xls", "xlsx"}
DOC_EXTENSIONS = {f".{doc_type}" for doc_type in DOCUMENT_TYPES}

# 为空表示允许所有 nankai.edu.cn 子域；如需收紧，可填入具体站点。
CRAWL_ALLOWED_SITES: list[str] = []

CRAWL_DENY_PATTERNS = [
    "sso.nankai.edu.cn",
    "opac.nankai.edu.cn",
    "cc-backend.nankai.edu.cn",
    "cyber-backend.nankai.edu.cn",
    "study.nankai.edu.cn",
    "ennew.nankai.edu.cn",
    "ygb.nankai.edu.cn",
    "boda.nankai.edu.cn/system/site/column/news/addnews.jsp",
    "sklmcb.nankai.edu.cn/13040/list",
    "Infomation/NewsDetails.aspx",
    "frontend/information/NewsDetails.aspx",
    "/Web/News/content?id=",
    "/admin/",
    "/f/list-",
    "/_s",
    "/_s299/",
    "webvpn",
    "login",
    "_redirect",
    "logout",
]

CRAWL_DENY_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".bmp",
    ".webp",
    ".svg",
    ".ico",
    ".css",
    ".js",
    ".zip",
    ".rar",
    ".7z",
    ".ppt",
    ".pptx",
    ".mp4",
    ".mp3",
}


def ensure_dirs() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    DOCS_DIR.mkdir(exist_ok=True)
    SNAPSHOT_DIR.mkdir(exist_ok=True)
