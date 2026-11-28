"""一键生成演示数据。

运行：python seed.py
清空演示数据：python seed.py --reset-demo

只操作固定 ID（demo0001-demo0012）和固定演示账号（user_demo / admin_demo），
不会修改其它真实活动或用户。所有时间按运行时动态生成，状态始终正确。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

from app import auth
from app.db import connect, init_db
from app.store import display_time

DEMO_USERS = (
    ("user_demo", "Demo123456", "user"),
    ("admin_demo", "Admin123456", "admin"),
)
DEMO_IDS = tuple(f"demo{i:04d}" for i in range(1, 13))

PROFILE_VALUES = {
    "sixiang": 12.50,
    "shehui": 9.00,
    "zhiyuan": 2.50,
    "chuangxin": 5.00,
    "laodong": 8.00,
    "wenti": 1.00,
}

FAVORITE_IDS = ("demo0001", "demo0007", "demo0008")
SIGNUP_IDS = ("demo0001", "demo0002")
ANALYSIS_IDS = ("demo0001", "demo0007", "demo0008")

SPECS: List[Dict[str, Any]] = [
    {
        "id": "demo0001", "title": "新生班级风采大赛决赛", "category": "观众",
        "score": 4, "points": "文体活动 1", "points_rule": "观众扫码报名并到场观赛可获得文体活动1积分",
        "content": "新生班级风采大赛决赛：知识竞答、班级风采视频展示、才艺展示。想参加的话，观众扫码报名、到场观赛；观众可获得文体活动1积分。",
        "reg": "open", "activity_h": 48, "publish_days": 0,
        "place": "松江校区图文信息大楼507", "signup": "扫码下方二维码报名",
        "forms": 1, "extra": "观众名额150人，到场后按现场指引入座。",
    },
    {
        "id": "demo0002", "title": "图书馆整理志愿活动", "category": "志愿者",
        "score": 6, "points": "志愿服务 0.5", "points_rule": "志愿者完成签到并参与全程整理可获得志愿服务0.5积分",
        "content": "图书馆整理志愿活动：整理书架、协助归还图书。想参加的话，报名后按时到馆签到并参与全程；志愿者可获得志愿服务0.5积分。",
        "reg": "open", "activity_h": 72, "publish_days": 0,
        "place": "图书馆一楼大厅", "signup": "填写报名问卷",
        "forms": 1, "extra": "请提前10分钟到馆签到，活动结束统一登记时长。",
    },
    {
        "id": "demo0003", "title": "学术诚信主题讲座", "category": "讲座",
        "score": 8, "points": "思想成长 2", "points_rule": "到场参加讲座并完成签到可获得思想成长2积分",
        "content": "学术诚信主题讲座：讲解学术规范与论文写作要求。想参加的话，提前报名并到场签到；参加者可获得思想成长2积分。",
        "reg": "future", "activity_h": 120, "publish_days": 0,
        "place": "教学楼A301", "signup": "填写报名问卷",
        "forms": 1, "extra": "讲座结束后安排现场答疑。",
    },
    {
        "id": "demo0004", "title": "校园文创设计比赛", "category": "比赛",
        "score": 7, "points": "创新实践 1.5", "points_rule": "提交原创文创作品并通过初审可获得创新实践1.5积分",
        "content": "校园文创设计比赛：征集海报、插画、书签等原创设计。想参加的话，按要求提交作品；通过初审可获得创新实践1.5积分。",
        "reg": "none", "activity_h": 96, "publish_days": 2,
        "place": "线上提交", "signup": "查看原文了解提交方式",
        "forms": 2, "extra": "作品需为本人原创，禁止抄袭。",
    },
    {
        "id": "demo0005", "title": "校园清洁劳动实践", "category": "其他",
        "score": 5, "points": "劳动实践 1", "points_rule": "参与劳动实践并完成签到可获得劳动实践1积分",
        "content": "校园清洁劳动实践：清扫指定区域、分类处理垃圾。想参加的话，报名后到集合点签到并参与劳动；可获得劳动实践1积分。",
        "reg": "open", "activity_h": -24, "publish_days": 3,
        "place": "校园南区广场", "signup": "填写报名问卷",
        "forms": 1, "extra": "自带手套，工具由主办方提供。",
    },
    {
        "id": "demo0006", "title": "暑期社会实践分享会", "category": "沙龙",
        "score": 6, "points": "社会实践 2", "points_rule": "到场参与分享与交流可获得社会实践2积分",
        "content": "暑期社会实践分享会：团队经验分享与自由交流。想参加的话，报名并到场参与；可获得社会实践2积分。",
        "reg": "open", "activity_h": -120, "publish_days": 9,
        "place": "学生活动中心204", "signup": "填写报名问卷",
        "forms": 1, "extra": "现场设有提问环节。",
    },
    {
        "id": "demo0007", "title": "法治主题文创作品征集", "category": "观众",
        "score": 10, "points": "文体活动 2", "points_rule": "提交主题文创作品并通过评审可获得文体活动2积分",
        "content": "法治主题文创作品征集：面向全校学生征集海报、插画、微短片、书签和表情包。想参加的话，按要求提交原创作品；通过评审可获得文体活动2积分。",
        "reg": "open", "activity_h": 168, "publish_days": 0,
        "place": "线上提交", "signup": "填写报名问卷（多个入口任选其一）",
        "forms": 3,
        "extra": "作品需立足日常观察与真实体验，诠释法治内涵；同一作者可提交多件作品。",
    },
    {
        "id": "demo0008", "title": "志愿服务技能培训", "category": "志愿者",
        "score": 9, "points": "志愿服务 1", "points_rule": "完成培训并提交学习心得可获得志愿服务1积分",
        "content": "志愿服务技能培训：讲解服务规范与应急处理。想参加的话，报名后参加培训并提交学习心得；可获得志愿服务1积分。",
        "reg": "soon", "activity_h": 96, "publish_days": 4,
        "place": "松江校区报告厅", "signup": "填写报名问卷",
        "forms": 2,
        "extra": "需提交mp4格式视频，文件命名为姓名+班级，发送至邮箱 demo@example.com；报名截止前未完成视为放弃。",
    },
    {
        "id": "demo0009", "title": "创新创业项目路演", "category": "比赛",
        "score": 8, "points": "创新实践 3", "points_rule": "团队参加路演并完成答辩可获得创新实践3积分",
        "content": "创新创业项目路演：团队展示项目并现场答辩。想参加的话，组队报名并提交项目简介；参加路演可获得创新实践3积分。",
        "reg": "future", "activity_h": 240, "publish_days": 5,
        "place": "创业孵化基地路演厅", "signup": "填写报名问卷",
        "forms": 1, "extra": "每队不超过5人，路演时间8分钟。",
    },
    {
        "id": "demo0010", "title": "心理健康主题推送", "category": "讲座",
        "score": 2, "points": "思想成长 1", "points_rule": "阅读推送并完成线上签到可获得思想成长1积分",
        "content": "心理健康主题推送：介绍常见心理调适方法。想参加的话，阅读推送并完成线上签到；可获得思想成长1积分。",
        "reg": "none", "activity_h": 72, "publish_days": 12,
        "place": "线上", "signup": "查看原文",
        "forms": 1, "extra": "签到链接见原文末尾。",
    },
    {
        "id": "demo0011", "title": "宿舍安全劳动检查", "category": "其他",
        "score": 4, "points": "劳动实践 0.5", "points_rule": "参与宿舍安全检查并登记可获得劳动实践0.5积分",
        "content": "宿舍安全劳动检查：检查用电安全与公共区域卫生。想参加的话，报名后配合检查并完成登记；可获得劳动实践0.5积分。",
        "reg": "open", "activity_h": -48, "publish_days": 15,
        "place": "学生宿舍区", "signup": "填写报名问卷",
        "forms": 1, "extra": "检查时请宿舍成员在场。",
    },
    {
        "id": "demo0012", "title": "企业参访活动", "category": "观众",
        "score": 6, "points": "社会实践 1", "points_rule": "报名参访并全程参加可获得社会实践1积分",
        "content": "企业参访活动：参观企业展厅并参加交流座谈。想参加的话，报名后按通知时间集合；全程参加可获得社会实践1积分。",
        "reg": "open", "activity_h": 36, "publish_days": 0,
        "place": "校门口集合", "signup": "填写报名问卷",
        "forms": 1, "extra": "统一乘车往返，集合时间另行通知。",
    },
]


def fmt(dt: datetime) -> str:
    return dt.strftime("%Y年%m月%d日%H:%M")


def registration_text(spec: Dict[str, Any], now: datetime) -> str:
    mode = spec["reg"]
    if mode == "none":
        return "无数据"
    if mode == "open":
        start, end = now - timedelta(hours=24), now + timedelta(hours=24)
    elif mode == "soon":
        start, end = now - timedelta(hours=2), now - timedelta(minutes=30)
    elif mode == "future":
        start, end = now + timedelta(days=1), now + timedelta(days=3)
    else:
        start, end = now - timedelta(days=6), now - timedelta(days=5)
    return f"{fmt(start)} 起 至 {fmt(end)} 截止"


def build_activity(spec: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    item_id = spec["id"]
    activity_at = now + timedelta(hours=spec["activity_h"])
    registered = registration_text(spec, now)
    published_at = now - timedelta(days=spec["publish_days"], hours=2)
    created_at = now - timedelta(days=spec["publish_days"], hours=1)

    article_url = f"https://example.com/article/{item_id}"
    form_urls = [f"https://example.com/form/{item_id}-{i+1}" for i in range(spec["forms"])]
    links = {
        "报名问卷": "\n".join(form_urls),
        "报名问卷列表": form_urls,
        "原文链接": article_url,
    }

    article_lines = [
        f"{spec['title']}将于{fmt(activity_at)}在{spec['place']}举行。",
        f"报名方式：{spec['signup']}。",
    ]
    if registered != "无数据":
        article_lines.append(f"报名时间：{registered}。")
    article_lines.extend([
        f"活动奖励：{spec['points']}，{spec['points_rule']}。",
        spec["extra"],
    ])
    article_text = "\n".join(line for line in article_lines if line)
    form_text = (
        "报名问卷需填写：姓名、学号、学院、联系方式。\n"
        "请确认所填信息真实有效；提交后可在本平台标记已报名。"
    )

    output_lines = [
        f"活动时间：{fmt(activity_at)}",
        f"报名时间：{registered}",
        f"积分类型及数量：{spec['points']}",
        f"推荐程度 {spec['score']}/10",
        f"活动内容：{spec['content']}",
    ]
    output_lines.extend(f"报名问卷：{url}" for url in form_urls)
    output_lines.append(f"原文链接：{article_url}")

    return {
        "id": item_id,
        "created_at": created_at.isoformat(timespec="seconds"),
        "publish_time": published_at.strftime("%Y-%m-%d"),
        "title": spec["title"],
        "category": spec["category"],
        "score": spec["score"],
        "time": display_time(fmt(activity_at)),
        "activity_time": fmt(activity_at),
        "registration_time": registered,
        "points": spec["points"],
        "points_rule": spec["points_rule"],
        "content": spec["content"],
        "output": "\n".join(output_lines),
        "links_json": json.dumps(links, ensure_ascii=False),
        "engine": "demo",
        "source": "seed",
        "warnings_json": "[]",
        "article_text": article_text,
        "form_text": form_text,
    }


def build_analysis(item: Dict[str, Any], spec: Dict[str, Any]) -> str:
    links = json.loads(item["links_json"])
    blocks = [
        "【要做什么】\n- " + spec["content"],
        f"【时间和地点】\n- 活动时间：{item['activity_time']}\n- 地点：{spec['place']}",
    ]
    if item["registration_time"] != "无数据":
        blocks.append("【怎么报名 / 截止】\n- 报名时间：" + item["registration_time"])
    blocks.extend([
        "【怎么拿分】\n- " + spec["points_rule"],
        "【其它注意事项】\n- " + spec["extra"],
    ])
    if len(links.get("报名问卷列表") or []) > 1:
        blocks.append("【报名入口】\n- 共有 " + str(len(links["报名问卷列表"])) + " 个报名问卷，任选其一。")
    return "\n\n".join(blocks)


def reset_demo(db_path: str) -> None:
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT id FROM users WHERE username IN (?,?)",
            ("user_demo", "admin_demo"),
        ).fetchall()
        user_ids = [row["id"] for row in rows]
        for user_id in user_ids:
            for table in ("sessions", "analyses", "favorites", "signups", "profiles"):
                conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        placeholders = ",".join("?" for _ in DEMO_IDS)
        for table in ("analyses", "favorites", "signups"):
            conn.execute(f"DELETE FROM {table} WHERE activity_id IN ({placeholders})", DEMO_IDS)
        conn.execute(f"DELETE FROM activities WHERE id IN ({placeholders})", DEMO_IDS)
        conn.execute("DELETE FROM users WHERE username IN (?,?)", ("user_demo", "admin_demo"))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_user(db_path: str, username: str, password: str, role: str) -> str:
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if row:
            user_id = row["id"]
            conn.execute(
                "UPDATE users SET password_hash=?, role=? WHERE id=?",
                (auth.hash_password(password), role, user_id),
            )
        else:
            user_id = uuid.uuid4().hex[:12]
            conn.execute(
                "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?,?,?,?,?)",
                (user_id, username, auth.hash_password(password), role,
                 datetime.now().isoformat(timespec="seconds")),
            )
        conn.commit()
        return user_id
    finally:
        conn.close()


def seed(db_path: str) -> None:
    init_db(db_path)
    reset_demo(db_path)
    now = datetime.now()

    user_id = ensure_user(db_path, "user_demo", "Demo123456", "user")
    admin_id = ensure_user(db_path, "admin_demo", "Admin123456", "admin")

    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """INSERT OR REPLACE INTO profiles
               (user_id, sixiang, shehui, zhiyuan, chuangxin, laodong, wenti, updated_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (user_id, PROFILE_VALUES["sixiang"], PROFILE_VALUES["shehui"],
             PROFILE_VALUES["zhiyuan"], PROFILE_VALUES["chuangxin"],
             PROFILE_VALUES["laodong"], PROFILE_VALUES["wenti"],
             now.isoformat(timespec="seconds")),
        )
        conn.execute(
            """INSERT OR REPLACE INTO profiles
               (user_id, sixiang, shehui, zhiyuan, chuangxin, laodong, wenti, updated_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (admin_id, 0, 0, 0, 0, 0, 0, now.isoformat(timespec="seconds")),
        )

        items: Dict[str, Dict[str, Any]] = {}
        for spec in SPECS:
            item = build_activity(spec, now)
            items[item["id"]] = item
            conn.execute(
                """INSERT OR REPLACE INTO activities
                   (id, created_at, publish_time, title, category, score, time,
                    activity_time, registration_time, points, points_rule, content,
                    output, links_json, engine, source, warnings_json, article_text, form_text)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    item["id"], item["created_at"], item["publish_time"], item["title"],
                    item["category"], item["score"], item["time"], item["activity_time"],
                    item["registration_time"], item["points"], item["points_rule"],
                    item["content"], item["output"], item["links_json"], item["engine"],
                    item["source"], item["warnings_json"], item["article_text"],
                    item["form_text"],
                ),
            )

        for activity_id in ANALYSIS_IDS:
            spec = next(s for s in SPECS if s["id"] == activity_id)
            conn.execute(
                "INSERT OR REPLACE INTO analyses (user_id, activity_id, content, created_at) VALUES (?,?,?,?)",
                (user_id, activity_id, build_analysis(items[activity_id], spec),
                 now.isoformat(timespec="seconds")),
            )
        for activity_id in FAVORITE_IDS:
            conn.execute(
                "INSERT OR REPLACE INTO favorites (user_id, activity_id, created_at) VALUES (?,?,?)",
                (user_id, activity_id, now.isoformat(timespec="seconds")),
            )
        for activity_id in SIGNUP_IDS:
            conn.execute(
                "INSERT OR REPLACE INTO signups (user_id, activity_id, created_at) VALUES (?,?,?)",
                (user_id, activity_id, now.isoformat(timespec="seconds")),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print("演示数据已生成：")
    print("- 普通用户 user_demo / Demo123456")
    print("- 管理员   admin_demo / Admin123456")
    print(f"- {len(SPECS)} 条活动、{len(ANALYSIS_IDS)} 条缓存分析、{len(FAVORITE_IDS)} 条收藏、{len(SIGNUP_IDS)} 条报名")
    print(f"- 数据库：{db_path}")
    print("- 示例录入消息：demo_messages.json")


def main() -> None:
    parser = argparse.ArgumentParser(description="生成校园活动推荐 Agent 的演示数据")
    parser.add_argument("--db", default=os.getenv("DB_PATH", "data/activities.db"),
                        help="SQLite 数据库路径")
    parser.add_argument("--reset-demo", action="store_true", help="只清空演示数据，不重新生成")
    args = parser.parse_args()

    init_db(args.db)
    if args.reset_demo:
        reset_demo(args.db)
        print("演示数据已清空（仅删除 demo 活动与演示账号）")
        return
    seed(args.db)


if __name__ == "__main__":
    sys.exit(main())
