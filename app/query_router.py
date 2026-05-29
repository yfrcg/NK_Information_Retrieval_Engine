from __future__ import annotations

from dataclasses import dataclass

import jieba


FRESHNESS_TERMS = {"通知", "报名", "截止", "时间", "2026", "今天", "近期", "日程", "公示", "安排"}
PERSON_ORG_TERMS = {"老师", "教授", "学院", "实验室", "中心", "研究院", "课题组", "团队", "主任"}
ADMISSION_TERMS = {"招生", "录取", "本科", "研究生", "推免", "保研", "复试", "报考"}


@dataclass(frozen=True)
class QueryRoute:
    intent: str
    bm25_weight: float
    title_weight: float
    anchor_weight: float
    content_weight: float
    link_weight: float
    freshness_weight: float
    personal_weight: float
    category_weight: float

    def as_dict(self) -> dict[str, float | str]:
        return {
            "intent": self.intent,
            "bm25_weight": self.bm25_weight,
            "title_weight": self.title_weight,
            "anchor_weight": self.anchor_weight,
            "content_weight": self.content_weight,
            "link_weight": self.link_weight,
            "freshness_weight": self.freshness_weight,
            "personal_weight": self.personal_weight,
            "category_weight": self.category_weight,
        }


def _contains_any(query: str, tokens: set[str], terms: set[str]) -> bool:
    return any(term in query or term in tokens for term in terms)


def route_query(query: str, query_type: str = "normal") -> QueryRoute:
    q = (query or "").strip()
    tokens = {token for token in jieba.lcut(q) if token.strip()}
    if query_type == "phrase" or (len(q) >= 2 and q.startswith('"') and q.endswith('"')):
        return QueryRoute("phrase", 0.58, 0.18, 0.08, 0.06, 0.04, 0.03, 0.01, 0.02)
    if query_type == "wildcard" or "*" in q or "?" in q:
        return QueryRoute("wildcard", 0.56, 0.19, 0.08, 0.06, 0.04, 0.03, 0.02, 0.02)
    if query_type == "document":
        return QueryRoute("document", 0.56, 0.14, 0.06, 0.10, 0.03, 0.04, 0.04, 0.03)

    if _contains_any(q, tokens, ADMISSION_TERMS):
        return QueryRoute("admission", 0.50, 0.18, 0.08, 0.10, 0.03, 0.04, 0.03, 0.04)
    if _contains_any(q, tokens, FRESHNESS_TERMS):
        return QueryRoute("freshness", 0.48, 0.16, 0.08, 0.08, 0.03, 0.12, 0.02, 0.03)
    if _contains_any(q, tokens, PERSON_ORG_TERMS):
        return QueryRoute("person_org", 0.50, 0.18, 0.08, 0.10, 0.04, 0.03, 0.03, 0.04)

    compact_len = len(q.replace(" ", ""))
    if compact_len <= 4 and len(tokens) <= 2:
        return QueryRoute("exact", 0.58, 0.20, 0.08, 0.05, 0.03, 0.02, 0.02, 0.02)

    return QueryRoute("exploratory", 0.46, 0.12, 0.07, 0.18, 0.04, 0.05, 0.04, 0.04)
