"""把活动推荐 Agent 包成本地 HTTP 服务（只监听 127.0.0.1）。

录入页：http://127.0.0.1:8000/
看板页：http://127.0.0.1:8000/board
接口文档：http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Lock
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from app import auth, details, status as status_service
from app.config import Settings
from app import profile as profile_service
from app.parser import parse_message
from app.pipeline import ActivityWorkflow
from app.store import ActivityStore
from pages import BOARD_PAGE, LOGIN_PAGE, PROFILE_PAGE, UPLOAD_PAGE

app = FastAPI(
    title="校园活动推荐 Agent",
    description="录入群消息 → 生成推荐卡片 → 看板展示",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
_settings = Settings.from_env()
DB_PATH = str(BASE_DIR / _settings.db_path) if not Path(_settings.db_path).is_absolute() else _settings.db_path
LEGACY_JSON = str(BASE_DIR / "data" / "activities.json")
store = ActivityStore(DB_PATH, LEGACY_JSON)

DEMO_MESSAGE = """积分类型： 文体积分✅ 数量： 1
推荐等级： ⭐️⭐️
活动人数： 150
推文链接：👉https://mp.weixin.qq.com/s/GF1UI_0cxwwc2PP3TEzHJw
点击推文下方“写留言”可快速跳转至微信
报名问卷： https://jsj.top/f/zkMsFT
开始时间： -
"""


class AnalyzeRequest(BaseModel):
    message: str = Field(..., description="群里转发的活动消息原文")
    strategy: Optional[str] = Field(
        None, description="覆盖 .env 的 AGENT_STRATEGY：auto / llm / rule"
    )
    include_details: bool = Field(True, description="是否返回解析字段与分析中间结果")
    output_format: Optional[str] = Field(None, description="full（默认 5 行）或 compact（3 行）")


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=300, description="关于这个活动的问题")
    history: List[Dict[str, str]] = Field(default_factory=list, description="最近几轮问答")


class AuthRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=32)
    password: str = Field(..., min_length=6)


class BatchRequest(BaseModel):
    messages: List[str] = Field(..., min_length=1, max_length=50)
    strategy: Optional[str] = Field(None, description="覆盖 AGENT_STRATEGY：auto / llm / rule")


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6)


def _bearer(authorization: Optional[str]) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return None


def _require_user(authorization: Optional[str]) -> dict:
    user = auth.user_by_token(DB_PATH, _bearer(authorization))
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    return user


def _require_admin(authorization: Optional[str]) -> dict:
    user = _require_user(authorization)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def _workflow(strategy: Optional[str], output_format: Optional[str] = None) -> ActivityWorkflow:
    settings = Settings.from_env()
    if strategy:
        if strategy not in ("auto", "llm", "rule"):
            raise HTTPException(status_code=400, detail="strategy 只能是 auto / llm / rule")
        settings = replace(settings, strategy=strategy)
    if output_format:
        if output_format not in ("compact", "full"):
            raise HTTPException(status_code=400, detail="output_format 只能是 compact / full")
        settings = replace(settings, output_format=output_format)
    # 每次请求新建实例，避免 warnings 在并发请求间串台
    return ActivityWorkflow(settings)


@app.get("/", response_class=HTMLResponse, summary="录入页")
def upload_page() -> str:
    token = Settings.from_env().api_token
    return (UPLOAD_PAGE
            .replace("__SAMPLE__", json.dumps(DEMO_MESSAGE, ensure_ascii=False))
            .replace("__API_TOKEN__", json.dumps(token)))


@app.get("/login", response_class=HTMLResponse, summary="登录/注册页")
def login_page() -> str:
    return LOGIN_PAGE


@app.get("/profile", response_class=HTMLResponse, summary="我的积分档案")
def profile_page() -> str:
    return PROFILE_PAGE.replace("__QUERY_URL__", profile_service.QUERY_URL)


@app.get("/board", response_class=HTMLResponse, summary="看板页")
def board_page() -> str:
    return BOARD_PAGE


@app.get("/health", summary="健康检查")
def health() -> dict:
    settings = Settings.from_env()
    return {
        "status": "ok",
        "config": settings.as_safe_dict(),
        "board": "http://127.0.0.1:8000/board",
        "docs": "http://127.0.0.1:8000/docs",
    }


@app.post("/api/auth/register", summary="注册")
def register(payload: AuthRequest) -> dict:
    try:
        user = auth.create_user(DB_PATH, payload.username, payload.password, role="user")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    token = auth.authenticate(DB_PATH, payload.username, payload.password)
    return {"token": token, "user": user}


@app.post("/api/auth/login", summary="登录")
def login(payload: AuthRequest) -> dict:
    token = auth.authenticate(DB_PATH, payload.username, payload.password)
    if not token:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return {"token": token, "user": auth.user_by_token(DB_PATH, token)}


@app.get("/api/auth/me", summary="当前用户")
def me(authorization: Optional[str] = Header(None)) -> dict:
    user = auth.user_by_token(DB_PATH, _bearer(authorization))
    if not user:
        raise HTTPException(status_code=401, detail="未登录或会话已过期")
    return user


@app.post("/api/auth/logout", summary="退出登录")
def logout(authorization: Optional[str] = Header(None)) -> dict:
    auth.logout(DB_PATH, _bearer(authorization))
    return {"ok": True}


@app.post("/api/auth/change-password", summary="修改密码")
def change_password(payload: ChangePasswordRequest,
                    authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    try:
        ok = auth.change_password(DB_PATH, user["id"], payload.old_password, payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=401, detail="原密码错误")
    return {"ok": True}


@app.get("/api/profile", summary="当前用户积分档案")
def get_profile(authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    signup_points = {key: 0.0 for key, _, _ in profile_service.MODULES}
    for activity_id in details.signup_ids(DB_PATH, user["id"]):
        activity = store.get(activity_id)
        if not activity:
            continue
        info = profile_service.module_info(activity)
        signup_points[info["module"]] += float(info["activity_points"] or 0)
    return {"profile": profile_service.get_profile(DB_PATH, user["id"]),
            "modules": [{"key": k, "label": label, "target": target}
                        for k, label, target in profile_service.MODULES],
            "signup_points": signup_points,
            "query_url": profile_service.QUERY_URL}


@app.put("/api/profile", summary="保存当前用户积分档案")
def put_profile(payload: dict, authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    try:
        profile = profile_service.save_profile(DB_PATH, user["id"], payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"profile": profile}


@app.get("/api/recommendations", summary="个性化推荐指数")
def recommendations(authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    profile = profile_service.get_profile(DB_PATH, user["id"])
    items = [profile_service.personalize(item, profile) for item in store.list()]
    items = [{**item, **profile_service.module_info(item)} for item in items]
    items = [status_service.enrich(item) for item in items]
    items.sort(key=lambda item: item["personal_index"], reverse=True)
    return {"items": items, "profile": profile, "username": user["username"]}


@app.post("/api/activities/{item_id}/analyze", summary="AI 分析活动详细要求（流式）")
def analyze_activity_detail(item_id: str, authorization: Optional[str] = Header(None)):
    user = _require_user(authorization)
    item = store.get(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="活动不存在")
    cached = details.clean_detail_text(details.get_analysis(DB_PATH, user["id"], item_id) or "")

    # 正文缺失时按真实链接现抓，保证 AI 读到的是原文而非占位文字
    if not cached:
        item = details.ensure_article_text(item, DB_PATH, Settings.from_env())

    def generate():
        if cached:
            yield cached
            return
        collected: List[str] = []
        for piece in details.ai_analyze_activity_stream(item, Settings.from_env()):
            collected.append(piece)
            yield piece
        details.save_analysis(
            DB_PATH, user["id"], item_id,
            details.clean_detail_text("".join(collected)),
        )

    return StreamingResponse(
        generate(),
        media_type="text/plain; charset=utf-8",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@app.post("/api/activities/{item_id}/ask", summary="就活动内容向 AI 短答提问")
def ask_activity(item_id: str, payload: AskRequest,
                 authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    item = store.get(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="活动不存在")
    analysis = details.get_analysis(DB_PATH, user["id"], item_id) or ""
    item = details.ensure_article_text(item, DB_PATH, Settings.from_env())
    answer = details.ask_activity(
        item, payload.question, payload.history, Settings.from_env(), analysis
    )
    return {"answer": answer}


@app.get("/api/favorites", summary="我的收藏")
def list_favorites(authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    return {"ids": details.favorite_ids(DB_PATH, user["id"])}


@app.post("/api/favorites/{item_id}", summary="收藏活动")
def add_favorite(item_id: str, authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    if not store.get(item_id):
        raise HTTPException(status_code=404, detail="活动不存在")
    details.add_favorite(DB_PATH, user["id"], item_id)
    return {"favorited": True}


@app.delete("/api/favorites/{item_id}", summary="取消收藏")
def remove_favorite(item_id: str, authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    details.remove_favorite(DB_PATH, user["id"], item_id)
    return {"favorited": False}


@app.get("/api/statuses", summary="活动状态选项")
def list_statuses() -> dict:
    return {"items": status_service.options()}


@app.get("/api/signups", summary="我的报名")
def list_signups(authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    return {"ids": details.signup_ids(DB_PATH, user["id"])}


@app.post("/api/signups/{item_id}", summary="标记已报名")
def add_signup(item_id: str, authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    if not store.get(item_id):
        raise HTTPException(status_code=404, detail="活动不存在")
    details.add_signup(DB_PATH, user["id"], item_id)
    return {"signed_up": True}


@app.delete("/api/signups/{item_id}", summary="取消报名标记")
def remove_signup(item_id: str, authorization: Optional[str] = Header(None)) -> dict:
    user = _require_user(authorization)
    details.remove_signup(DB_PATH, user["id"], item_id)
    return {"signed_up": False}


@app.get("/api/activities", summary="看板列表")
def list_activities() -> dict:
    items = [{**item, **profile_service.module_info(item)} for item in store.list()]
    return {"items": [status_service.enrich(item) for item in items]}


@app.get("/api/activities/{item_id}", summary="看板详情")
def get_activity(item_id: str) -> dict:
    item = store.get(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="活动不存在")
    return item


@app.delete("/api/activities/{item_id}", summary="管理员删除活动")
def delete_activity(item_id: str, authorization: Optional[str] = Header(None)) -> dict:
    _require_admin(authorization)
    if not store.delete(item_id):
        raise HTTPException(status_code=404, detail="活动不存在")
    return {"deleted": item_id}


@app.post("/api/activities", summary="管理员录入活动并加入看板")
def create_activity(payload: AnalyzeRequest,
                    authorization: Optional[str] = Header(None),
                    x_api_token: Optional[str] = Header(None)) -> dict:
    if not payload.message.strip():
        raise HTTPException(status_code=422, detail="message 不能为空")
    expected = Settings.from_env().api_token
    valid_api_token = bool(expected) and x_api_token == expected
    if not valid_api_token:
        _require_admin(authorization)

    # 先查重：命中就不读网页、不调用 LLM，直接拒绝
    parsed = parse_message(payload.message)
    duplicate = store.find_duplicate(
        article_url=parsed.article_url, form_url=parsed.form_url
    )
    if duplicate:
        raise HTTPException(status_code=409, detail={
            "message": "活动已存在，未重复录入或解析",
            "id": duplicate["id"],
            "title": duplicate.get("title", ""),
        })

    try:
        result = _workflow(payload.strategy, "full").run(payload.message)
        # 解析后再按标题+活动时间兜底查重
        duplicate = store.find_duplicate(
            title=result.article.title or "",
            activity_time=result.analysis.activity_time,
            article_url=parsed.article_url,
            form_url=parsed.form_url,
        )
        if duplicate:
            raise HTTPException(status_code=409, detail={
                "message": "活动已存在，未重复录入",
                "id": duplicate["id"],
                "title": duplicate.get("title", ""),
            })
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"工作流执行失败：{exc}") from exc
    item = store.add(result)
    return {"item": item, "output": result.output, "warnings": result.warnings}


@app.post("/api/activities/batch", summary="管理员批量录入活动")
def create_activities_batch(payload: BatchRequest,
                            authorization: Optional[str] = Header(None),
                            x_api_token: Optional[str] = Header(None)) -> dict:
    settings = Settings.from_env()
    expected = settings.api_token
    if not (bool(expected) and x_api_token == expected):
        _require_admin(authorization)

    seen = set()
    lock = Lock()

    def process(index: int, raw: str) -> dict:
        raw = raw.strip()
        if not raw:
            return {"index": index, "status": "skipped", "reason": "空消息"}
        parsed = parse_message(raw)
        first_form = parsed.form_urls[0] if parsed.form_urls else ""
        key = (ActivityStore._norm_url(parsed.article_url)
               or ActivityStore._norm_url(first_form) or raw[:200])
        with lock:
            if key in seen:
                return {"index": index, "status": "skipped", "reason": "本批次内重复"}
            seen.add(key)

        duplicate = store.find_duplicate(
            article_url=parsed.article_url, form_url=parsed.form_url
        )
        if duplicate:
            return {"index": index, "status": "skipped",
                    "reason": "看板中已存在", "id": duplicate["id"]}

        try:
            result = _workflow(payload.strategy, "full").run(raw)
        except Exception as exc:  # noqa: BLE001
            return {"index": index, "status": "failed",
                    "reason": f"{type(exc).__name__}: {exc}"}

        duplicate = store.find_duplicate(
            title=result.article.title or "",
            activity_time=result.analysis.activity_time,
            article_url=parsed.article_url,
            form_url=parsed.form_url,
        )
        if duplicate:
            return {"index": index, "status": "skipped",
                    "reason": "看板中已存在", "id": duplicate["id"]}

        item = store.add(result)
        return {"index": index, "status": "created", "id": item["id"],
                "title": item["title"], "category": item["category"], "score": item["score"]}

    with ThreadPoolExecutor(max_workers=settings.batch_workers) as pool:
        results = list(pool.map(lambda pair: process(*pair), enumerate(payload.messages)))

    summary = {
        "total": len(results),
        "created": sum(1 for r in results if r["status"] == "created"),
        "skipped": sum(1 for r in results if r["status"] == "skipped"),
        "failed": sum(1 for r in results if r["status"] == "failed"),
    }
    return {"summary": summary, "results": results}


@app.post("/api/parse", summary="只解析群消息字段，不读取网页")
def parse(payload: AnalyzeRequest) -> dict:
    message = parse_message(payload.message)
    return {"fields": message.as_dict()}


@app.post("/api/analyze", summary="完整工作流：产出推荐卡片（不写入看板）")
def analyze(payload: AnalyzeRequest) -> dict:
    if not payload.message.strip():
        raise HTTPException(status_code=422, detail="message 不能为空")
    try:
        result = _workflow(payload.strategy, payload.output_format).run(payload.message)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"工作流执行失败：{exc}") from exc

    response: dict = {
        "output": result.output,
        "output_format": Settings.from_env().output_format if not payload.output_format else payload.output_format,
        "engine": result.analysis.engine,
        "links": {
            "报名问卷": result.analysis.form_url,
            "报名问卷列表": result.analysis.form_urls,
            "原文链接": result.analysis.article_url,
        },
        "category": result.analysis.category,
        "warnings": result.warnings,
        "article": {
            "title": result.article.title,
            "source": result.article.source,
            "ok": result.article.ok,
            "error": result.article.error,
        },
    }
    if payload.include_details:
        response["fields"] = result.message.as_dict()
        response["analysis"] = result.analysis.as_dict()
    return response

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="127.0.0.1", port=8000)
