"""QORVEX completion programme: local engine HTTP endpoint hardening (synthetic stub app, loopback only)."""

from __future__ import annotations

import http.client
import json
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.desk_ops.live_paper_app_server import LivePaperAppServer  # noqa: E402


class StubApp:
    paths = None

    def __init__(self) -> None:
        self.calls: list[str] = []

    def start(self):
        self.calls.append("start")
        return {"status": "STARTED"}

    def stop(self):
        self.calls.append("stop")
        return {"status": "STOPPED"}

    def snapshot(self):
        return {}


class EngineEndpointHardening(unittest.TestCase):
    def setUp(self) -> None:
        self.app = StubApp()
        self.server = LivePaperAppServer(self.app, host="127.0.0.1", port=0)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.port = self.server.bound_port

    def request(self, method: str, path: str, headers: dict[str, str] | None = None, body: bytes | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.putrequest(method, path, skip_host=True)
            for k, v in (headers if headers is not None else {"Host": f"127.0.0.1:{self.port}"}).items():
                conn.putheader(k, v)
            if body is not None:
                conn.putheader("Content-Length", str(len(body)))
            conn.endheaders(body)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def test_non_loopback_bind_is_refused(self):
        for host in ("0.0.0.0", "192.168.1.10", ""):
            with self.assertRaises(ValueError):
                LivePaperAppServer(self.app, host=host, port=0)

    def test_same_origin_and_plain_local_clients_are_allowed(self):
        self.assertEqual(self.request("POST", "/api/control/start")[0], 200)
        local = {"Host": f"localhost:{self.port}", "Origin": f"http://localhost:{self.port}",
                 "Sec-Fetch-Site": "same-origin"}
        self.assertEqual(self.request("POST", "/api/control/stop", local)[0], 200)
        self.assertEqual(self.request("GET", "/")[0], 200)
        self.assertEqual(self.app.calls, ["start", "stop"])

    def test_dns_rebinding_host_is_refused(self):
        status, body = self.request("GET", "/", {"Host": f"attacker.example:{self.port}"})
        self.assertEqual((status, json.loads(body)["reason"]), (403, "host_not_loopback"))
        status, _ = self.request("POST", "/api/control/start", {"Host": f"attacker.example:{self.port}"})
        self.assertEqual(status, 403)
        self.assertEqual(self.app.calls, [])

    def test_cross_site_browser_posts_are_refused(self):
        host = f"127.0.0.1:{self.port}"
        for headers, reason in (
            ({"Host": host, "Origin": "https://evil.example"}, "cross_origin_request"),
            ({"Host": host, "Origin": "null"}, "cross_origin_request"),
            ({"Host": host, "Origin": "http://127.0.0.1:1"}, "cross_origin_request"),
            ({"Host": host, "Sec-Fetch-Site": "cross-site"}, "cross_site_request"),
        ):
            for path in ("/api/control/start", "/api/risk/confirm", "/api/shutdown", "/api/command"):
                status, body = self.request("POST", path, {**headers, "Content-Type": "text/plain"}, b"{}")
                self.assertEqual((status, json.loads(body)["reason"]), (403, reason), (path, headers))
        self.assertEqual(self.app.calls, [])


if __name__ == "__main__":
    unittest.main()
