# NKU Web Search Engine

南开大学公开信息资源垂直搜索引擎课程项目。系统面向 `nankai.edu.cn` 下公开网页和公开附件，支持网页抓取、快照保存、文档解析、Elasticsearch 全文检索、查询扩展、动态查询路由、二阶段重排、用户画像、点击反馈、链接分析、去重清洗和轻量评测。

## 功能清单

- 爬虫：seed URL、域名限制、URL 去重、礼貌抓取、快照保存、附件识别。
- 索引：`nku_pages`，包含标题、正文、锚文本、站点、文档类型、分类、快照、链接分数等字段。
- 查询：普通站内查询、站点筛选、短语查询、通配查询、文档查询、查询日志、网页快照。
- 查询扩展：`data/domain_synonyms.json` 本地领域词典，支持扩展词权重和 `no_expand`。
- 动态路由：识别 `exact`、`exploratory`、`document`、`phrase`、`wildcard`、`freshness`、`person_org`、`admission`。
- 二阶段重排：ES BM25 召回 Top100，Python 端按标题、锚文本、正文、链接、时效、分类、画像和点击反馈重排。
- 页面分类：`news`、`notice`、`academic`、`admission`、`employment`、`library`、`research`、`document`、`department`、`other`。
- 点击反馈：搜索结果标题走 `/click` 路由，记录点击日志，更新用户画像，并形成轻量点击先验。
- 摘要高亮：命中查询词和扩展词附近生成摘要，并用 `<mark>` 高亮。
- 推荐：搜索联想和相关推荐，ES 失败时回退关键词重合度。
- 评测：输出 P@5、P@10、MRR、NDCG@10、平均响应时间和消融对比。

## 项目规模

当前真实数据统计保存在 `data/crawl_stats.json`：

- 总记录数：102178
- 总网页数：90388
- 总文档数：11790
- 总快照数：90334
- 去重后记录数：47615，去重报告见 `data/dedup_report.json`
- 评测结果见 `data/eval_results.json`

原始抓取数据、快照、附件、持久化 frontier 和链接分文件体积较大，已在 `.gitignore` 中排除。运行完整真实数据流程时，需要在本地重新抓取或保留本机 `data/` 目录中的运行产物。

## 运行步骤

```bash
pip install -r requirements.txt
docker compose up -d
python scripts/init_db.py
python scripts/create_index.py
python scripts/index_pages.py
uvicorn app.main:app --reload
```

访问：

```text
http://127.0.0.1:8000
```

如果已经生成 `data/pages_dedup.jsonl`，建议用去重数据建索引：

```bash
python scripts/index_pages.py --input data/pages_dedup.jsonl
```

如果需要离线演示：

```bash
python scripts/demo_data.py
python scripts/compute_link_score.py
python scripts/create_index.py
python scripts/index_pages.py
```

## 报告与截图材料

报告文档和截图资产位于 `report/`：

- `report/南开大学公开信息资源垂直搜索引擎说明文档.docx`：实验说明文档，已按评分点预留截图位置。
- `report/README_REPORT.md`：报告正文的 Markdown 版本。
- `report/assets/system-architecture.svg`：系统架构图。
- `report/assets/`：前端页面和概念图截图。

建议截图内容：

1. 网页抓取统计：`data/crawl_stats.json` 或 `python scripts/stats.py` 输出。
2. 索引构建：`create_index.py`、`index_pages.py` 输出或 Elasticsearch 文档数量。
3. 查询服务：普通、文档、短语、通配、查询日志、网页快照。
4. 个性化查询：登录用户画像、历史记录、排序对比。
5. 个性化推荐：搜索联想或相关推荐。
6. 动态查询路由：结果页右侧 `Query Intelligence` 和 `Ranking Weights`。
7. 受控查询扩展：搜索 `奖学金`，展示 `助学金`、`资助`、`评定`、`评审` 等扩展词。
8. 链接分析：`python scripts/compute_link_score.py` 的 `Top link_score` 输出。
9. 评测结果：`python scripts/evaluate.py` 或 `data/eval_results.json` 摘要。

## 真实数据处理

小规模真实抓取：

```bash
python scripts/crawl.py --max-pages 200 --delay 1.0
python scripts/stats.py
python scripts/compute_link_score.py
python scripts/create_index.py
python scripts/index_pages.py
```

面向 10w 量级的分批抓取建议使用持久化 frontier：

```bash
python scripts/build_frontier.py --reset --include-fetched --site-limit 300 --pattern-expand --pattern-window 120 --max-pattern-candidates 80000
python scripts/crawl.py --use-frontier --max-pages 100000 --workers 8 --per-host-delay 1.0 --duration-min 90
```

`build_frontier.py` 会从已有 `pages.jsonl` 提取站点、出链、常见栏目入口、robots/sitemap 入口，并根据 `info/{栏目}/{编号}.htm`、`system/{日期}/{编号}.shtml` 这类学校站点常见 URL 模式生成候选。`crawl.py --use-frontier` 会把抓取状态保存到 `data/crawl_frontier.sqlite`，后续可以继续运行同一条命令断点续爬。

去重清洗不会覆盖原始数据：

```bash
python scripts/dedup_pages.py
python scripts/index_pages.py --input data/pages_dedup.jsonl
```

输出文件：

- `data/pages_dedup.jsonl`
- `data/dedup_report.json`

## 新增检索增强脚本

```bash
python scripts/stats.py
python scripts/compute_link_score.py
python scripts/dedup_pages.py
python scripts/index_pages.py --input data/pages_dedup.jsonl
python scripts/evaluate.py
```

`evaluate.py` 比较：

- `bm25_only`
- `expansion`
- `rerank`
- `rerank_plus_category`
- `rerank_plus_personal`

并保存 `data/eval_results.json`。

## 演示建议

1. 搜索 `实验室`，观察查询路由、扩展词、分类、摘要高亮和排序解释。
2. 搜索 `奖学金`，观察扩展词 `助学金`、`资助`、`评定`。
3. 选择“文档查询”，搜索 `招生` 或 `奖学金`，验证只返回 `pdf/doc/docx/xls/xlsx`。
4. 输入 `"南开大学"` 做短语查询。
5. 输入 `计?` 或 `温*` 做通配查询。
6. 登录后点击若干结果，再进入“我的历史”，查看搜索历史、兴趣画像和最近点击。
7. 注册两个不同兴趣用户，搜索同一关键词，比较画像分和排序差异。
8. 运行 `python scripts/evaluate.py`，展示消融评测 Markdown 表格。

## 常见问题

- ES 未启动：先运行 `docker compose up -d`，等待 20-60 秒。
- 索引不存在：运行 `python scripts/create_index.py`。
- 没有数据：运行 `python scripts/demo_data.py` 或 `python scripts/crawl.py --max-pages 200 --delay 1.0`。
- 中文检索不够细：当前为了方便课程演示，没有强制安装 IK 分词，使用 jieba 生成辅助 token 字段。
- 是否需要 embedding：当前架构以可解释的词典扩展和特征重排为主，不强制 embedding；后续可选接入本地 sentence-transformers。
