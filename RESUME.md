# 校园活动推荐 Agent

仓库：https://github.com/sosa6697/campus-activity-agent

- 按触发时机把 Agent 分为三层：**入库一次**（解析群消息 → 并行抓取推文/问卷 → LLM 抽取、规则兜底 → 查重后写入 SQLite）；**点击活动一次**（按用户流式生成 AI 详解并缓存，只输出原文明确写到的内容）；**问答一次**（基于推文/问卷原文与缓存分析短答，携带 5 轮上下文）。
- 前后端分层：展示层为录入页/看板/个人中心/登录四个页面（看板只读）；接口层用 FastAPI，Bearer Token 鉴权 + 管理员/普通用户权限分离；业务层承载解析、推荐打分、状态计算与问答；数据层用 SQLite（WAL、多进程安全），密码 PBKDF2 加盐、用户数据按 user_id 隔离。
- 技术栈：Python / FastAPI / SQLite / 原生 HTML+JS / MCP / LLM 流式输出；MCP 失败熔断，无 Key 自动降级。
- 快速验证：`py seed.py` 一键生成 12 条演示数据，账号 `user_demo / Demo123456`。
