from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.auth import authenticate, create_user, current_user
from app.click_feedback import recent_clicks, record_click
from app.config import BASE_DIR, DATA_DIR, ES_INDEX, INTEREST_TAGS, SNAPSHOT_DIR, ensure_dirs
from app.database import db, init_db
from app.models import SearchParams
from app.recommend import recommend_by_url, suggestions
from app.search_service import SearchService, check_es, get_es, log_click
from app.user_profile import extract_profile_keywords, top_user_profile_rows, update_user_profile

ensure_dirs()
init_db()

app = FastAPI(title="NKU Web Search Engine")
app.add_middleware(SessionMiddleware, secret_key="nku-hw4-demo-secret")
app.mount("/static", StaticFiles(directory=BASE_DIR / "app" / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "app" / "templates")


def tpl(request: Request, name: str, context: dict | None = None) -> HTMLResponse:
    ctx = context or {}
    ctx["request"] = request
    ctx["user"] = current_user(request)
    ctx["interest_tags"] = INTEREST_TAGS
    return templates.TemplateResponse(name, ctx)


def _repair_mojibake_text(value: str) -> str:
    if not any(marker in value for marker in ("Ã", "Â", "â", "ä", "å", "æ", "è", "é", "ç", "ã", "\u0080", "\u0081", "\u0082", "\u0083", "\u0084", "\u0085")):
        return value
    try:
        repaired = value.encode("latin-1").decode("utf-8")
    except UnicodeError:
        return value
    return repaired if repaired else value


def _repair_mojibake(value):
    if isinstance(value, str):
        return _repair_mojibake_text(value)
    if isinstance(value, list):
        return [_repair_mojibake(item) for item in value]
    if isinstance(value, dict):
        return {key: _repair_mojibake(item) for key, item in value.items()}
    return value


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return tpl(request, "react.html")


@app.get("/api/app-state")
def api_app_state(request: Request) -> JSONResponse:
    ok, error = check_es()
    stats_path = DATA_DIR / "crawl_stats.json"
    stats = {}
    if stats_path.exists():
        try:
            stats = json.loads(stats_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            stats = {}
    index_count = None
    if ok:
        try:
            index_count = get_es().count(index=ES_INDEX).get("count")
        except Exception:
            index_count = None
    user = current_user(request)
    safe_user = {"id": user["id"], "username": user["username"], "interests": user.get("interests", "")} if user else None
    return JSONResponse({"es_ok": ok, "es_error": error, "user": safe_user, "stats": stats, "index_count": index_count})


@app.get("/api/search")
def api_search(
    request: Request,
    q: str = "",
    query_type: str = "normal",
    site: str = "",
    doc_type: str = "",
    page: int = 1,
    size: int = 10,
) -> JSONResponse:
    user = current_user(request)
    params = SearchParams(
        q=q,
        query_type=query_type,
        site=site or None,
        doc_type=doc_type or None,
        page=max(page, 1),
        size=min(max(size, 5), 20),
    )
    try:
        payload = SearchService().search(params, user=user)
        payload.pop("raw_query", None)
        payload = _repair_mojibake(payload)
        return JSONResponse({"ok": True, "payload": payload})
    except RuntimeError as exc:
        return JSONResponse({"ok": False, "error": str(exc), "payload": {"total": 0, "results": [], "route": {}, "expanded_terms": []}}, status_code=503)


@app.get("/api/history")
def api_history(request: Request) -> JSONResponse:
    user = current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "请先登录后查看搜索历史"}, status_code=401)
    with db() as conn:
        query_rows = conn.execute(
            """
            SELECT query, query_type, timestamp, result_count
            FROM query_logs
            WHERE user_id = ?
            ORDER BY timestamp DESC
            LIMIT 20
            """,
            (user["id"],),
        ).fetchall()
    profile_rows = top_user_profile_rows(user["id"], limit=8)
    payload = {
        "ok": True,
        "queries": [dict(row) for row in query_rows],
        "profile": [dict(row) for row in profile_rows],
    }
    return JSONResponse(_repair_mojibake(payload))


