"""主工作流：解析消息 → 读取推文/报名页 → 分析 → 渲染固定模板。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import List, Optional

from .analyzer import LLMAnalyzer, RuleAnalyzer
from .config import Settings
from .fetchers import ContentReader, MCPClient
from .models import ActivityMessage, AnalysisResult, Article
from .parser import parse_message
from .renderer import render


@dataclass
class WorkflowResult:
    message: ActivityMessage
    article: Article
    form_article: Optional[Article]
    analysis: AnalysisResult
    output: str

    @property
    def warnings(self):
        warnings = list(self.analysis.warnings)
        return warnings


class ActivityWorkflow:
    def __init__(self, settings: Optional[Settings] = None, reader: Optional[ContentReader] = None):
        self.settings = settings or Settings.from_env()
        self.reader = reader or ContentReader(
            mcp=MCPClient(self.settings.mcp_config),
            timeout=self.settings.timeout,
        )

    @staticmethod
    def _merge_form_articles(urls: List[str], articles: List[Article]) -> Optional[Article]:
        """把多条问卷正文合并成一份，供时间抽取和留档使用。"""
        if not urls:
            return None
        parts: List[str] = []
        sources: List[str] = []
        ok = False
        for url, article in zip(urls, articles):
            if article is None:
                continue
            if article.source:
                sources.append(article.source)
            if article.ok and article.text:
                parts.append(f"报名问卷：{url}\n{article.text}")
                ok = True
        return Article(
            url=urls[0],
            title="报名问卷",
            text="\n\n".join(parts),
            source=",".join(dict.fromkeys(sources)),
            ok=ok,
        )

    def run(self, raw_message: str, output_format: Optional[str] = None) -> WorkflowResult:
        self.reader.warnings = []  # 同一实例被复用时不串台
        message = parse_message(raw_message)
        form_urls = list(message.form_urls) or ([message.form_url] if message.form_url else [])
        # 推文和各问卷互不依赖，并行读取；问卷仍然只走直连，不走 MCP
        with ThreadPoolExecutor(max_workers=min(4, 1 + len(form_urls))) as pool:
            article_future = pool.submit(self.reader.read, message.article_url or "", "weixin")
            form_futures = [pool.submit(self.reader.read, url, "web", False) for url in form_urls]
            article = article_future.result()
            form_articles = [future.result() for future in form_futures]
        form_article = self._merge_form_articles(form_urls, form_articles)

        analysis = self._analyze(message, article, form_article)
        analysis.warnings = self.reader.warnings + analysis.warnings
        return WorkflowResult(
            message=message,
            article=article,
            form_article=form_article,
            analysis=analysis,
            output=render(analysis, output_format or self.settings.output_format),
        )

    def _analyze(self, message: ActivityMessage, article: Article,
                 form_article: Optional[Article]) -> AnalysisResult:
        use_llm = self.settings.strategy == "llm" or (
            self.settings.strategy == "auto" and bool(self.settings.llm_api_key)
        )
        if use_llm:
            try:
                return LLMAnalyzer(self.settings).analyze(message, article, form_article)
            except Exception as exc:  # noqa: BLE001
                fallback = RuleAnalyzer().analyze(message, article, form_article)
                fallback.warnings.append(f"LLM 分析失败已降级为规则抽取：{exc}")
                return fallback
        return RuleAnalyzer().analyze(message, article, form_article)
