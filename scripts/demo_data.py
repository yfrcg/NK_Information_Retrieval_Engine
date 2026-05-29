from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import PAGES_JSONL, SNAPSHOT_DIR, ensure_dirs
from app.crawler.url_utils import safe_filename


TOPICS = [
    ("科研", "https://news.nankai.edu.cn", "南开科研团队在人工智能与材料交叉方向取得进展"),
    ("人工智能", "https://cs.nankai.edu.cn", "计算机学院人工智能实验室开放日通知"),
    ("计算机", "https://cc.nankai.edu.cn", "软件工程与信息检索课程实验安排"),
    ("教务", "https://jwc.nankai.edu.cn", "本科生选课与期末考试安排通知"),
    ("招生", "https://zsb.nankai.edu.cn", "南开大学本科招生宣讲会日程"),
    ("奖学金", "https://graduate.nankai.edu.cn", "研究生国家奖学金评审工作通知"),
    ("就业", "https://career.nankai.edu.cn", "重点单位校园招聘会和就业指导活动"),
    ("校园生活", "https://www.nankai.edu.cn", "校园文化节与社团活动指南"),
    ("图书馆", "https://lib.nankai.edu.cn", "图书馆数据库培训和电子资源使用说明"),
    ("研究生", "https://graduate.nankai.edu.cn", "博士研究生培养方案与学位申请流程"),
]

DOCS = [
    ("pdf", "南开大学实验室安全手册.pdf", "实验室安全 管理制度 危险化学品 培训 考核"),
    ("doc", "学院会议纪要模板.doc", "会议纪要 学院 行政 办公 模板 通知"),
    ("docx", "本科毕业论文模板.docx", "本科毕业论文 模板 格式 教务 学术规范"),
    ("xls", "学生成绩统计表.xls", "成绩 统计 学生 教务 课程 学分"),
    ("xlsx", "奖学金评审名单.xlsx", "奖学金 评审 学院 排名 公示"),
    ("pdf", "研究生招生专业目录.pdf", "研究生 招生 专业目录 复试 推免"),
]


def make_record(i: int, topic: str, site: str, title: str, doc_type: str = "html", source_page: str | None = None) -> dict:
    url = f"{site}/demo/{i}.html" if doc_type == "html" else f"{site}/demo/docs/{i}.{doc_type}"
    crawled_at = (datetime.utcnow() - timedelta(days=random.randint(0, 720))).replace(microsecond=0).isoformat() + "Z"
    content = (
        f"{title}。南开大学围绕{topic}主题发布公开信息，内容包括通知公告、政策说明、活动安排和办事流程。"
        f"本页面适合用于南开大学公开信息资源垂直搜索引擎演示，关键词包括实验室、学院、学生、教师、报名、材料、时间、地点。"
        f"如果用户关注{topic}，个性化排序会提高相关页面的位置。"
    )
    snapshot_path = ""
    if doc_type == "html":
        html = f"""<!doctype html><html><head><meta charset="utf-8"><title>{title}</title></head>
<body><h1>{title}</h1><p>{content}</p><p>来源：{site}</p></body></html>"""
        path = SNAPSHOT_DIR / safe_filename(url, ".html")
        path.write_text(html, encoding="utf-8")
        snapshot_path = str(path.relative_to(ROOT))
    else:
        snapshot_path = ""
    return {
        "url": url,
        "title": title,
        "content": content,
        "anchor_text": f"{topic} 南开大学 通知 实验室",
        "out_links": [],
        "site": site.replace("https://", ""),
        "doc_type": doc_type,
        "publish_time": None,
        "crawled_at": crawled_at,
        "snapshot_path": snapshot_path,
        "source_page": source_page,
        "link_score": 0.0,
    }


def main() -> None:
    ensure_dirs()
    random.seed(42)
    records: list[dict] = []
    for i in range(36):
        topic, site, base_title = TOPICS[i % len(TOPICS)]
        title = f"{base_title}（第{i + 1}批）"
        records.append(make_record(i + 1, topic, site, title))

    start = len(records) + 1
    for offset, (doc_type, filename, text) in enumerate(DOCS):
        site = "https://graduate.nankai.edu.cn" if "研究生" in text else "https://jwc.nankai.edu.cn"
        source = records[offset]["url"]
        rec = make_record(start + offset, text.split()[0], site, filename, doc_type=doc_type, source_page=source)
        rec["url"] = f"{site}/demo/docs/{filename}"
        rec["title"] = filename
        rec["content"] = text + " 南开大学 附件 文档 下载 查询"
        rec["anchor_text"] = filename
        records.append(rec)
        records[offset]["out_links"].append(rec["url"])

    for idx, rec in enumerate(records):
        if rec["doc_type"] == "html":
            for step in (1, 3, 7):
                target = records[(idx + step) % 36]["url"]
                rec["out_links"].append(target)

    with PAGES_JSONL.open("w", encoding="utf-8") as fp:
        for rec in records:
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"已生成演示数据：{len(records)} 条 -> {PAGES_JSONL}")
    print(f"已生成 HTML 快照目录：{SNAPSHOT_DIR}")


if __name__ == "__main__":
    main()
