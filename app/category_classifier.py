from __future__ import annotations


CATEGORY_KEYWORDS = {
    "admission": ["招生", "录取", "推免", "保研", "复试", "报考", "本科招生", "研究生招生"],
    "employment": ["就业", "招聘", "宣讲", "双选", "实习", "校园招聘"],
    "library": ["图书馆", "数据库", "电子资源", "借阅", "馆藏", "lib"],
    "research": ["科研", "实验室", "课题", "项目", "基金", "研究中心", "成果"],
    "academic": ["教务", "课程", "选课", "考试", "培养", "学位", "教学"],
    "notice": ["通知", "公告", "公示", "报名", "截止", "安排"],
    "department": ["学院", "系", "中心", "研究院", "办公室"],
    "news": ["新闻", "要闻", "南开大学", "新闻网"],
}

SITE_CATEGORY_HINTS = {
    "lib.": "library",
    "jwc.": "academic",
    "graduate.": "academic",
    "yzb.": "admission",
    "zsb.": "admission",
    "career.": "employment",
    "careers.": "employment",
    "news.": "news",
}


def classify_page(url: str, title: str = "", content: str = "", doc_type: str = "html") -> str:
    if doc_type and doc_type != "html":
        return "document"

    url_l = (url or "").lower()
    text = f"{title} {content[:1000]}"
    for hint, category in SITE_CATEGORY_HINTS.items():
        if hint in url_l and category in {"admission", "employment", "library"}:
            return category

    scores: dict[str, int] = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in text or keyword.lower() in url_l)
        if score:
            scores[category] = score
    if scores:
        return sorted(scores.items(), key=lambda item: item[1], reverse=True)[0][0]

    for hint, category in SITE_CATEGORY_HINTS.items():
        if hint in url_l:
            return category
    return "other"


def category_match_score(intent: str, category: str) -> float:
    matches = {
        "document": {"document"},
        "admission": {"admission"},
        "freshness": {"notice", "news"},
        "person_org": {"department", "research", "academic"},
        "exploratory": {"news", "academic", "research", "notice"},
        "exact": {"news", "notice", "academic", "research", "document", "admission"},
        "phrase": {"news", "notice", "academic", "research", "document", "admission"},
        "wildcard": {"news", "notice", "academic", "research", "document", "admission"},
    }
    if category in matches.get(intent, set()):
        return 1.0
    if intent == "freshness" and category == "admission":
        return 0.6
    return 0.0
