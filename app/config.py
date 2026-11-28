"""从 .env / 环境变量读取配置，不强制依赖 python-dotenv。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional


def load_dotenv(path: Optional[str] = None) -> None:
    """轻量 .env 加载：只填未设置过的变量，不覆盖真实环境变量。"""
    env_path = Path(path or os.getenv("ENV_FILE", ".env"))
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class Settings:
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    strategy: str = "auto"          # auto | llm | rule
    output_format: str = "full"     # full（默认 5 行）| compact（3 行）
    api_token: str = ""             # 内网穿透时保护 POST /api/activities
    db_path: str = "data/activities.db"
    session_days: int = 7
    initial_admins: str = ""       # 逗号分隔用户名，注册时自动成为管理员
    mcp_config: str = "mcp_servers.json"
    timeout: int = 12
    batch_workers: int = 4
    max_article_chars: int = 12000

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            llm_api_key=os.getenv("LLM_API_KEY", ""),
            llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            strategy=os.getenv("AGENT_STRATEGY", "auto").lower(),
            output_format=os.getenv("OUTPUT_FORMAT", "full").lower(),
            api_token=os.getenv("API_TOKEN", ""),
            db_path=os.getenv("DB_PATH", "data/activities.db"),
            session_days=int(os.getenv("SESSION_DAYS", "7")),
            initial_admins=os.getenv("INITIAL_ADMINS", ""),
            mcp_config=os.getenv("MCP_CONFIG", "mcp_servers.json"),
            timeout=int(os.getenv("FETCH_TIMEOUT", "12")),
            batch_workers=max(1, min(8, int(os.getenv("BATCH_WORKERS", "4")))),
            max_article_chars=int(os.getenv("MAX_ARTICLE_CHARS", "12000")),
        )

    def as_safe_dict(self) -> Dict[str, str]:
        return {
            "LLM_BASE_URL": self.llm_base_url,
            "LLM_MODEL": self.llm_model,
            "AGENT_STRATEGY": self.strategy,
            "OUTPUT_FORMAT": self.output_format,
            "API_TOKEN": "已配置" if self.api_token else "未配置",
            "DB_PATH": self.db_path,
            "INITIAL_ADMINS": self.initial_admins or "未配置",
            "MCP_CONFIG": self.mcp_config,
            "LLM_API_KEY": "已配置" if self.llm_api_key else "未配置",
        }
