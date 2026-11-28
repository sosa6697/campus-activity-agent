"""离线单测：不联网、不需要 API Key。运行：python -m unittest discover -s tests"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import api as api_module  # noqa: E402

from app import auth, details, fetchers  # noqa: E402
from app.analyzer import LLMAnalyzer, RuleAnalyzer  # noqa: E402
from app.config import Settings  # noqa: E402
from app.models import ActivityMessage, Article  # noqa: E402
from app import profile as profile_service  # noqa: E402
from app import status as status_service  # noqa: E402
from app.parser import parse_message  # noqa: E402
from app.pipeline import ActivityWorkflow  # noqa: E402
from app.renderer import render  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.store import ActivityStore, display_time  # noqa: E402

DEMO = Path(__file__).resolve().parents[1].joinpath("sample_message.txt").read_text(encoding="utf-8")

MULTI_LINK_DEMO = """积分类型：文体积分✅ 数量：1
推荐等级：⭐️⭐️
活动人数：150
原文推文链接：👉https://mp.weixin.qq.com/s/abc https://mp.weixin.qq.com/s/ignored
原文报名问卷：https://jsj.top/f/a https://wj.qq.com/s2/b
https://jsj.top/f/c
开始时间：-
"""

ARTICLE_TEXT = """2026年11月27日下午13:00，“易”路同行新生班级风采大赛决赛将在松江校区图文信息大楼507举行。
本次大赛由校党委学工部主办，旨在丰富校园网络文化建设。
决赛设置知识竞答、班级风采视频展示、才艺展示三大环节。
招募对象：上海对外经贸大学全体学生。
活动奖励：校级品牌活动加分，文体活动1积分。
招募人数：150人。
有意向观赛的同学扫码报名，观众可参加。"""


class FakeReader:
    def __init__(self):
        self.warnings = []
        self.calls = []

    def read(self, url, kind, use_mcp=True):
        self.calls.append((url, kind, use_mcp))
        if kind == "weixin":
            return Article(url=url, title="新生班级风采大赛决赛预告", text=ARTICLE_TEXT,
                           source="fake", ok=True)
        return Article(url=url, title="观众招募", text="报名问卷：姓名、学号、学院", source="fake", ok=True)


class ParserTest(unittest.TestCase):
    def test_fields(self):
        msg = parse_message(DEMO)
        self.assertEqual(msg.points_type, "文体积分")
        self.assertEqual(msg.points_count, 1)
        self.assertEqual(msg.star_level, 2)
        self.assertEqual(msg.capacity, 150)
        self.assertEqual(msg.start_time_hint, None)
        self.assertIn("mp.weixin.qq.com", msg.article_url)
        self.assertIn("jsj.top", msg.form_url)

    def test_multiple_forms_and_single_article(self):
        msg = parse_message(MULTI_LINK_DEMO)
        self.assertEqual(msg.article_url, "https://mp.weixin.qq.com/s/abc")
        self.assertEqual(msg.form_urls, [
            "https://jsj.top/f/a",
            "https://wj.qq.com/s2/b",
            "https://jsj.top/f/c",
        ])
        self.assertNotIn("ignored", msg.form_url)
        self.assertEqual(msg.form_url, "\n".join(msg.form_urls))


class RuleAnalyzerTest(unittest.TestCase):
    def test_extraction(self):
        result = RuleAnalyzer().analyze(parse_message(DEMO), Article(url="x", text=ARTICLE_TEXT, ok=True))
        self.assertEqual(result.activity_time, "2026年11月27日13:00")
        self.assertEqual(result.category, "观众")
        self.assertEqual(result.registration_time, "无数据")
        self.assertIn("1", result.points)
        self.assertEqual(result.recommendation, 4)
        self.assertIn("观众文体活动1积分", result.points_rule)
        self.assertLessEqual(len(result.content), 200)
        for needed in ("扫码报名", "想参加的话", "观众可获得文体活动1积分"):
            self.assertIn(needed, result.content)
        for noise in ("旨在", "思政", "育人", "150人", "https://"):
            self.assertNotIn(noise, result.content)
        self.assertEqual(result.form_url, "https://jsj.top/f/zkMsFT")
        self.assertEqual(result.article_url, "https://mp.weixin.qq.com/s/GF1UI_0cxwwc2PP3TEzHJw")

    def test_role_points(self):
        text = "1月1日元旦晚会举行。上台表演参加的给2个积分，观众0.5个积分。"
        result = RuleAnalyzer().analyze(parse_message(DEMO), Article(url="x", text=text, ok=True))
        self.assertIn("上台表演给2积分", result.points_rule)
        self.assertIn("观众给0.5积分", result.points_rule)
        self.assertIn("上台表演可获得2积分", result.content)
        self.assertIn("观众可获得0.5积分", result.content)


class RenderTest(unittest.TestCase):
    def test_compact_and_full(self):
        result = RuleAnalyzer().analyze(parse_message(DEMO), Article(url="x", text=ARTICLE_TEXT, ok=True))
        full = render(result).splitlines()
        self.assertEqual(len(full), 7)
        self.assertTrue(full[0].startswith("活动时间："))
        self.assertTrue(full[2].startswith("积分类型及数量："))
        self.assertTrue(full[3].startswith("推荐程度 ") and full[3].endswith("/10"))
        self.assertTrue(full[4].startswith("活动内容："))
        self.assertEqual(full[5], "报名问卷：https://jsj.top/f/zkMsFT")
        self.assertEqual(full[6], "原文链接：https://mp.weixin.qq.com/s/GF1UI_0cxwwc2PP3TEzHJw")

        compact = render(result, "compact").splitlines()
        self.assertEqual(len(compact), 3)
        self.assertTrue(compact[0].startswith("时间："))
        self.assertTrue(compact[1].startswith("活动内容："))
        self.assertTrue(compact[2].startswith("获得积分要求："))


    def test_multiple_forms_are_each_on_own_line(self):
        result = RuleAnalyzer().analyze(
            parse_message(MULTI_LINK_DEMO), Article(url="x", text=ARTICLE_TEXT, ok=True)
        )
        lines = render(result).splitlines()
        self.assertEqual(
            [line for line in lines if line.startswith("报名问卷：")],
            [
                "报名问卷：https://jsj.top/f/a",
                "报名问卷：https://wj.qq.com/s2/b",
                "报名问卷：https://jsj.top/f/c",
            ],
        )
        self.assertEqual(
            [line for line in lines if line.startswith("原文链接：")],
            ["原文链接：https://mp.weixin.qq.com/s/abc"],
        )


class WorkflowTest(unittest.TestCase):
    def test_end_to_end_offline(self):
        settings = Settings(strategy="rule")
        reader = FakeReader()
        result = ActivityWorkflow(settings, reader=reader).run(DEMO)
        self.assertEqual(len(result.output.splitlines()), 7)
        self.assertTrue(result.article.ok)
        self.assertEqual(result.analysis.engine, "rule")
        self.assertTrue(any(call[1] == "web" and call[2] is False for call in reader.calls))


class StoreTest(unittest.TestCase):
    def test_display_time(self):
        self.assertEqual(display_time("2026年11月27日13:00"), "11月27日 13:00")
        self.assertEqual(display_time("1月1日"), "1月1日")

    def test_add_and_get(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = ActivityStore(str(Path(tmp) / "acts.json"))
            result = ActivityWorkflow(Settings(strategy="rule"), reader=FakeReader()).run(DEMO)
            item = store.add(result)
            self.assertEqual(item["category"], "观众")
            self.assertEqual(item["time"], "11月27日 13:00")
            self.assertEqual(store.get(item["id"])["id"], item["id"])
            parsed = parse_message(DEMO)
            self.assertEqual(
                store.find_duplicate(
                    article_url=parsed.article_url,
                    form_url=parsed.form_url,
                    title=item["title"],
                    activity_time=item["activity_time"],
                )["id"],
                item["id"],
            )
            self.assertIsNone(store.find_duplicate(article_url="https://example.com/new"))


    def test_duplicate_matches_any_form_url(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = ActivityStore(str(Path(tmp) / "forms.db"))
            result = ActivityWorkflow(Settings(strategy="rule"), reader=FakeReader()).run(MULTI_LINK_DEMO)
            item = store.add(result)
            self.assertEqual(item["links"]["报名问卷列表"], [
                "https://jsj.top/f/a",
                "https://wj.qq.com/s2/b",
                "https://jsj.top/f/c",
            ])
            self.assertEqual(
                store.find_duplicate(form_url="https://wj.qq.com/s2/b")["id"], item["id"]
            )
            self.assertIsNone(store.find_duplicate(form_url="https://jsj.top/f/new"))


class AuthTest(unittest.TestCase):
    def test_register_login_session(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "auth.db")
            init_db(db)
            user = auth.create_user(db, "alice", "secret123")
            self.assertEqual(user["username"], "alice")
            self.assertEqual(user["role"], "user")
            self.assertTrue(auth.set_role(db, "alice", "admin"))
            self.assertIsNone(auth.authenticate(db, "alice", "wrong"))
            token = auth.authenticate(db, "alice", "secret123")
            self.assertTrue(token)
            self.assertEqual(auth.user_by_token(db, token)["username"], "alice")
            self.assertEqual(auth.user_by_token(db, token)["role"], "admin")
            auth.logout(db, token)
            self.assertIsNone(auth.user_by_token(db, token))
            with self.assertRaises(ValueError):
                auth.create_user(db, "alice", "secret123")


class ProfileTest(unittest.TestCase):
    def test_profile_and_personalize(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "profile.db")
            init_db(db)
            user = auth.create_user(db, "bob", "secret123")
            saved = profile_service.save_profile(db, user["id"], {
                "sixiang": 0, "shehui": 0, "zhiyuan": 0,
                "chuangxin": 0, "laodong": 0, "wenti": 1.25,
            })
            self.assertEqual(saved["wenti"], 1.25)
            self.assertEqual(profile_service.get_profile(db, user["id"])["wenti"], 1.25)

            item = {"score": 4, "points": "文体积分 1", "category": "观众",
                    "title": "元旦晚会", "content": "观众扫码报名观赛"}
            result = profile_service.personalize(item, saved)
            self.assertEqual(result["module"], "wenti")
            self.assertEqual(result["base_score"], 4)
            self.assertGreater(result["personal_index"], 4)
            self.assertLessEqual(result["personal_index"], 10)
            self.assertIn("文体活动", result["reason"])
            info = profile_service.module_info(item)
            self.assertEqual(info["module_label"], "文体活动")
            self.assertEqual(info["activity_points"], 1)


class DetailTest(unittest.TestCase):
    def test_analyze_and_favorite(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "detail.db")
            init_db(db)
            user = auth.create_user(db, "carol", "secret123")
            conn = connect(db)
            conn.execute("INSERT INTO activities (id, created_at) VALUES (?,?)",
                         ("abc12345", "2026-11-28T18:00:00"))
            conn.commit()
            conn.close()
            item = {
                "id": "abc12345", "title": "元旦晚会", "score": 4,
                "activity_time": "1月1日 13:00", "points": "文体积分 1",
                "article_text": ("1月1日13:00在报告厅举行元旦晚会。"
                                 "观众扫码下方二维码报名，报名截止12月28日。"
                                 "上台表演需提交mp4格式视频，文件命名为姓名+班级，发送至邮箱abc@suibe.edu.cn。"
                                 "招募对象：全体学生，上限150人。"),
                "form_text": "", "links": {"报名问卷": "https://jsj.top/x"},
            }
            content = details.rule_analyze_activity(item)
            for token in ("要你做什么", "怎么报名", "要交什么", "mp4", "截止12月28日", "全体学生"):
                self.assertIn(token, content)
            self.assertNotIn("旨在", content)

            with patch.object(details.requests, "post") as mock_post:
                mock_post.return_value.json.return_value = {
                    "choices": [{"message": {"content": "【活动是什么 / 要做什么】\n- 观众报名观赛"}}]
                }
                mock_post.return_value.raise_for_status.return_value = None
                settings = Settings(llm_api_key="test-key", llm_base_url="http://llm.test", llm_model="m")
                ai_content = details.ai_analyze_activity(item, settings)
            self.assertIn("观众报名观赛", ai_content)
            self.assertNotIn("兜底", ai_content)

            class FakeStream:
                def raise_for_status(self):
                    pass

                def iter_lines(self, decode_unicode=False):
                    yield 'data: {"choices":[{"delta":{"content":"流式"}}]}'
                    yield 'data: {"choices":[{"delta":{"content":"输出"}}]}'
                    yield "data: [DONE]"

            with patch.object(details.requests, "post", return_value=FakeStream()):
                streamed = "".join(details.ai_analyze_activity_stream(item, settings))
            self.assertEqual(streamed, "流式输出")

            details.save_analysis(db, user["id"], "abc12345", content)
            self.assertEqual(details.get_analysis(db, user["id"], "abc12345"), content)
            details.add_favorite(db, user["id"], "abc12345")
            self.assertEqual(details.favorite_ids(db, user["id"]), ["abc12345"])
            details.remove_favorite(db, user["id"], "abc12345")
            self.assertEqual(details.favorite_ids(db, user["id"]), [])
            details.add_signup(db, user["id"], "abc12345")
            self.assertEqual(details.signup_ids(db, user["id"]), ["abc12345"])
            details.remove_signup(db, user["id"], "abc12345")
            self.assertEqual(details.signup_ids(db, user["id"]), [])


class StatusTest(unittest.TestCase):
    def test_classification(self):
        from datetime import datetime
        now = datetime(2026, 11, 28, 18, 10)

        def check(reg, activity, expected):
            item = {"registration_time": reg, "activity_time": activity}
            self.assertEqual(status_service.classify(item, now), expected)

        check("无数据", "2026年11月30日13:00", "no_registration")
        check("报名截止2026-11-28 18:20", "2026年11月30日13:00", "registering")
        check("报名截止2026-11-28 18:00", "2026年11月30日13:00", "registering")
        check("报名截止2026-11-28 17:30", "2026年11月30日13:00", "starting_soon")
        check("2026-11-29 09:00 开始报名", "2026年11月30日13:00", "not_started")
        check("2026-11-27 18:00", "2026年11月26日13:00", "past_activity")
        check("2026-11-27 18:00", "2026年11月20日13:00", "expired_old")

        options = status_service.options()
        self.assertEqual(len(options), 5)
        self.assertEqual(options[0]["label"], "未开始报名的活动")


class PermissionTest(unittest.TestCase):
    def test_normal_user_cannot_write_activities(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "auth.db")
            init_db(db)
            auth.create_user(db, "dave", "secret123", role="user")
            token = auth.authenticate(db, "dave", "secret123")
            header = "Bearer " + token
            with patch.object(api_module, "DB_PATH", db):
                with self.assertRaises(HTTPException) as ctx:
                    api_module.create_activity(
                        api_module.AnalyzeRequest(message="x"), authorization=header
                    )
                self.assertEqual(ctx.exception.status_code, 403)
                with self.assertRaises(HTTPException) as ctx2:
                    api_module.delete_activity("abc12345", authorization=header)
                self.assertEqual(ctx2.exception.status_code, 403)


class SignupProgressTest(unittest.TestCase):
    def test_profile_summarizes_signup_points(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "signup.db")
            init_db(db)
            user = auth.create_user(db, "erin", "secret123")
            conn = connect(db)
            conn.execute(
                """INSERT INTO activities (id, created_at, points, category, title)
                   VALUES (?,?,?,?,?)""",
                ("sign0001", "2026-11-28T18:00:00", "文体积分 0.5", "观众", "元旦晚会"),
            )
            conn.commit()
            conn.close()
            details.add_signup(db, user["id"], "sign0001")
            token = auth.authenticate(db, "erin", "secret123")
            with patch.object(api_module, "DB_PATH", db), \
                 patch.object(api_module, "store", ActivityStore(db)):
                data = api_module.get_profile("Bearer " + token)
            self.assertEqual(data["signup_points"]["wenti"], 0.5)
            self.assertEqual(data["signup_points"]["sixiang"], 0)


class StoreDeleteTest(unittest.TestCase):
    def test_delete_clears_child_rows(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "delete.db")
            init_db(db)
            user = auth.create_user(db, "frank", "secret123", role="admin")
            conn = connect(db)
            conn.execute("INSERT INTO activities (id, created_at) VALUES (?,?)",
                         ("del00001", "2026-11-28T19:00:00"))
            conn.commit()
            conn.close()
            details.save_analysis(db, user["id"], "del00001", "分析内容")
            details.add_favorite(db, user["id"], "del00001")
            details.add_signup(db, user["id"], "del00001")

            store = ActivityStore(db)
            self.assertTrue(store.delete("del00001"))
            self.assertIsNone(store.get("del00001"))
            self.assertEqual(details.favorite_ids(db, user["id"]), [])
            self.assertEqual(details.signup_ids(db, user["id"]), [])
            self.assertIsNone(details.get_analysis(db, user["id"], "del00001"))


class EntrySpeedTest(unittest.TestCase):
    def test_fast_defaults(self):
        settings = Settings()
        self.assertEqual(settings.timeout, 12)
        self.assertEqual(settings.batch_workers, 4)

    def test_http_cache_avoids_second_request(self):
        class FakeResp:
            text = "<html><title>缓存测试</title><body>活动正文内容</body></html>"
            apparent_encoding = "utf-8"
            encoding = "utf-8"

            def raise_for_status(self):
                pass

        class FakeSession:
            def __init__(self):
                self.calls = []

            def get(self, url, **kwargs):
                self.calls.append(url)
                return FakeResp()

        session = FakeSession()
        with patch.object(fetchers, "_session", return_value=session):
            first = fetchers.fetch_http("https://example.test/cache-entry")
            second = fetchers.fetch_http("https://example.test/cache-entry")
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(first.text, second.text)

    def test_llm_entry_request_is_fast(self):
        class FakeLLMResponse:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"choices": [{"message": {"content": json.dumps({
                    "activity_time": "1月1日13:00", "registration_time": "无数据",
                    "points": "文体积分 1", "points_rule": "观众报名",
                    "category": "观众", "recommendation": 4, "content": "观众报名观赛",
                }, ensure_ascii=False)}}]}

        settings = Settings(llm_api_key="k", llm_model="qwen3.7-plus",
                            llm_base_url="http://llm.test")
        msg = parse_message(DEMO)
        article = Article(url="x", title="t", text=ARTICLE_TEXT, ok=True)
        with patch("app.analyzer.requests.post", return_value=FakeLLMResponse()) as mock_post:
            LLMAnalyzer(settings).analyze(msg, article)
        body = mock_post.call_args.kwargs["json"]
        self.assertEqual(body["temperature"], 0)
        self.assertEqual(body["max_tokens"], 800)
        self.assertIs(body["enable_thinking"], False)
        self.assertNotIn("response_format", body)


class DetailPromptTest(unittest.TestCase):
    def test_speed_first_and_no_invented_content(self):
        self.assertIn("速度第一", details.DETAIL_SYSTEM_PROMPT)
        self.assertIn("绝对不写原文没有的信息", details.DETAIL_SYSTEM_PROMPT)
        self.assertIn("没有内容的节整节省略", details.DETAIL_SYSTEM_PROMPT)
        self.assertEqual(details.clean_detail_text(
            "```md\n- 报名\n- 原文未提及\n```"
        ), "- 报名")

    def test_qwen_request_is_optimized_for_speed(self):
        settings = Settings(llm_api_key="k", llm_model="qwen3.7-plus",
                            llm_base_url="http://llm.test")
        payload = details._detail_payload({"title": "活动", "article_text": "原文"}, settings)
        body = details._detail_body(settings, payload, stream=True)
        self.assertEqual(body["temperature"], 0)
        self.assertEqual(body["max_tokens"], details.DETAIL_MAX_TOKENS)
        self.assertIs(body["enable_thinking"], False)
        self.assertIs(body["stream"], True)

    def test_board_shows_analyzing_state(self):
        from pages import BOARD_PAGE

        self.assertIn("正在分析中…", BOARD_PAGE)
        self.assertIn("分析中…", BOARD_PAGE)
        self.assertNotIn("正在读取原文并分析…", BOARD_PAGE)


class ActivityAskTest(unittest.TestCase):
    def test_rule_answer_comes_from_article(self):
        item = {
            "article_text": "1月1日举行元旦晚会。上台表演需提交mp4格式视频，文件命名为姓名+班级。",
            "form_text": "", "activity_time": "1月1日", "registration_time": "", "points": "",
        }
        self.assertIn("mp4", details._rule_answer(item, "需要上传什么格式？"))
        self.assertEqual(details._rule_answer({}, "有住宿吗？"), "原文没写这个")

    def test_llm_ask_is_short_and_grounded(self):
        class FakeLLMResponse:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"choices": [{"message": {"content": "提交mp4视频，命名为姓名+班级。"}}]}

        settings = Settings(llm_api_key="k", llm_model="qwen3.7-plus",
                            llm_base_url="http://llm.test")
        item = {"title": "元旦晚会", "article_text": ARTICLE_TEXT, "form_text": ""}
        with patch("app.details.requests.post", return_value=FakeLLMResponse()) as mock_post:
            answer = details.ask_activity(
                item, "要交什么？", [{"q": "在哪？", "a": "报告厅"}], settings, "已有分析"
            )
        self.assertEqual(answer, "提交mp4视频，命名为姓名+班级。")
        body = mock_post.call_args.kwargs["json"]
        self.assertEqual(body["max_tokens"], 200)
        self.assertIs(body["enable_thinking"], False)
        self.assertIn("不超过 120 字", body["messages"][0]["content"])
        self.assertIn("近期问答", body["messages"][1]["content"])

    def test_board_has_ask_box(self):
        from pages import BOARD_PAGE

        for token in ("askBox", "askInput", "askSend", "askLog", "对这个活动有疑问"):
            self.assertIn(token, BOARD_PAGE)


class UploadPageTest(unittest.TestCase):
    def test_batch_uses_pending_list(self):
        from pages import UPLOAD_PAGE

        for token in ("batchSingle", "batchAdd", "pendingList", "batchClear",
                      "加入待录入列表", "录入全部待录入区", "/api/activities/batch"):
            self.assertIn(token, UPLOAD_PAGE)
        self.assertNotIn("batchMsg", UPLOAD_PAGE)


if __name__ == "__main__":
    unittest.main()
