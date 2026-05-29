import {
  Archive,
  ArrowRight,
  BarChart3,
  BookOpen,
  Bookmark,
  Building2,
  CalendarDays,
  ChevronDown,
  ExternalLink,
  Flame,
  FileSearch,
  FileText,
  Filter,
  GraduationCap,
  Globe2,
  History,
  Library,
  LineChart,
  LoaderCircle,
  LogIn,
  Network,
  Quote,
  Search,
  Settings2,
  Share2,
  SlidersHorizontal,
  Sparkles,
  TrendingUp,
  UserCircle,
  X,
} from "lucide-react";
import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";

const NAV_ITEMS = [
  { id: "home", label: "搜索首页" },
  { id: "advanced", label: "高级搜索" },
  { id: "personal", label: "个性化推荐" },
  { id: "overview", label: "系统概览" },
];

const QUERY_TYPES = [
  { value: "normal", label: "普通", description: "综合召回" },
  { value: "phrase", label: "短语", description: "精确片段" },
  { value: "wildcard", label: "通配", description: "模糊匹配" },
  { value: "document", label: "文档", description: "PDF/DOC/DOCX/XLS/XLSX" },
];

const DOC_TYPES = [
  { value: "", label: "全部类型" },
  { value: "html", label: "网页" },
  { value: "pdf", label: "PDF" },
  { value: "doc", label: "DOC" },
  { value: "docx", label: "DOCX" },
  { value: "xls", label: "XLS" },
  { value: "xlsx", label: "XLSX" },
];

const ADVANCED_MODULES = [
  {
    value: "normal",
    icon: Search,
    label: "站内查询",
    title: "站内查询",
    description: "检索南开公开站点中的新闻与资源",
    placeholder: "请输入检索关键词...",
    tip: "将关键词与站点筛选组合使用，可快速筛出权威来源。",
  },
  {
    value: "document",
    icon: FileText,
    label: "文档检索",
    title: "文档检索",
    description: "面向 PDF、DOC、DOCX、XLS 与 XLSX 附件进行全文检索",
    placeholder: "请输入文档标题或正文关键词...",
    tip: "选择文件类型后，可进一步缩小附件检索范围。",
  },
  {
    value: "phrase",
    icon: Quote,
    label: "短语查询",
    title: "短语查询",
    description: "按连续短语精确匹配标题与正文片段",
    placeholder: "请输入需要精确匹配的短语...",
    tip: "短语查询适合定位政策名称、会议标题与固定表述。",
  },
  {
    value: "wildcard",
    icon: Settings2,
    label: "通配查询",
    title: "通配查询",
    description: "使用 * 或 ? 探索关键词不完整的资源",
    placeholder: "例如：计? 或 温*",
    tip: "通配查询适合只记得部分标题、名称或关键词的情况。",
  },
];

const HOT_QUERIES = ["人工智能学院", "奖学金", "招生简章", "实验室安全", "图书馆数据库"];
const TRENDING = [
  { icon: TrendingUp, label: "热搜：百年校庆", tone: "hot" },
  { icon: Flame, label: "热门：周恩来政府管理学院", tone: "warm" },
];

const FEATURES = [
  { icon: FileSearch, title: "站内查询", text: "深度覆盖南开大学各级院系子站点，实时同步校园动态与行政通知。" },
  { icon: FileText, title: "文献查询", text: "支持 PDF、DOC、DOCX、XLS、XLSX 等多种格式的学术资源与行政文档全文检索。" },
  { icon: Quote, title: "短语查询", text: "针对学术术语与固定搭配进行精准匹配，显著提升检索效率。" },
  { icon: Settings2, title: "通配查询", text: "支持复杂关键词组合与模糊匹配，在信息不全时探索更多可能。" },
  { icon: Archive, title: "网页快照", text: "自动归档校园网页的历史版本，确保重要通知与档案可追溯。" },
  { icon: Sparkles, title: "个性化推荐", text: "基于您的学术背景与历史偏好，智能推送相关的学术资源与讲座信息。" },
];

const FALLBACK_STATS = {
  total_web_pages: 90388,
  total_documents: 11790,
  total_snapshots: 90334,
  total_records: 102178,
  query_logs: 593,
};

const EMPTY_PERSONAL_DATA = { queries: [], profile: [] };

function parseLocation() {
  const params = new URLSearchParams(window.location.search);
  const hash = window.location.hash.replace("#", "");
  const view = NAV_ITEMS.some((item) => item.id === hash)
    ? hash
    : window.location.pathname === "/search"
      ? "results"
      : "home";
  return {
    view,
    query: params.get("q") || "",
    queryType: params.get("query_type") || "normal",
    site: params.get("site") || "",
    docType: params.get("doc_type") || "",
    page: Number(params.get("page") || 1),
  };
}

