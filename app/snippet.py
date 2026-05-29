from __future__ import annotations

import html
import re

from app.query_expansion import expanded_strings


def _terms(query: str, expanded_terms=None) -> list[str]:
    raw = (query or "").strip().strip('"').replace("*", "").replace("?", "")
    terms = [raw] if raw else []
    for term in expanded_strings(expanded_terms):
        if term and term not in terms:
            terms.append(term)
    return [term for term in terms if term]


def build_snippet(text: str, query: str, expanded_terms=None, window: int = 140) -> str:
    source = re.sub(r"\s+", " ", text or "").strip()
    if not source:
        return ""
    terms = _terms(query, expanded_terms)
    first_pos = None
    for term in terms:
        pos = source.find(term)
        if pos >= 0:
            first_pos = pos if first_pos is None else min(first_pos, pos)
    if first_pos is None:
        raw = source[:window]
        prefix = ""
        suffix = "..." if len(source) > window else ""
    else:
        start = max(first_pos - window // 3, 0)
        end = min(start + window, len(source))
        raw = source[start:end]
        prefix = "..." if start > 0 else ""
        suffix = "..." if end < len(source) else ""

    escaped = html.escape(raw)
    for term in sorted(terms, key=len, reverse=True):
        escaped_term = html.escape(term)
        if escaped_term:
            escaped = re.sub(re.escape(escaped_term), f"<mark>{escaped_term}</mark>", escaped, flags=re.IGNORECASE)
    return prefix + escaped + suffix
