"""内容读取层：优先走 MCP，失败时降级为直连 HTTP 抓取。

MCP 配置格式与 Claude Desktop / Cursor 通用：mcp_servers.json
{
  "mcpServers": {
    "weixin-reader": {"command": "python", "args": [".../src/server.py"]},
    "web-fetch": {"command": "uvx", "args": ["mcp-server-fetch"]}
  }
}
可选字段 "tool" 用于指定工具名；不填则自动从工具列表里按关键词匹配。
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
import time
from collections import OrderedDict
from datetime import datetime
from threading import Lock, local
from typing import Any, Dict, List, Optional, Tuple

import requests
from requests.adapters import HTTPAdapter

from .models import Article

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

_thread_local = local()
_cache_lock = Lock()
_article_cache: "OrderedDict[Tuple[str, str], Tuple[float, Article]]" = OrderedDict()
_CACHE_TTL = 300      # 成功结果缓存 5 分钟
_NEG_CACHE_TTL = 60   # 失败结果短暂缓存，避免同一坏链接反复耗时
_CACHE_MAX = 200


def _session() -> requests.Session:
    """每线程复用 Session，共享连接池，减少 TCP/TLS 握手。"""
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        adapter = HTTPAdapter(pool_connections=20, pool_maxsize=20)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        _thread_local.session = session
    return session


def _cache_get(key: Tuple[str, str]) -> Optional[Article]:
    with _cache_lock:
        item = _article_cache.get(key)
        if not item:
            return None
        created, article = item
        ttl = _CACHE_TTL if article.ok else _NEG_CACHE_TTL
        if time.monotonic() - created > ttl:
            _article_cache.pop(key, None)
            return None
        _article_cache.move_to_end(key)
        return article


def _cache_put(key: Tuple[str, str], article: Article) -> None:
    with _cache_lock:
        _article_cache[key] = (time.monotonic(), article)
        _article_cache.move_to_end(key)
        while len(_article_cache) > _CACHE_MAX:
            _article_cache.popitem(last=False)


# --------------------------------------------------------------------------- #
# 直连降级抓取
# --------------------------------------------------------------------------- #

def _strip_html(fragment: str) -> str:
    fragment = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h\d>", "\n", fragment)
    fragment = re.sub(r"(?s)<[^>]+>", " ", fragment)
    text = html.unescape(fragment)
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _extract_wechat_body(page: str) -> str:
    """只取公众号正文 div#js_content，避免抓到整页推荐、脚本等噪声。"""
    marker = re.search(r'id\s*=\s*["\']js_content["\']', page)
    if not marker:
        return _strip_html(page)
    start = page.find(">", marker.end())
    if start < 0:
        return _strip_html(page)
    depth, pos = 1, start + 1
    pattern = re.compile(r"<div\b|</div\s*>", re.I)
    while pos < len(page) and depth > 0:
        match = pattern.search(page, pos)
        if not match:
            break
        depth += 1 if match.group(0).lower().startswith("<div") else -1
        pos = match.end()
    return _strip_html(page[start:pos])


def _extract_title(page: str) -> str:
    match = re.search(r"var\s+msg_title\s*=\s*'([^']*)'", page)
    if match:
        return html.unescape(match.group(1))
    match = re.search(r"(?is)<title[^>]*>(.*?)</title>", page)
    return _strip_html(match.group(1)) if match else ""


def _extract_publish_time(page: str) -> str:
    match = re.search(r"var\s+ct\s*=\s*[\"'](\d{10})[\"']", page)
    if match:
        return datetime.fromtimestamp(int(match.group(1))).strftime("%Y-%m-%d")
    match = re.search(r"(20\d{2}年\d{1,2}月\d{1,2}日)", page)
    return match.group(1) if match else ""


