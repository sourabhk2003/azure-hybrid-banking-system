"""Use temporary fictional data and two loopback HTTP servers."""
import gc
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode
from wsgiref.simple_server import make_server

import bank_app_v3 as bank
import v3_gateway as gateway


class V3Test(unittest.TestCase):
    def serve(self, server):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server.server_port

    def test_browser_flow(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.addCleanup(gc.collect)
        with self.subTest(flow='V3'):
            root = Path(folder)
            with patch.multiple(bank, BASE=root, DB=root / "bank.db", SESSIONS={}):
                bank.init()
                backend = self.serve(bank.ThreadingHTTPServer(("127.0.0.1", 0), bank.Handler))
                with patch.multiple(gateway, HOST="127.0.0.1", PORT=backend):
                    port = self.serve(make_server("127.0.0.1", 0, gateway.app))
                    headers = {"X-Bank-Client": "3", "Content-Type": "application/x-www-form-urlencoded"}

                    def request(path, data=None, expected=200):
                        conn = HTTPConnection("127.0.0.1", port, timeout=5)
                        try:
                            conn.request("GET" if data is None else "POST", path, data, headers)
                            response = conn.getresponse()
                            self.assertEqual(response.status, expected)
                            return response.read()
                        finally:
                            conn.close()

                    self.assertIn(b"Sign in", request("/"))
                    self.assertIn(b"use strict", request("/bank-client.js"))
                    self.assertEqual(request("/gateway-health"), b"Gateway ready")
                    self.assertEqual(json.loads(request("/health"))["database"], "available")
                    request("/api/session-status", expected=401)
                    request("/bank.db", expected=404)
                    users = dict(line.split(": ", 1) for line in
                                 (root / "demo_credentials.txt").read_text().splitlines())
                    form = urlencode(dict(username="customer", password=users["customer"]))
                    token = json.loads(request("/api/login", form))["token"]
                    headers["Authorization"] = "Bearer " + token
                    self.assertEqual(json.loads(request("/api/session-status"))["status"], "active")
                    request("/api/payments")
                    request("/api/statement.csv")
                    request("/api/transfer", "amount=1", expected=403)
                    with patch.object(gateway, "HTTPConnection", side_effect=None) as mock:
                        mock.return_value.request.side_effect = TimeoutError()
                        request("/", expected=503)

