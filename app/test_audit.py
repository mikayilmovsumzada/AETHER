"""AuditPulse's events, read from a stand-in for it:  python -B -m unittest app.test_audit"""
import http.server
import json
import threading
import time
import unittest
from urllib.parse import parse_qs, urlsplit

from app import server

Audit, Refused = server.auditpulse.Audit, server.agentapi.Refused


def event(number, ts, action="modify", exe="C:\\x\\explorer.exe", success=1, path=None, **more):
    return {"id": number, "ts": ts, "action": action, "success": success, "exe": exe, "auser": "user", "watch": "w",
            "path": path or f"C:\\d\\{number}.txt", "path2": None, "ftype": "file", **more}


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.events, self.status = [], 200
        test = self

        class Pulse(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlsplit(self.path)
                q = {k: v[0] for k, v in parse_qs(url.query).items()}
                found = [e for e in sorted(test.events, key=lambda e: -e["id"])
                         if e["id"] < int(q.get("before_id", 1 << 60)) and e["ts"] >= float(q.get("from", 0))][:int(q.get("limit", 100))]
                body = json.dumps({"watched": [{"dir": "C:\\d", "key": "w"}]} if url.path == "/api/meta" else found).encode()
                self.send_response(test.status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        site = http.server.HTTPServer(("127.0.0.1", 0), Pulse)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        self.audit = Audit(site.server_port)

    def test_many_events_of_one_program_are_one_line(self):
        now = time.time()
        self.events = [event(n, now - 100 + n / 100, "chmod", "C:\\setup.exe") for n in range(1, 1201)]
        self.events += [event(2000, now, "delete", None), event(1, now - 9000, "chmod", "C:\\setup.exe", path="C:\\d\\old")]
        got = self.audit.past(0)
        self.assertEqual((got["count"], got["more"], got["watched"]), (1202, False, ["C:\\d"]))
        self.assertEqual([(g["what"], g["count"], g["program"]) for g in got["groups"]],
                         [("delete", 1, ""), ("chmod", 1200, "setup"), ("chmod", 1, "setup")])
        self.assertEqual(len(got["groups"][1]["files"]), 30)

    def test_periods_renames_and_refusals(self):
        now = time.time()
        self.events = [event(1, now - 40 * 86400), event(2, now, "rename", path2="C:\\d\\b.txt"), event(3, now, success=0)]
        self.assertEqual([g["what"] for g in self.audit.past(30)["groups"]], ["denied", "rename"])
        self.assertEqual(self.audit.past(30)["groups"][1]["files"], [{"path": "C:\\d\\2.txt", "to": "C:\\d\\b.txt", "dir": False}])
        self.assertEqual(self.audit.past(0)["count"], 3)

    def test_a_missing_locked_or_strange_auditpulse_is_said_not_raised(self):
        for status, code in ((401, "locked"), (500, "failed")):
            self.status = status
            with self.assertRaises(Refused) as caught:
                self.audit.past(1)
            self.assertEqual(caught.exception.code, code)
        self.status, self.events = 200, [{"id": 1, "ts": time.time()}]
        with self.assertRaises(Refused) as caught:
            self.audit.past(1)
        self.assertEqual(caught.exception.code, "failed")
        with self.assertRaises(Refused) as caught:
            Audit(1).past(1)
        self.assertEqual(caught.exception.code, "unavailable")


if __name__ == "__main__":
    unittest.main()
