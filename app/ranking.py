from __future__ import annotations

from datetime import datetime, timezone
from math import exp

import jieba

from app.query_expansion import expanded_strings, query_terms


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def freshness_score(publish_time: str | None, crawled_at: str | None) -> float:
    dt = _parse_date(publish_time) or _parse_date(crawled_at)
    if not dt:
        return 0.3
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    days = max((now - dt).days, 0)
    return float(exp(-days / 365.0))


def normalize_text_score(score: float, max_score: float) -> float:
    if max_score <= 0:
        return 0.0
    return min(score / max_score, 1.0)


def _split_interests(interests: str | list[str] | None) -> list[str]:
    tags = interests.split(",") if isinstance(interests, str) else interests or []
    return [tag.strip() for tag in tags if tag and tag.strip()]


def user_interest_score(text: str, interests: str | list[str] | None) -> float:
    tags = _split_interests(interests)
    if not tags:
        return 0.0
    words = set(jieba.lcut(text))
    direct_hits = sum(1 for tag in tags if tag in text or tag in words)
    return min(direct_hits / max(len(tags), 1), 1.0)


def user_profile_score(text: str, interests: str | list[str] | None, profile: dict[str, float] | None = None) -> float:
    interest = user_interest_score(text, interests)
    if not profile:
        return interest
    total_weight = sum(max(weight, 0.0) for weight in profile.values())
    if total_weight <= 0:
        return interest
    matched = sum(max(weight, 0.0) for keyword, weight in profile.items() if keyword and keyword in text)
    profile_score = min(matched / total_weight, 1.0)
    return min(0.45 * interest + 0.55 * profile_score, 1.0)


def title_match_score(title: str, query: str, expanded_terms: list | None = None) -> float:
    terms = query_terms(query, expanded_terms)
    if not terms:
        return 0.0
    original = (query or "").strip().strip('"')
    hits = 0.0
    for term in terms:
        if term in title:
            hits += 1.0 if term == original else 0.55
    return min(hits / max(len(terms), 1), 1.0)


def content_match_score(content: str, anchor_text: str, query: str, expanded_terms: list | None = None) -> float:
    terms = query_terms(query, expanded_terms)
    if not terms:
        return 0.0
    original = (query or "").strip().strip('"')
    text = f"{content} {anchor_text}"
    hits = 0.0
    for term in terms:
        if term in text:
            hits += 1.0 if term == original else 0.5
    return min(hits / max(len(terms), 1), 1.0)


def anchor_match_score(anchor_text: str, query: str, expanded_terms: list | None = None) -> float:
    terms = query_terms(query, expanded_terms)
    if not terms:
        return 0.0
    hits = sum(1 for term in terms if term in (anchor_text or ""))
    return min(hits / max(len(terms), 1), 1.0)


def final_score(text_score: float, max_text_score: float, link_score: float, fresh: float, interest: float) -> float:
    return (
        0.65 * normalize_text_score(text_score, max_text_score)
        + 0.15 * max(0.0, min(link_score, 1.0))
        + 0.10 * max(0.0, min(fresh, 1.0))
        + 0.10 * max(0.0, min(interest, 1.0))
    )


def dynamic_final_score(
    bm25_score: float,
    title_score: float,
    content_score: float,
    anchor_score: float,
    link_score: float,
    fresh: float,
    profile_score: float,
    category_score: float,
    click_prior_score: float,
    route,
) -> float:
    weighted = (
        route.bm25_weight * bm25_score
        + route.title_weight * title_score
        + route.anchor_weight * anchor_score
        + route.content_weight * content_score
        + route.link_weight * max(0.0, min(link_score, 1.0))
        + route.freshness_weight * max(0.0, min(fresh, 1.0))
        + route.personal_weight * max(0.0, min(profile_score, 1.0))
        + route.category_weight * max(0.0, min(category_score, 1.0))
    )
    total = (
        route.bm25_weight
        + route.title_weight
        + route.anchor_weight
        + route.content_weight
        + route.link_weight
        + route.freshness_weight
        + route.personal_weight
        + route.category_weight
    )
    click_bonus = 0.03 * max(0.0, min(click_prior_score, 1.0))
    return min(weighted / max(total, 0.0001) + click_bonus, 1.0)


def score_detail(
    bm25_score: float,
    title_score: float,
    link_score: float,
    fresh: float,
    profile_score: float,
    final: float,
    content_score: float | None = None,
    anchor_score: float | None = None,
    category_score: float | None = None,
    click_prior_score: float | None = None,
) -> dict[str, float]:
    detail = {
        "bm25_score": round(max(0.0, min(float(bm25_score), 1.0)), 4),
        "title_match_score": round(max(0.0, min(float(title_score), 1.0)), 4),
        "link_score": round(max(0.0, min(float(link_score), 1.0)), 4),
        "freshness_score": round(max(0.0, min(float(fresh), 1.0)), 4),
        "user_profile_score": round(max(0.0, min(float(profile_score), 1.0)), 4),
        "final_score": round(float(final), 4),
    }
    if content_score is not None:
        detail["content_match_score"] = round(max(0.0, min(float(content_score), 1.0)), 4)
    if anchor_score is not None:
        detail["anchor_match_score"] = round(max(0.0, min(float(anchor_score), 1.0)), 4)
    if category_score is not None:
        detail["category_match_score"] = round(max(0.0, min(float(category_score), 1.0)), 4)
    if click_prior_score is not None:
        detail["click_prior_score"] = round(max(0.0, min(float(click_prior_score), 1.0)), 4)
    return detail


def explain_result(
    query: str,
    title: str,
    content: str,
    anchor_text: str,
    link_score: float,
    fresh: float,
    profile_score_value: float,
    interests: str | list[str] | None,
    expanded_terms: list | None = None,
) -> list[str]:
    terms = query_terms(query, expanded_terms)
    expansion_terms = expanded_strings(expanded_terms)
    text = f"{title} {content} {anchor_text}"
    reasons: list[str] = []
    if terms and any(term in title for term in terms):
        reasons.append("标题命中查询词")
    if terms and any(term in content for term in terms):
        reasons.append("正文命中查询词")
    if terms and any(term in anchor_text for term in terms):
        reasons.append("锚文本命中查询词")
    if expansion_terms and any(term in text for term in expansion_terms):
        reasons.append("使用了查询扩展词")
    if profile_score_value > 0:
        reasons.append("与用户兴趣或历史画像匹配")
    if fresh >= 0.7:
        reasons.append("页面较新")
    if link_score >= 0.6:
        reasons.append("链接分数较高")
    if not reasons:
        reasons.append("主要由 BM25 文本相关性排序")
    return reasons
