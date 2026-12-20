import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from unittest.mock import Mock, patch

import gateway


class LabTests(unittest.TestCase):
    def setUp(self):
        # Redirect initialization before loading bank.py, leaving practice.db alone.
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        import runpy
        from types import SimpleNamespace
        with patch("sqlite3.connect", return_value=db):
            self.bank = SimpleNamespace(**runpy.run_path("bank.py"))
        self.db = db

    def balances(self):
        return self.db.execute("SELECT * FROM accounts ORDER BY id").fetchall()

    def test_transfer(self):
        self.bank.transfer(25)
        self.assertEqual(self.balances(), [(1, 975), (2, 525)])
        for n in (0, -1, 1001, 1000):
            with self.assertRaises(ValueError):
                self.bank.transfer(n)
        self.assertEqual(self.balances(), [(1, 975), (2, 525)])

    def test_rollback(self):
        with self.db:
            self.db.execute("DELETE FROM accounts WHERE id=2")
        with self.assertRaises(ValueError):
            self.bank.transfer(25)
        self.assertEqual(self.balances(), [(1, 1000)])

    def request(self, path="/", method="GET"):
        start = Mock()
        body = gateway.app({"PATH_INFO": path, "REQUEST_METHOD": method}, start)
        return start.call_args.args[0], b"".join(body)

    def test_routes(self):
        with patch("gateway.HTTPConnection") as connection:
            self.assertEqual(self.request("/health"), ("200 OK", b"Gateway ready"))
            self.assertEqual(self.request("/other")[0][:3], "404")
            self.assertEqual(self.request("/", "POST")[0][:3], "405")
            connection.assert_not_called()

    def test_gateway_errors(self):
        with patch("gateway.HTTPConnection") as connection:
            link = connection.return_value
            reply = link.getresponse.return_value
            reply.status = 200
            for body in (b"", b"<html>", b"12345678901"):
                reply.read.return_value = body
                self.assertEqual(self.request()[0][:3], "502")
            link.request.side_effect = TimeoutError()
            self.assertEqual(self.request()[0][:3], "503")

    def test_local_http(self):
        with self.bank.HTTPServer(("127.0.0.1", 0), self.bank.Bank) as server:
            server.timeout = 3
            with patch("gateway.HTTPConnection", return_value=HTTPConnection(
                    *server.server_address, timeout=3)):
                with ThreadPoolExecutor(1) as pool:
                    result = pool.submit(self.request)
                    server.handle_request()
                    self.assertEqual(result.result(), ("200 OK", b"Demo bank total: 1500"))