@app.get("/search", response_class=HTMLResponse)
def search(
    request: Request,
    q: str = "",
    query_type: str = "normal",
    site: str = "",
    doc_type: str = "",
    page: int = 1,
) -> HTMLResponse:
    return tpl(request, "react.html")


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> HTMLResponse:
    return tpl(request, "login.html")


@app.post("/login", response_class=HTMLResponse)
def login_submit(request: Request, username: str = Form(...), password: str = Form(...)):
    user = authenticate(username, password)
    if not user:
        return tpl(request, "login.html", {"error": "用户名或密码错误"})
    request.session["user_id"] = user["id"]
    return RedirectResponse("/", status_code=303)


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request) -> HTMLResponse:
    return tpl(request, "register.html")


@app.post("/register", response_class=HTMLResponse)
def register_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    interests: list[str] = Form(default=[]),
):
    ok, message = create_user(username, password, interests)
    if not ok:
        return tpl(request, "register.html", {"error": message, "selected": interests})
    user = authenticate(username, password)
    if user:
        request.session["user_id"] = user["id"]
    return RedirectResponse("/", status_code=303)


@app.get("/logout")
def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@app.get("/history", response_class=HTMLResponse)
def history(request: Request) -> HTMLResponse:
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM query_logs WHERE user_id = ? ORDER BY timestamp DESC LIMIT 100",
            (user["id"],),
        ).fetchall()
    profile_rows = top_user_profile_rows(user["id"])
    click_rows = recent_clicks(user["id"])
    return tpl(request, "history.html", {"rows": rows, "profile_rows": profile_rows, "click_rows": click_rows})


@app.get("/popular", response_class=HTMLResponse)
def popular(request: Request) -> HTMLResponse:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT query, query_type, COUNT(*) AS count, MAX(timestamp) AS last_time
            FROM query_logs
            GROUP BY query, query_type
            ORDER BY count DESC, last_time DESC
            LIMIT 50
            """
        ).fetchall()
    return tpl(request, "popular.html", {"rows": rows})


@app.get("/snapshot", response_class=HTMLResponse)
def snapshot(request: Request, path: str = Query(...), url: str = "", crawled_at: str = "") -> HTMLResponse:
    user = current_user(request)
    if user and url:
        update_user_profile(user["id"], extract_profile_keywords(url, limit=4), delta=0.3)
    requested = (BASE_DIR / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    try:
        allowed_root = SNAPSHOT_DIR.resolve()
        if not str(requested).startswith(str(allowed_root)):
            raise ValueError("快照路径不在 data/snapshots 目录内")
        content = requested.read_text(encoding="utf-8", errors="ignore")
        error = ""
    except Exception as exc:
        content = ""
        error = f"无法读取快照：{exc}"
    return tpl(request, "snapshot.html", {"content": content, "error": error, "url": url, "crawled_at": crawled_at})


@app.get("/view")
def view_result(request: Request, url: str, title: str = "") -> RedirectResponse:
    user = current_user(request)
    log_click(user["id"] if user else None, url, title)
    return RedirectResponse(url, status_code=302)


@app.get("/click")
def click_result(
    request: Request,
    url: str,
    q: str = "",
    rank: int = 0,
    title: str = "",
) -> RedirectResponse:
    user = current_user(request)
    record_click(user["id"] if user else None, q, url, rank, title)
    return RedirectResponse(url, status_code=302)


@app.get("/api/suggest")
def api_suggest(q: str = "") -> JSONResponse:
    return JSONResponse({"suggestions": suggestions(q)})


@app.get("/api/recommend")
def api_recommend(url: str) -> JSONResponse:
    return JSONResponse({"recommendations": recommend_by_url(url)})


def urlquote_filter(value: str) -> str:
    return quote(value or "", safe="")


templates.env.filters["urlquote"] = urlquote_filter