function formatNumber(value) {
  return new Intl.NumberFormat("zh-CN").format(Number(value || 0));
}

function formatDate(value) {
  if (!value) return "未知时间";
  return String(value).replace("T", " ").replace("Z", "").slice(0, 16);
}

function scorePercent(value) {
  return `${Math.round(Math.max(0, Math.min(Number(value || 0), 1)) * 100)}%`;
}

export default function App() {
  const initial = useMemo(parseLocation, []);
  const bootSearch = useRef(false);
  const [view, setView] = useState(initial.view);
  const [query, setQuery] = useState(initial.query);
  const [submittedQuery, setSubmittedQuery] = useState(initial.query);
  const [queryType, setQueryType] = useState(initial.queryType);
  const [site, setSite] = useState(initial.site);
  const [docType, setDocType] = useState(initial.docType);
  const [page, setPage] = useState(initial.page);
  const [appState, setAppState] = useState({ es_ok: true, user: null, stats: {}, index_count: null });
  const [payload, setPayload] = useState({ total: 0, results: [], route: {}, expanded_terms: [] });
  const [suggestions, setSuggestions] = useState([]);
  const [recentQueries, setRecentQueries] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const deferredQuery = useDeferredValue(query);
  const stats = { ...FALLBACK_STATS, ...(appState.stats || {}) };

  const requestParams = useCallback(
    (targetQuery = submittedQuery, targetPage = page) => ({
      q: targetQuery.trim(),
      query_type: queryType,
      site: site.trim(),
      doc_type: docType,
      page: String(targetPage),
      size: "10",
    }),
    [docType, page, queryType, site, submittedQuery],
  );

  const loadRecentQueries = useCallback((signal) => {
    if (!appState.user) {
      setRecentQueries([]);
      setHistoryLoading(false);
      return;
    }
    setHistoryLoading(true);
    fetch("/api/history", { signal })
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.error || "无法读取搜索历史");
        return data.queries || [];
      })
      .then(setRecentQueries)
      .catch((reason) => {
        if (reason.name !== "AbortError") setRecentQueries([]);
      })
      .finally(() => {
        if (!signal?.aborted) setHistoryLoading(false);
      });
  }, [appState.user?.id]);

  const runSearch = useCallback((params) => {
    if (!params.q) return;
    setLoading(true);
    setError("");
    fetch(`/api/search?${new URLSearchParams(params).toString()}`)
      .then(async (response) => {
        const data = await response.json();
        if (!data.ok) throw new Error(data.error || "搜索服务暂不可用");
        return data.payload;
      })
      .then((nextPayload) => {
        setPayload(nextPayload);
        if (appState.user) loadRecentQueries();
      })
      .catch((reason) => {
        setPayload({ total: 0, results: [], route: {}, expanded_terms: [] });
        setError(reason.message);
      })
      .finally(() => setLoading(false));
  }, [appState.user, loadRecentQueries]);

  useEffect(() => {
    fetch("/api/app-state")
      .then((response) => response.json())
      .then(setAppState)
      .catch(() => setAppState((current) => ({ ...current, es_ok: false })));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadRecentQueries(controller.signal);
    return () => controller.abort();
  }, [loadRecentQueries]);

  useEffect(() => {
    const nextQuery = deferredQuery.trim();
    if (!nextQuery) {
      setSuggestions([]);
      return undefined;
    }
    const controller = new AbortController();
    fetch(`/api/suggest?q=${encodeURIComponent(nextQuery)}`, { signal: controller.signal })
      .then((response) => response.json())
      .then((data) => setSuggestions(data.suggestions || []))
      .catch(() => {});
    return () => controller.abort();
  }, [deferredQuery]);

  useEffect(() => {
    const syncLocation = () => setView(parseLocation().view);
    window.addEventListener("hashchange", syncLocation);
    window.addEventListener("popstate", syncLocation);
    return () => {
      window.removeEventListener("hashchange", syncLocation);
      window.removeEventListener("popstate", syncLocation);
    };
  }, []);

  useEffect(() => {
    if (initial.view === "results" && initial.query && !bootSearch.current) {
      bootSearch.current = true;
      runSearch(requestParams(initial.query, initial.page));
    }
  }, [initial.page, initial.query, initial.view, requestParams, runSearch]);

  const navigate = (nextView) => {
    window.history.pushState(null, "", nextView === "home" ? "/" : `/#${nextView}`);
    setView(nextView);
  };

  const runUserQuery = (targetQuery, targetType = queryType) => {
    const trimmed = targetQuery.trim();
    if (!trimmed) return;
    setQuery(trimmed);
    setSubmittedQuery(trimmed);
    setQueryType(targetType);
    setPage(1);
    const params = {
      q: trimmed,
      query_type: targetType,
      site: site.trim(),
      doc_type: docType,
      page: "1",
      size: "10",
    };
    window.history.pushState(null, "", `/search?${new URLSearchParams(params).toString()}`);
    setView("results");
    runSearch(params);
  };

  const submitSearch = (event) => {
    event.preventDefault();
    runUserQuery(query);
  };

  const pickQuery = (item) => {
    setQuery(item);
    setSubmittedQuery(item);
  };

  const pickHistoryQuery = (item) => {
    runUserQuery(item.query, item.query_type || "normal");
  };

  const selectPage = (nextPage) => {
    setPage(nextPage);
    const params = requestParams(submittedQuery, nextPage);
    window.history.replaceState(null, "", `/search?${new URLSearchParams(params).toString()}`);
    runSearch(params);
  };

  const commonSearchProps = {
    query,
    queryType,
    site,
    docType,
    suggestions,
    recentQueries,
    historyLoading,
    user: appState.user,
    onQueryChange: setQuery,
    onQueryTypeChange: setQueryType,
    onSiteChange: setSite,
    onDocTypeChange: setDocType,
    onPickQuery: pickQuery,
    onPickHistoryQuery: pickHistoryQuery,
    onHistoryRequest: loadRecentQueries,
    onSubmit: submitSearch,
  };

  return (
    <div className="app-shell">
      <Header activeView={view === "results" ? "home" : view} user={appState.user} onNavigate={navigate} />
      {view === "home" && <HomePage {...commonSearchProps} stats={stats} indexCount={appState.index_count} />}
      {view === "advanced" && <AdvancedPage {...commonSearchProps} />}
      {view === "personal" && (
        <PersonalPage query={submittedQuery || "实验室"} user={appState.user} onSearch={runUserQuery} />
      )}
      {view === "overview" && <OverviewPage stats={stats} indexCount={appState.index_count} />}
      {view === "results" && (
        <ResultsPage
          {...commonSearchProps}
          stats={stats}
          indexCount={appState.index_count}
          payload={payload}
          submittedQuery={submittedQuery}
          loading={loading}
          error={error}
          page={page}
          onPageChange={selectPage}
        />
      )}
      <Footer />
    </div>
  );
}

