from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    id: int
    username: str
    password_hash: str
    interests: str
    created_at: str


@dataclass
class SearchParams:
    q: str
    query_type: str = "normal"
    site: Optional[str] = None
    doc_type: Optional[str] = None
    page: int = 1
    size: int = 10
