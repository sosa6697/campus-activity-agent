"""命令行入口。

    python run.py --demo                       # 用内置示例消息跑通
    python run.py -f message.txt               # 从文件读消息
    python run.py -m "积分类型：..."             # 直接传消息
    python run.py --demo --json                # 同时输出结构化中间结果
    python run.py --demo --strategy rule       # 强制规则抽取（不需要 API Key）
    python run.py --demo --format compact      # 切换为 3 行极简格式
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.config import Settings
from app.pipeline import ActivityWorkflow

DEMO_MESSAGE = """积分类型： 文体积分✅ 数量： 1
推荐等级： ⭐️⭐️
活动人数： 150
推文链接：👉https://mp.weixin.qq.com/s/GF1UI_0cxwwc2PP3TEzHJw
点击推文下方“写留言”可快速跳转至微信
报名问卷： https://jsj.top/f/zkMsFT
开始时间： -
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="校园活动消息 → 公众号推文 → 固定格式推荐卡片")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("-f", "--message-file", help="包含转发消息的 txt 文件")
    source.add_argument("-m", "--message", help="直接传入转发消息")
    source.add_argument("--demo", action="store_true", help="使用内置示例消息")
    parser.add_argument("--strategy", choices=["auto", "llm", "rule"], help="覆盖 .env 中的 AGENT_STRATEGY")
    parser.add_argument("--format", choices=["full", "compact"], help="full（默认 5 行）/ compact（3 行）")
    parser.add_argument("--json", action="store_true", help="附加输出结构化中间结果")
    parser.add_argument("--env", help="指定 .env 文件路径")
    args = parser.parse_args()

    if args.env:
        import os
        os.environ["ENV_FILE"] = args.env

    settings = Settings.from_env()
    if args.strategy:
        settings.strategy = args.strategy

    if args.message_file:
        raw = Path(args.message_file).read_text(encoding="utf-8")
    elif args.message:
        raw = args.message.replace("\\n", "\n")
    elif args.demo:
        raw = DEMO_MESSAGE
    else:
        raw = sys.stdin.read()

    if not raw.strip():
        print("错误：没有收到消息内容", file=sys.stderr)
        return 2

    result = ActivityWorkflow(settings).run(raw, output_format=args.format)
    print(result.output)
    for warning in result.warnings:
        print(f"[提示] {warning}", file=sys.stderr)

    if args.json:
        print("\n--- 结构化结果 ---")
        print(json.dumps({
            "解析字段": result.message.as_dict(),
            "推文": {"标题": result.article.title, "来源": result.article.source,
                     "正文长度": len(result.article.text), "成功": result.article.ok},
            "分析": result.analysis.as_dict(),
        }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