function Header({ activeView, user, onNavigate }) {
  return (
    <header className="top-nav">
      <button type="button" className="brand" onClick={() => onNavigate("home")}>
        <span>校内资源搜索引擎</span>
      </button>
      <nav className="nav-links" aria-label="主导航">
        {NAV_ITEMS.map((item) => (
          <button
            type="button"
            key={item.id}
            className={activeView === item.id ? "nav-link active" : "nav-link"}
            onClick={() => onNavigate(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>
      {user ? (
        <span className="account-chip"><UserCircle size={17} />{user.username}</span>
      ) : (
        <div className="guest-actions">
          <a className="login-button" href="/login">登录</a>
          <a className="avatar-button" href="/login" aria-label="登录账户"><UserCircle size={22} /></a>
        </div>
      )}
    </header>
  );
}

function HomePage(props) {
  const { stats, indexCount } = props;
  return (
    <main className="home-page">
      <section className="home-hero">
        <div className="home-hero-inner">
          <h1>南开大学校内资源搜索引擎</h1>
          <p>面向新闻、院系、社团、文档与校园信息的统一检索平台</p>
          <CompactSearch {...props} />
          <div className="trend-row">
            {TRENDING.map((item) => (
              <button className={item.tone} key={item.label} type="button" onClick={() => props.onPickQuery(item.label.split("：")[1])}>
                <item.icon size={13} />{item.label}
              </button>
            ))}
          </div>
        </div>
      </section>
      <StatStrip stats={stats} indexCount={indexCount} />
      <section className="feature-section">
        <h2>核心技术引擎</h2>
        <span className="heading-rule" aria-hidden="true" />
        <div className="feature-grid">
          {FEATURES.map((feature) => (
            <article className="feature-card" key={feature.title}>
              <div className="feature-icon"><feature.icon size={21} /></div>
              <h3>{feature.title}</h3>
              <p>{feature.text}</p>
            </article>
          ))}
        </div>
      </section>
      <section className="campus-banner">
        <img src="/static/brand/library-banner.jpg" alt="" />
        <div>
          <h2>服务公益，志在卓越</h2>
          <p>致力于打造中国顶尖的高校内部知识检索生态，让每一份资源触手可及。</p>
        </div>
      </section>
    </main>
  );
}

function CompactSearch({
  query,
  suggestions,
  recentQueries,
  historyLoading,
  user,
  onQueryChange,
  onPickQuery,
  onPickHistoryQuery,
  onHistoryRequest,
  onSubmit,
}) {
  const [historyOpen, setHistoryOpen] = useState(false);
  const hotTerms = suggestions.length ? suggestions.slice(0, 5) : HOT_QUERIES;
  const openHistory = () => {
    if (!user) return;
    setHistoryOpen(true);
    onHistoryRequest();
  };
  const submit = (event) => {
    setHistoryOpen(false);
    onSubmit(event);
  };
  return (
    <>
      <div className="search-with-history">
        <form className="landing-search" onSubmit={submit}>
          <Search size={19} />
          <input
            value={query}
            onChange={(event) => onQueryChange(event.target.value)}
            onFocus={openHistory}
            onBlur={() => setHistoryOpen(false)}
            onKeyDown={(event) => {
              if (event.key === "Escape") setHistoryOpen(false);
            }}
            placeholder="搜索南开：输入关键词、文献或学术术语"
            autoComplete="off"
            aria-controls={user && historyOpen ? "recent-search-history" : undefined}
            aria-expanded={Boolean(user && historyOpen)}
            aria-haspopup="listbox"
          />
          <button className="primary-action" type="submit">搜索</button>
        </form>
        {user && historyOpen ? (
          <SearchHistoryMenu
            rows={recentQueries}
            loading={historyLoading}
            onPick={(item) => {
              setHistoryOpen(false);
              onPickHistoryQuery(item);
            }}
          />
        ) : null}
      </div>
      <div className="hot-row">
        <span>建议搜索:</span>
        {hotTerms.map((item) => (
          <button type="button" key={item} onClick={() => onPickQuery(item)}>{item}</button>
        ))}
      </div>
    </>
  );
}

function SearchHistoryMenu({ rows, loading, onPick }) {
  const items = [];
  const seen = new Set();
  rows.forEach((item) => {
    const key = `${item.query_type || "normal"}:${item.query}`;
    if (seen.has(key)) return;
    seen.add(key);
    items.push({ ...item, key });
  });
  const visibleItems = items.slice(0, 6);

  return (
    <section className="search-history-menu" id="recent-search-history" role="listbox" aria-label="最近搜索历史">
      <header><History size={15} />最近搜索</header>
      {loading ? <p>正在读取搜索历史...</p> : null}
      {!loading && visibleItems.length === 0 ? <p>暂无搜索历史</p> : null}
      {!loading && visibleItems.map((item) => (
        <button
          type="button"
          role="option"
          key={item.key}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => onPick(item)}
        >
          <History size={15} />
          <span>{item.query}</span>
          <small>{formatDate(item.timestamp)}</small>
        </button>
      ))}
    </section>
  );
}

function StatStrip({ stats, indexCount }) {
  const cards = [
    [formatNumber(stats.total_web_pages), "已索引页面"],
    [formatNumber(stats.total_documents), "存量文档数"],
    ["PDF/DOC/XLS", "支持格式"],
    [formatNumber(stats.query_logs || indexCount || 593), "日均查询"],
  ];
  return (
    <section className="stat-strip" aria-label="检索系统统计">
      {cards.map(([value, label]) => (
        <div key={label}>
          <strong className={label === "支持文件类型" ? "small-value" : ""}>{value}</strong>
          <span>{label}</span>
        </div>
      ))}
    </section>
  );
}

function AdvancedPage({
  query,
  queryType,
  site,
  docType,
  onQueryChange,
  onQueryTypeChange,
  onSiteChange,
  onDocTypeChange,
  onSubmit,
}) {
  const activeModule = ADVANCED_MODULES.find((module) => module.value === queryType) || ADVANCED_MODULES[0];
  const ActiveIcon = activeModule.icon;

  return (
    <main className="screen-page advanced-page">
      <PageHeading title="高级搜索" subtitle="针对复杂查询条件与精准资源筛选的专业检索工具" />
      <div className="advanced-layout">
        <aside className="advanced-rail">
          <h2>检索模块</h2>
          {ADVANCED_MODULES.map((module) => (
            <button
              className={activeModule.value === module.value ? "active" : ""}
              type="button"
              key={module.value}
              onClick={() => onQueryTypeChange(module.value)}
              aria-pressed={activeModule.value === module.value}
            >
              <module.icon size={16} />{module.label}
            </button>
          ))}
          <section className="rail-note">
            <strong>检索建议</strong>
            <p>{activeModule.tip}</p>
            <button type="button">查看指南</button>
          </section>
        </aside>
        <section className="advanced-content">
          <form className="advanced-card" onSubmit={onSubmit}>
            <div className="card-title">
              <ActiveIcon size={18} />
              <div><h2>{activeModule.title}</h2><p>{activeModule.description}</p></div>
            </div>
            <label className="field-label">关键词</label>
            <div className="advanced-query">
              <input value={query} onChange={(event) => onQueryChange(event.target.value)} placeholder={activeModule.placeholder} />
              <button className="primary-action" type="submit"><Search size={16} />检索</button>
            </div>
            <div className="split-fields">
              <label>
                <span>检索模式</span>
                <select value={queryType} onChange={(event) => onQueryTypeChange(event.target.value)}>
                  {QUERY_TYPES.map((type) => <option value={type.value} key={type.value}>{type.label} - {type.description}</option>)}
                </select>
              </label>
              <label>
                <span>文件类型</span>
                <select value={docType} onChange={(event) => onDocTypeChange(event.target.value)}>
                  {DOC_TYPES.map((type) => <option value={type.value} key={type.value}>{type.label}</option>)}
                </select>
              </label>
            </div>
            <label className="site-field">
              <span>来源站点</span>
              <input value={site} onChange={(event) => onSiteChange(event.target.value)} placeholder="news.nankai.edu.cn" />
            </label>
          </form>
          <div className="advanced-secondary">
            <section className="mini-panel">
              <div className="mini-heading"><Sparkles size={16} />实用技巧</div>
              <p>{activeModule.tip}</p>
              <p>文档检索支持 PDF、DOC、DOCX、XLS 与 XLSX 类型附件。</p>
            </section>
            <section className="mini-panel preview-result">
              <div className="mini-heading"><FileSearch size={16} />预览结果</div>
              <span className="preview-link">南开大学本科招生信息</span>
              <p>zsb.nankai.edu.cn / admission / PDF</p>
              <button type="button" onClick={onSubmit}>按当前模式查看结果 <ArrowRight size={14} /></button>
            </section>
          </div>
        </section>
      </div>
    </main>
  );
}

function PersonalPage({ query, user, onSearch }) {
  const [personalData, setPersonalData] = useState(EMPTY_PERSONAL_DATA);
  const [loading, setLoading] = useState(Boolean(user));
  const [error, setError] = useState("");

  useEffect(() => {
    setPersonalData(EMPTY_PERSONAL_DATA);
    setError("");
    if (!user) {
      setLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    setLoading(true);
    fetch("/api/history", { signal: controller.signal })
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.error || "无法读取搜索历史");
        return data;
      })
      .then((data) => setPersonalData({
        queries: data.queries || [],
        profile: data.profile || [],
      }))
      .catch((reason) => {
        if (reason.name !== "AbortError") setError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [user?.id]);

  if (!user) {
    return (
      <main className="screen-page personal-page">
        <PageHeading title="个性化查询与推荐" subtitle="基于您的检索历史与兴趣，为您匹配校内信息资源" />
        <section className="personal-empty">
          <UserCircle size={42} />
          <h2>登录后查看搜索历史</h2>
          <p>登录账户后，您的检索记录和兴趣画像会显示在这里。</p>
          <div>
            <a className="primary-action" href="/login">登录</a>
            <a href="/register">注册账户</a>
          </div>
        </section>
      </main>
    );
  }

  const interests = String(user.interests || "").split(",").map((item) => item.trim()).filter(Boolean);
  const profileTerms = personalData.profile.slice(0, 4);
  const recentQueries = personalData.queries.slice(0, 6);
  const recommendationSeeds = [
    ...profileTerms.map((item) => ({ query: item.keyword, reason: "基于兴趣画像" })),
    ...interests.map((item) => ({ query: item, reason: "基于账号兴趣" })),
    ...recentQueries.map((item) => ({ query: item.query, reason: "基于检索历史" })),
    { query, reason: "基于当前主题" },
    ...HOT_QUERIES.map((item) => ({ query: item, reason: "热门资源补充" })),
  ];
  const recommendationItems = [];
  const seenRecommendations = new Set();
  recommendationSeeds.forEach((item) => {
    const seed = String(item.query || "").trim();
    if (!seed || seenRecommendations.has(seed)) return;
    seenRecommendations.add(seed);
    recommendationItems.push({ ...item, query: seed });
  });

  return (
    <main className="screen-page personal-page">
      <PageHeading title="个性化查询与推荐" subtitle="基于您的学术行为与兴趣，为您智能匹配校内高价值信息资源" />
      <div className="personal-layout">
        <aside className="profile-column">
          <section className="profile-card">
            <UserCircle size={42} />
            <div>
              <h2>{user.username}</h2>
              <p>当前登录账户</p>
            </div>
            <span className="profile-tag">已登录</span>
            <div className="interest-tags">
              {(interests.length ? interests : ["尚未设置兴趣"]).map((item) => <span key={item}>{item}</span>)}
            </div>
            <p className="profile-note">
              {profileTerms.length
                ? `画像关键词：${profileTerms.map((item) => item.keyword).join("、")}`
                : "搜索和点击结果后，将逐步生成兴趣画像。"}
            </p>
            <div className="profile-actions">
              <a href="/history">完整历史</a><a href="/logout">退出登录</a>
            </div>
          </section>
          <section className="history-card">
            <h2><History size={16} />最近搜索历史</h2>
            {loading ? <p className="history-message">正在读取记录...</p> : null}
            {error ? <p className="history-message error">{error}</p> : null}
            {!loading && !error && recentQueries.length === 0 ? <p className="history-message">暂无搜索记录。</p> : null}
            {!loading && !error && recentQueries.map((item) => (
              <a
                className="history-entry"
                href={`/search?q=${encodeURIComponent(item.query)}&query_type=${encodeURIComponent(item.query_type)}`}
                key={`${item.timestamp}-${item.query}`}
              >
                <strong>{item.query}<ExternalLink size={12} /></strong>
                <span>{formatDate(item.timestamp)} · {item.result_count} 条结果</span>
              </a>
            ))}
          </section>
        </aside>
        <section className="personal-main">
          <article className="comparison">
            <header><Sparkles size={18} />关键词“{query}”的个性化排序对比</header>
            <div className="comparison-columns">
              <RecommendationColumn title="A 普通 / 个性化关闭" accent="muted" onSearch={onSearch} />
              <RecommendationColumn title="用户 B / 学生身份偏好" accent="teal" onSearch={onSearch} />
            </div>
          </article>
          <article className="recommend-feed">
            <h2><Sparkles size={17} />基于兴趣的资源推荐</h2>
            <div className="recommend-grid">
              {recommendationItems.slice(0, 4).map((item) => (
                <button
                  className="recommend-resource"
                  type="button"
                  key={item.query}
                  onClick={() => onSearch(item.query, "normal")}
                >
                  <div className="recommend-image" />
                  <strong>“{item.query}”相关资源</strong>
                  <span>{item.reason}</span>
                  <small>查看检索结果 <ArrowRight size={13} /></small>
                </button>
              ))}
            </div>
          </article>
        </section>
      </div>
    </main>
  );
}

function RecommendationColumn({ title, accent, onSearch }) {
  return (
    <section className={`recommend-column ${accent}`}>
      <h3>{title}</h3>
      {[
        "关于重点实验室开放通知的公告",
        "实验室大型仪器共享管理规定",
        "生物化学实验室开放时间安排",
      ].map((item, index) => (
        <button className="rank-item" type="button" key={item} onClick={() => onSearch(item, "normal")}>
          <span>{index + 1}</span>
          <div><strong>{item}</strong><small>相关度 {96 - index * 4}% · 校内资源</small></div>
          <ArrowRight size={13} />
        </button>
      ))}
    </section>
  );
}

function OverviewPage({ stats, indexCount }) {
  const summary = [
    [formatNumber(stats.total_web_pages), "网页总数"],
    [formatNumber(stats.total_documents), "文档资源"],
    ["PDF/DOC/XLS", "资源类型"],
    [formatNumber(indexCount || 593), "当前索引"],
    ["8", "核心模块"],
  ];
  return (
    <main className="screen-page overview-page">
      <section className="overview-banner">
        <h1>系统概览与管理运行总览</h1>
        <p>南开大学校内资源搜索引擎的数据统计与功能架构</p>
      </section>
      <div className="overview-stats">
        {summary.map(([value, label]) => (
          <section key={label}><strong>{value}</strong><span>{label}</span></section>
        ))}
      </div>
      <div className="overview-layout">
        <section>
          <h2>核心系统模块</h2>
          <div className="module-grid">
            {[
              ["搜索", "索引检索与排序"], ["文档", "多格式解析"], ["推荐", "画像与行为"],
              ["快照", "历史页面留存"], ["用户", "兴趣与历史"], ["监控", "运行统计"],
            ].map(([title, text]) => (
              <article key={title}><Sparkles size={17} /><strong>{title}</strong><p>{text}</p></article>
            ))}
          </div>
          <h2 className="architecture-title">系统架构流程</h2>
          <div className="pipeline">
            {["公开网页", "爬虫采集", "解析索引", "检索 API", "React 前端"].map((step, index) => (
              <div key={step}><span>{step}</span>{index < 4 && <ArrowRight size={15} />}</div>
            ))}
          </div>
        </section>
        <aside className="activity-panel">
          <h2>项目进展日志</h2>
          {[
            "爬虫任务已完成并生成页面快照",
            "全文索引构建完成，支持多类型筛选",
            "查询扩展与排序模型上线",
            "前端设计与可视化面板发布",
          ].map((line, index) => (
            <div key={line}><span>{index + 1}</span><p>{line}</p></div>
          ))}
        </aside>
      </div>
    </main>
  );
}

function ResultsPage({
  query,
  queryType,
  site,
  docType,
  onQueryChange,
  onQueryTypeChange,
  onSiteChange,
  onDocTypeChange,
  recentQueries,
  historyLoading,
  user,
  onPickHistoryQuery,
  onHistoryRequest,
  onSubmit,
  payload,
  submittedQuery,
  stats,
  indexCount,
  loading,
  error,
  page,
  onPageChange,
}) {
  const [historyOpen, setHistoryOpen] = useState(false);
  const results = payload.results || [];
  const totalPages = Math.max(1, Math.ceil((payload.total || 0) / 10));
  const openHistory = () => {
    if (!user) return;
    setHistoryOpen(true);
    onHistoryRequest();
  };
  const submit = (event) => {
    setHistoryOpen(false);
    onSubmit(event);
  };
  return (
    <main className="results-page">
      <section className="results-search-panel">
        <h1>南开大学校内资源搜索引擎</h1>
        <div className="query-tabs">
          {QUERY_TYPES.map((type) => (
            <button type="button" className={type.value === queryType ? "active" : ""} key={type.value} onClick={() => onQueryTypeChange(type.value)}>
              <strong>{type.label}</strong><span>{type.description}</span>
            </button>
          ))}
        </div>
        <div className="search-with-history results-history-container">
          <form className="result-search" onSubmit={submit}>
            <Search size={21} />
            <input
              value={query}
              onChange={(event) => onQueryChange(event.target.value)}
              onFocus={openHistory}
              onBlur={() => setHistoryOpen(false)}
              onKeyDown={(event) => {
                if (event.key === "Escape") setHistoryOpen(false);
              }}
              autoComplete="off"
              aria-controls={user && historyOpen ? "recent-search-history" : undefined}
              aria-expanded={Boolean(user && historyOpen)}
              aria-haspopup="listbox"
            />
            {query ? <button className="clear-query" type="button" onClick={() => onQueryChange("")}><X size={17} /></button> : null}
            <button type="submit" className="primary-action">搜索</button>
          </form>
          {user && historyOpen ? (
            <SearchHistoryMenu
              rows={recentQueries}
              loading={historyLoading}
              onPick={(item) => {
                setHistoryOpen(false);
                onPickHistoryQuery(item);
              }}
            />
          ) : null}
        </div>
        <div className="result-filters">
          <label><Globe2 size={16} /><input value={site} onChange={(event) => onSiteChange(event.target.value)} placeholder="站点: news.nankai.edu.cn" /></label>
          <label><FileText size={16} /><select value={docType} onChange={(event) => onDocTypeChange(event.target.value)}>{DOC_TYPES.map((type) => <option key={type.value} value={type.value}>{type.label}</option>)}</select></label>
          <button type="button"><Filter size={16} />更多筛选 <ChevronDown size={15} /></button>
        </div>
      </section>
      <div className="results-layout">
        <section className="result-column">
          <div className="result-summary">
            <div><h2>约 {formatNumber(payload.total)} 条结果</h2><p>当前查询：{submittedQuery}</p></div>
            <button type="button"><Filter size={16} />相关性排序</button>
          </div>
          {loading && <div className="result-state"><LoaderCircle className="spinner" size={21} />正在检索与重排...</div>}
          {error && <div className="result-state">{error}</div>}
          {!loading && !error && results.length === 0 && <div className="result-state">未找到匹配资源，请尝试新的关键词。</div>}
          {results.map((item, index) => (
            <ResultCard item={item} key={item.id || item.url} rank={(page - 1) * 10 + index + 1} query={submittedQuery} />
          ))}
          <div className="pagination">
            <button type="button" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>上一页</button>
            <span>{page} / {Math.min(totalPages, 10000)}</span>
            <button type="button" disabled={page >= totalPages} onClick={() => onPageChange(page + 1)}>下一页</button>
          </div>
        </section>
        <ResultsAside payload={payload} stats={stats} indexCount={indexCount} query={submittedQuery} />
      </div>
    </main>
  );
}

function ResultCard({ item, rank, query }) {
  const details = item.score_detail || {};
  const clickUrl = `/click?url=${encodeURIComponent(item.url || "")}&q=${encodeURIComponent(query)}&rank=${rank}&title=${encodeURIComponent(item.plain_title || "")}`;
  const snapshotUrl = item.snapshot_path
    ? `/snapshot?path=${encodeURIComponent(item.snapshot_path)}&url=${encodeURIComponent(item.url || "")}&crawled_at=${encodeURIComponent(item.crawled_at || "")}`
    : "";
  return (
    <article className="result-card">
      <span className="rank-number">{rank}</span>
      <div className="result-body">
        <a className="result-title" href={clickUrl} target="_blank" rel="noreferrer">
          <span dangerouslySetInnerHTML={{ __html: item.title || item.plain_title || item.url }} />
          <ExternalLink size={15} />
        </a>
        <a className="result-url" href={item.url} target="_blank" rel="noreferrer">{item.url}</a>
        <div className="meta-row">
          <span><Building2 size={13} />{item.site || "未知站点"}</span>
          <span><FileText size={13} />{String(item.doc_type || "html").toUpperCase()}</span>
          <span><CalendarDays size={13} />{formatDate(item.publish_time || item.crawled_at)}</span>
        </div>
        <p className="snippet" dangerouslySetInnerHTML={{ __html: item.snippet || "" }} />
        <div className="result-actions">
          {snapshotUrl && <a href={snapshotUrl}><BookOpen size={15} />网页快照</a>}
          <a href={`/api/recommend?url=${encodeURIComponent(item.url || "")}`}><Sparkles size={15} />相关推荐</a>
          <button type="button"><Bookmark size={15} />保存</button>
          <button type="button"><Share2 size={15} />分享</button>
        </div>
      </div>
      <div className="result-score">
        <strong>{Number(item.final_score || 0).toFixed(2)}</strong>
        <span>综合相关</span>
        <ScoreBar label="文本" value={details.bm25_score ?? item.bm25_score} />
        <ScoreBar label="链接" value={details.link_score ?? item.link_score} />
      </div>
    </article>
  );
}

function ScoreBar({ label, value }) {
  return (
    <small className="score-bar"><span>{label}</span><i style={{ "--width": scorePercent(value) }} /></small>
  );
}

function ResultsAside({ payload, stats, indexCount, query }) {
  const expandedTerms = (payload.expanded_terms || []).slice(0, 4).map((item) => {
    if (typeof item === "string") return { label: item, key: item };
    const label = item.term || item.word || "";
    const weight = Number.isFinite(Number(item.weight)) ? ` ${Number(item.weight).toFixed(2)}` : "";
    return { label: `${label}${weight}`.trim(), key: `${label}-${weight}` };
  }).filter((item) => item.label);

  return (
    <aside className="results-aside">
      <section className="side-panel">
        <h2>Collection Overview <Library size={16} /></h2>
        <div className="collection-grid">
          {[["网页", stats.total_web_pages], ["文档", stats.total_documents], ["快照", stats.total_snapshots], ["索引", indexCount || 0]].map(([label, value]) => (
            <span key={label}><strong>{formatNumber(value)}</strong>{label}</span>
          ))}
        </div>
      </section>
      <section className="side-panel intelligence">
        <h2>Query Intelligence <Sparkles size={16} /></h2>
        <p>意图 <strong>{payload.route?.intent || "normal"}</strong></p>
        <p>查询 <strong>{query}</strong></p>
        <div>{expandedTerms.map((term) => <span key={term.key}>{term.label}</span>)}</div>
      </section>
      <section className="side-panel">
        <h2>Ranking Weights <SlidersHorizontal size={16} /></h2>
        <ScoreBar label="BM25" value={0.78} />
        <ScoreBar label="链接" value={0.48} />
        <ScoreBar label="画像" value={0.33} />
      </section>
    </aside>
  );
}

function PageHeading({ title, subtitle }) {
  return (
    <header className="page-heading">
      <h1>{title}</h1>
      <p>{subtitle}</p>
    </header>
  );
}

function Footer() {
  return (
    <footer className="footer">
      <div className="footer-brand">
        <strong>南开大学 Nankai University</strong>
        <span>© 南开大学 Nankai University · 校内资源搜索引擎</span>
      </div>
      <nav>
        <div><strong>关于</strong><a href="/">关于我们</a><a href="/">使用说明</a></div>
        <div><strong>支持</strong><a href="/">隐私政策</a><a href="/">联系方式</a></div>
      </nav>
    </footer>
  );
}
