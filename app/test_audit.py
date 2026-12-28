"""AuditPulse's events, read from a stand-in for it:  python -B -m unittest app.test_audit"""
import base64
import http.server
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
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

    def test_the_page_may_only_ask_what_auditpulse_knows(self):
        self.events = [event(1, time.time()), event(2, time.time())]
        self.assertEqual([e["id"] for e in self.audit.look("events", {"before_id": "2", "hidden": "1", "q": "C:\\d ə&x=1", "user": "sistem"})], [1])
        self.assertEqual(self.audit.look("meta", {})["watched"][0]["key"], "w")
        for what, query in (("watches", {}), ("../x", {}), ("events", {"limit": "9999"}), ("events", {"from": "1"}), ("events", {"q": "a\nb"}), ("events", {"action": "a b"})):
            with self.assertRaises(Refused):
                self.audit.look(what, query)

    @unittest.skipUnless(os.name == "nt", "PowerShell")
    def test_clearing_leaves_no_empty_file_and_starts_auditpulse_again(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder, "AuditPulse")
            home.mkdir()
            for name in ("events.jsonl", "auditpulse.log", "config.json"):
                (home / name).write_text("x", encoding="utf-8")
            pretend = ("function Stop-ScheduledTask { }; function Get-ScheduledTask { @{State = 'Ready'} }; "
                       f"function Start-ScheduledTask {{ Set-Content -LiteralPath '{folder}\\started' -Value 1 }}\n")
            script = pretend + server.auditpulse.WIPE.replace("([Environment]::GetFolderPath('CommonApplicationData'))", f"'{folder}'")
            self.assertNotIn("CommonApplicationData", script)  # only the sample folder
            packed = base64.b64encode(script.encode("utf-16-le")).decode()
            code = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", packed], capture_output=True, timeout=60).returncode
            self.assertEqual((code, sorted(p.name for p in home.iterdir()), Path(folder, "started").exists()), (0, ["config.json"], True))

    def test_clearing_needs_windows_agreement_and_says_how_it_went(self):
        asked = []
        for code, expected in ((None, "declined"), (3, "failed")):
            self.audit.admin = lambda script: asked.append(script) or code
            with self.assertRaises(Refused) as caught:
                self.audit.wipe()
            self.assertEqual(caught.exception.code, expected)
        self.audit.admin, self.audit.ask = lambda script: 0, lambda path, **query: {"total": 4}
        self.assertEqual(self.audit.wipe(), {"left": 4})
        self.audit.wiping.acquire()
        with self.assertRaises(Refused) as caught:
            self.audit.wipe()
        self.assertEqual(caught.exception.code, "busy")
        # Only AuditPulse's own two files, and the program is always started again.
        self.assertIn("finally { Start-ScheduledTask -TaskName 'AuditPulse' }", asked[0])
        self.assertEqual(asked[0].count("Remove-Item"), 1)
        self.assertIn("foreach ($name in 'events.jsonl', 'auditpulse.log')", asked[0])
        self.assertNotIn("-Recurse", asked[0])


if __name__ == "__main__":
    unittest.main()
