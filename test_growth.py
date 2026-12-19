import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, call, patch

import requests

import growth
from tieba_client import TBS_URL, TiebaClient


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.session = self.enterContext(patch("tieba_client.requests.Session")).return_value
        self.client = TiebaClient("mock-cookie")
        self.login = Mock(status_code=200, text="fixture")
        self.login.json.return_value = {"is_login": 1, "tbs": "mock-token"}
        self.reply = Mock(status_code=200)
        self.reply.json.return_value = {"no": 0, "error": "success"}
        self.session.post.side_effect = lambda url, **kw: {TBS_URL: self.login, growth.GROWTH_URL: self.reply}[url]

    def test_sign_growth_only(self):
        self.assertIn("no=0", growth.sign_growth(self.client))
        self.session.get.assert_not_called()
        self.session.cookies.set.assert_called_once_with("BDUSS", "mock-cookie", domain="tieba.baidu.com", secure=True)
        self.assertEqual(self.session.post.call_args_list, [
            call(TBS_URL, data=None, timeout=10, allow_redirects=False),
            call(growth.GROWTH_URL, data={"tbs": "mock-token", "act_type": "page_sign", "cuid": "-"},
                 timeout=15, allow_redirects=False),
        ])

    def test_already_signed(self):
        self.reply.json.return_value = {"no": 1, "error": "今日已签到"}
        self.assertEqual(growth.sign_growth(self.client), "今日已签到")

    def test_only_explicit_growth_gain(self):
        for msg, expected in [("签到成功，成长值+5", True), ("明天签到成长值+5", False), ("敏感信息", False)]:
            self.reply.json.return_value = {"no": 0, "data": {"toast": msg, "score": 1500}}
            text = growth.sign_growth(self.client)
            self.assertEqual("+5" in text, expected)
            self.assertNotIn("1500", text)
            self.assertNotIn("敏感信息", text)

    @patch("tieba_client.logger")
    def test_no_action_without_login(self, _logger):
        for data in ({}, {"is_login": 1}, {"is_login": "0", "tbs": "invalid"}, {"tbs": "invalid"}):
            with self.subTest(data=data):
                self.session.post.reset_mock()
                self.login.json.return_value = data
                with self.assertRaises(growth.GrowthError):
                    growth.sign_growth(self.client)
                self.assertEqual([c.args[0] for c in self.session.post.call_args_list], [TBS_URL])

    def test_login_redirect_blocks_sign_in(self):
        self.login.status_code = 301
        with self.assertLogs("tieba_client") as logs, self.assertRaises(growth.GrowthError):
            growth.sign_growth(self.client)
        self.assertIn("301", str(logs.output))
        self.session.post.assert_called_once_with(TBS_URL, data=None, timeout=10, allow_redirects=False)

    def test_unconfirmed_response(self):
        for data in ([], {}, {"no": False}, {"no": "0", "error": "请登录"}, {"no": 1}, {"error_code": 0}):
            with self.subTest(data=data), self.assertRaises(growth.GrowthError):
                self.reply.json.return_value = data
                growth.sign_growth(self.client)

    def test_redirect_rejected(self):
        self.reply.status_code = 302
        with self.assertRaises(growth.GrowthError):
            growth.sign_growth(self.client)

    def test_no_secret_in_failure_logs(self):
        self.reply.json.return_value = {"no": 999, "error": "private-message"}
        with patch.dict(os.environ, {"BDUSS": "mock-cookie"}):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(growth.main(), 1)
                self.session.post.side_effect = [self.login, requests.Timeout("private-timeout")]
                self.assertEqual(growth.main(), 1)
            self.assertIn("999", out.getvalue())
            for secret in ("private-message", "private-timeout", "mock-token", "mock-cookie"):
                self.assertNotIn(secret, out.getvalue())

    def test_missing_cookie(self):
        with patch.dict(os.environ, {"BDUSS": ""}), patch("growth.requests.Session") as factory:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(growth.main(), 1)
            factory.assert_not_called()
