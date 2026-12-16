"""离线回归测试，全部请求及通知都用模拟对象。"""
import logging
import os
import unittest
from datetime import datetime
from unittest.mock import Mock, call, patch

import run
import wechat_notify
from tieba_client import TiebaClient


def forum(n):
    return {"id": str(n), "name": f"example-{n}"}


def setUpModule():
    # 模拟失败和签到统计只供断言，避免混进真实签到日志。
    quiet = patch.object(logging.getLogger(), "handlers", [logging.NullHandler()])
    quiet.start()
    unittest.addModuleCleanup(quiet.stop)


class DailySignInTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}))
        self.enterContext(patch("run.parse_args", return_value="dummy"))
        self.sleep = self.enterContext(patch("time.sleep"))
        self.send = self.enterContext(patch("wechat_notify.send_markdown"))
        self.client = self.enterContext(patch("run.TiebaClient")).return_value
        self.client.get_tbs.return_value = "test"
        self.client.get_favorites.return_value = [forum(1)]

    def outcomes(self, *statuses):
        self.client.sign_forum.side_effect = [{"status": s} for s in statuses]

    def test_all_49_existing(self):
        self.client.get_favorites.return_value = [forum(i) for i in range(1, 50)]
        self.outcomes(*(["exist"] * 49))
        with self.assertLogs("run") as logs:
            self.assertEqual(run.main(), 0)
        self.assertEqual(self.client.sign_forum.call_count, 49)
        self.assertNotIn("example-", str(logs.output))
        self.assertIn("已经签到: 49", str(logs.output))
        self.send.assert_called_once()

    def test_retry_only_failed_and_do_not_double_count(self):
        self.client.get_favorites.return_value = [forum(1), forum(2), forum(3)]
        self.outcomes("success", "error", "exist", "error", "success")
        with self.assertLogs("run") as logs:
            self.assertEqual(run.main(), 0)
        self.assertEqual([c.args[0] for c in self.client.sign_forum.call_args_list],
                         ["1", "2", "3", "2", "2"])
        self.sleep.assert_has_calls([call(15), call(60)], any_order=True)
        for text in ("签到成功: 2", "已经签到: 1", "签到失败: 0"):
            self.assertIn(text, str(logs.output))

    def test_permanent_error_fails_job(self):
        self.outcomes("error", "error", "error")
        self.assertEqual(run.main(), 1)
        self.assertEqual(self.client.sign_forum.call_count, 3)
        self.send.assert_called_once()

    def test_shield_not_counted_as_complete(self):
        self.outcomes("shield")
        self.assertEqual(run.main(), 1)
        self.client.sign_forum.assert_called_once()

    def test_no_token(self):
        self.client.get_tbs.return_value = None
        self.assertEqual(run.main(), 1)
        self.client.get_favorites.assert_not_called()
        self.send.assert_called_once()

    def test_no_forums(self):
        self.client.get_favorites.return_value = []
        self.assertEqual(run.main(), 1)
        self.client.sign_forum.assert_not_called()
        self.send.assert_called_once()

    def test_private_error_content_not_logged(self):
        self.client.get_favorites.side_effect = RuntimeError("sensitive-request")
        with self.assertLogs("run") as logs:
            self.assertEqual(run.main(), 1)
        self.assertNotIn("sensitive-request", str(logs.output))
        self.assertNotIn("sensitive-request", str(self.send.call_args))

    def test_stale_login_on_retry(self):
        self.client.get_tbs.side_effect = ["test", None]
        self.outcomes("error")
        self.assertEqual(run.main(), 1)
        self.client.sign_forum.assert_called_once()

    def test_cross_midnight(self):
        self.outcomes("success")
        with patch("run.datetime", wraps=datetime) as clock:
            clock.now.side_effect = [datetime(2026, 5, 1, 23, 59), datetime(2026, 5, 2)]
            self.assertEqual(run.main(), 1)
            self.assertIn("零点", self.send.call_args.args[0])


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("time.sleep"))
        self.client = TiebaClient("dummy")
        self.client._request = Mock()

    def test_paging_and_deduplication(self):
        self.client._request.side_effect = [
            {"forum_list": {"non-gconforum": [forum(1)]}, "has_more": 1},
            {"forum_list": {"gconforum": forum(2), "non-gconforum": [forum(1)]},
             "has_more": "0"},
        ]
        self.assertEqual(self.client.get_favorites(), [forum(1), forum(2)])

    def test_incomplete_pages_rejected(self):
        first = {"forum_list": {"gconforum": [forum(1)]}, "has_more": "1"}
        for last in (None, {"error_code": "4"}, first, {"forum_list": {"gconforum": [{}]}}):
            with self.subTest(page=last):
                self.client._request.side_effect = [first, last]
                with self.assertRaises(RuntimeError):
                    self.client.get_favorites()

    def test_expired_login(self):
        self.client._request.return_value = {"is_login": 0, "tbs": "anonymous"}
        self.assertIsNone(self.client.get_tbs())

    def test_numeric_and_string_codes(self):
        for code, status in ((0, "success"), ("160002", "exist"), (340006, "shield"),
                             ("unknown", "error")):
            self.client._request.return_value = {"error_code": code}
            self.assertEqual(self.client.sign_forum("1", "example", "test")["status"], status)

    def test_webhook_exception_does_not_log_url(self):
        with patch("wechat_notify.requests.post", side_effect=OSError("sensitive-url")):
            with self.assertLogs("wechat_notify") as logs:
                self.assertFalse(wechat_notify.send_markdown("offline", "dummy"))
            self.assertNotIn("sensitive-url", str(logs.output))


if __name__ == "__main__":
    unittest.main()
