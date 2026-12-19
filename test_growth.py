import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import requests

import growth


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.session.get.return_value.status_code = 200
        self.session.get.return_value.json.return_value = {"is_login": 1, "tbs": "mock-token"}
        self.reply = self.session.post.return_value
        self.reply.status_code = 200
        self.reply.json.return_value = {"no": 0, "error": "success"}

    def test_sign_growth_only(self):
        self.assertIn("no=0", growth.sign_growth(self.session))
        self.session.get.assert_called_once_with(growth.TBS_URL, timeout=12, allow_redirects=False)
        self.session.post.assert_called_once_with(
            growth.GROWTH_URL, data={"tbs": "mock-token", "act_type": "page_sign", "cuid": "-"},
            timeout=15, allow_redirects=False,
        )

    def test_already_signed(self):
        self.reply.json.return_value = {"no": 1, "error": "今日已签到"}
        self.assertEqual(growth.sign_growth(self.session), "今日已签到")

    def test_no_action_without_login(self):
        for data in ({}, {"is_login": 1}, {"is_login": "0", "tbs": "invalid"}, {"tbs": "invalid"}):
            with self.subTest(data=data), self.assertRaises(growth.GrowthError):
                self.session.get.return_value.json.return_value = data
                growth.sign_growth(self.session)
        self.session.post.assert_not_called()

    def test_unconfirmed_response(self):
        for data in ([], {}, {"no": False}, {"no": "0", "error": "请登录"}, {"no": 1}, {"error_code": 0}):
            with self.subTest(data=data), self.assertRaises(growth.GrowthError):
                self.reply.json.return_value = data
                growth.sign_growth(self.session)

    def test_redirect_rejected(self):
        self.reply.status_code = 302
        with self.assertRaises(growth.GrowthError):
            growth.sign_growth(self.session)

    def test_no_secret_in_failure_logs(self):
        self.reply.json.return_value = {"no": 999, "error": "private-message"}
        with patch.dict(os.environ, {"BDUSS": "mock-cookie"}), patch("growth.requests.Session") as factory:
            factory.return_value.__enter__.return_value = self.session
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(growth.main(), 1)
                self.session.post.side_effect = requests.Timeout("private-timeout")
                self.assertEqual(growth.main(), 1)
            self.assertIn("999", out.getvalue())
            for secret in ("private-message", "private-timeout", "mock-token", "mock-cookie"):
                self.assertNotIn(secret, out.getvalue())

    def test_missing_cookie(self):
        with patch.dict(os.environ, {"BDUSS": ""}), patch("growth.requests.Session") as factory:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(growth.main(), 1)
            factory.assert_not_called()