def fetch_http(url: str, timeout: int = 20, is_wechat: bool = False) -> Article:
    key = (url.strip(), "weixin" if is_wechat else "web")
    cached = _cache_get(key)
    if cached is not None:
        return cached
    article = Article(url=url, source="http-fallback")
    try:
        response = _session().get(
            url,
            headers={"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"},
            timeout=timeout,
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding or response.encoding
        page = response.text
        article.title = _extract_title(page)
        article.publish_time = _extract_publish_time(page)
        article.text = _extract_wechat_body(page) if is_wechat else _strip_html(page)
        article.ok = bool(article.text.strip())
        if not article.ok:
            article.error = "页面正文为空（可能是动态渲染）"
    except Exception as exc:  # noqa: BLE001 - 降级路径需要吞掉所有异常并留痕
        article.error = f"{type(exc).__name__}: {exc}"
    _cache_put(key, article)
    return article


# --------------------------------------------------------------------------- #
# MCP 客户端
# --------------------------------------------------------------------------- #

class MCPClient:
    """按需连接 MCP server；未安装 SDK / 未配置 / 调用失败都返回 None。"""

    _disabled: set = set()  # 进程内熔断：同一份坏配置不再逐条重试

    def __init__(self, config_path: Optional[str] = None, env: Optional[Dict[str, str]] = None):
        self.config_path = config_path or os.getenv("MCP_CONFIG", "mcp_servers.json")
        self.env = env or {}
        self._servers: Dict[str, Dict[str, Any]] = {}
        self._config_error = ""
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fh:
                    self._servers = json.load(fh).get("mcpServers", {})
            except Exception as exc:  # noqa: BLE001
                self._config_error = str(exc)
        else:
            self._config_error = f"未找到 {self.config_path}"
        self._cache_key = json.dumps(self._servers, sort_keys=True, ensure_ascii=False)

    @property
    def configured(self) -> bool:
        return bool(self._servers) and self._cache_key not in self._disabled

    @staticmethod
    def _pick_tool(tools: List[Any], keywords: List[str]) -> Optional[str]:
        names = [getattr(tool, "name", None) or (tool.get("name") if isinstance(tool, dict) else None)
                 for tool in tools]
        names = [name for name in names if name]
        for keyword in keywords:
            for name in names:
                if keyword.lower() in name.lower():
                    return name
        return names[0] if names else None

    @staticmethod
    def _tool_text(result: Any) -> str:
        chunks: List[str] = []
        for item in getattr(result, "content", []) or []:
            text = getattr(item, "text", None)
            if text:
                chunks.append(text)
        if not chunks and isinstance(result, dict):
            chunks.append(json.dumps(result, ensure_ascii=False))
        return "\n".join(chunks)

    @staticmethod
    def _article_from_tool_output(tool_output: str, url: str, source: str) -> Article:
        article = Article(url=url, source=source)
        try:
            data = json.loads(tool_output)
        except (ValueError, TypeError):
            data = None
        if isinstance(data, dict):
            content = (data.get("content") or data.get("text")
                       or data.get("content_markdown") or data.get("content_text") or "")
            article.title = str(data.get("title") or "")
            article.publish_time = str(
                data.get("publish_time") or data.get("publishTime") or data.get("published_at") or ""
            )
            article.text = str(content)
            success = data.get("success", data.get("ok", True))
            article.ok = bool(success) and bool(article.text.strip())
            article.error = str(data.get("error") or data.get("message") or "") if not article.ok else ""
        else:
            article.text = tool_output.strip()
            article.ok = bool(article.text)
        return article

    async def _call_async(self, server_name: str, config: Dict[str, Any],
                          keywords: List[str], arguments: Dict[str, Any]) -> Optional[Article]:
        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
        except ImportError as exc:
            raise RuntimeError("未安装 mcp SDK，请先 pip install mcp") from exc

        url = arguments["url"]
        env = {**os.environ, **config.get("env", {}), **self.env}
        transport = config.get("transport", "")

        async def _run_session(session: ClientSession, source: str) -> Optional[Article]:
            await session.initialize()
            tool_list = await session.list_tools()
            tools = getattr(tool_list, "tools", tool_list)
            tool_name = config.get("tool") or self._pick_tool(tools, keywords)
            if not tool_name:
                raise RuntimeError(f"{server_name} 没有可用工具")
            result = await session.call_tool(tool_name, arguments)
            return self._article_from_tool_output(self._tool_text(result), url, source)

        if config.get("url") and transport in ("streamable-http", "http", "sse"):
            if transport == "sse":
                from mcp.client.sse import sse_client
                ctx = sse_client(config["url"], headers=config.get("headers"))
            else:
                from mcp.client.streamable_http import streamablehttp_client
                ctx = streamablehttp_client(config["url"], headers=config.get("headers"))
            async with ctx as transport_io:
                read, write = transport_io[0], transport_io[1]
                async with ClientSession(read, write) as session:
                    return await _run_session(session, f"mcp:{server_name}")
        else:
            if not config.get("command"):
                raise RuntimeError(f"{server_name} 缺少 command 或 url 配置")
            params = StdioServerParameters(
                command=config["command"],
                args=config.get("args", []),
                env=env,
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    return await _run_session(session, f"mcp:{server_name}")

    def fetch(self, url: str, kind: str) -> Optional[Article]:
        """kind: 'weixin' 或 'web'。失败返回 None，由调用方决定降级。"""
        if not self.configured:
            return None
        self.last_error = ""
        keywords = ["read_weixin_article", "weixin", "wechat", "article"] if kind == "weixin" \
            else ["fetch", "web", "read"]
        candidates = [(name, cfg) for name, cfg in self._servers.items()
                      if kind == "weixin"
                      and any(k in name.lower() for k in ("weixin", "wechat", "wx"))
                      or kind == "web"
                      and not any(k in name.lower() for k in ("weixin", "wechat", "wx"))]
        last_error = ""
        for name, cfg in candidates:
            try:
                article = asyncio.run(self._call_async(name, cfg, keywords, {"url": url}))
                if article and article.ok:
                    return article
                last_error = (article.error if article else "") or f"{name}: 未返回结果"
            except Exception as exc:  # noqa: BLE001
                last_error = f"{name}: {type(exc).__name__}: {exc}"
        if candidates:
            self.last_error = last_error
            # 连续失败说明这份 MCP 配置在当前环境不可用，后续请求直接走直连
            self._disabled.add(self._cache_key)
        return None


class ContentReader:
    """对外统一入口：MCP 优先，HTTP 兜底，记录每一步的告警。"""

    def __init__(self, mcp: Optional[MCPClient] = None, timeout: int = 20):
        self.mcp = mcp if mcp is not None else MCPClient()
        self.timeout = timeout
        self.warnings: List[str] = []
        self._lock = Lock()

    def _warn(self, message: str) -> None:
        with self._lock:
            self.warnings.append(message)

    def read(self, url: str, kind: str, use_mcp: bool = True) -> Article:
        if not url:
            return Article(url="", error="未提供链接")
        if use_mcp and self.mcp.configured:
            try:
                article = self.mcp.fetch(url, kind)
            except Exception as exc:  # noqa: BLE001
                article = None
                self._warn(f"MCP 读取异常，转直连（{url}）：{type(exc).__name__}: {exc}")
            if article and article.ok:
                return article
            reason = getattr(self.mcp, "last_error", "") or (article.error if article else "MCP 未返回结果")
            self._warn(f"MCP 读取失败，转直连（{url}）：{reason}")
        elif not self.mcp.configured:
            self._warn(f"未配置 MCP（{getattr(self.mcp, '_config_error', '')}），使用直连抓取：{url}")
        return fetch_http(url, timeout=self.timeout, is_wechat=(kind == "weixin"))
