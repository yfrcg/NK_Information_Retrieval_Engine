from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jieba

from app.config import DATA_DIR


SYNONYM_PATH = DATA_DIR / "domain_synonyms.json"


def load_synonyms(path: Path = SYNONYM_PATH) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _entries(values: Any) -> list[dict[str, float | str]]:
    if not isinstance(values, list):
        return []
    entries: list[dict[str, float | str]] = []
    for value in values:
        if isinstance(value, str):
            entries.append({"term": value, "weight": 0.5})
        elif isinstance(value, dict) and value.get("term"):
            entries.append({"term": str(value["term"]), "weight": float(value.get("weight", 0.5))})
    return entries


def expand_query(
    query: str,
    query_type: str = "normal",
    max_terms: int = 5,
    synonyms: dict[str, Any] | None = None,
) -> list[dict[str, float | str]]:
    q = (query or "").strip().strip('"')
    if not q or query_type in {"wildcard", "phrase"} or "*" in q or "?" in q:
        return []

    synonyms = synonyms if synonyms is not None else load_synonyms()
    no_expand = set(synonyms.get("no_expand", [])) if isinstance(synonyms.get("no_expand"), list) else set()
    if q in no_expand:
        return []

    tokens = {token for token in jieba.lcut(q) if token.strip()}
    terms: list[dict[str, float | str]] = []

    for key, values in synonyms.items():
        if key == "no_expand" or key in no_expand:
            continue
        if key in q or key in tokens:
            for entry in _entries(values):
                term = str(entry["term"])
                if term != q and term not in [str(item["term"]) for item in terms]:
                    terms.append({"term": term, "weight": max(0.0, min(float(entry["weight"]), 1.0))})
                if len(terms) >= max_terms:
                    return terms

    for key, values in synonyms.items():
        if key == "no_expand" or key in no_expand:
            continue
        entries = _entries(values)
        if q in [str(entry["term"]) for entry in entries]:
            if key != q and key not in [str(item["term"]) for item in terms]:
                terms.append({"term": key, "weight": 0.55})
            for entry in entries:
                term = str(entry["term"])
                if term != q and term not in [str(item["term"]) for item in terms]:
                    terms.append({"term": term, "weight": max(0.0, min(float(entry["weight"]), 1.0))})
                if len(terms) >= max_terms:
                    return terms

    return terms[:max_terms]


def expanded_strings(expanded_terms: list[dict[str, float | str]] | list[str] | None) -> list[str]:
    values: list[str] = []
    for item in expanded_terms or []:
        if isinstance(item, dict):
            term = str(item.get("term", "")).strip()
        else:
            term = str(item).strip()
        if term and term not in values:
            values.append(term)
    return values


def query_terms(query: str, expanded_terms: list[dict[str, float | str]] | list[str] | None = None) -> list[str]:
    raw = (query or "").strip().strip('"').replace("*", "").replace("?", "")
    terms: list[str] = []
    if raw:
        terms.append(raw)
        terms.extend(token for token in jieba.lcut(raw) if token.strip() and token not in terms)
    for term in expanded_strings(expanded_terms):
        if term not in terms:
            terms.append(term)
    return terms
