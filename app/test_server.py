"""Who gets an answer from the AETHER server:  python -B -m unittest app.test_server"""
import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from app import server


class FakeAgents:
    """Stands in for agents/: the same calls, nothing is started."""

    def __init__(self):
        self.started, self.stopped, self.log = [], [], []

    def providers(self):
        return [{"id": "claude", "name": "Claude", "available": True, "reason": "", "models": []}]

    def start(self, provider, model, effort, prompt, cwd, mode="read"):
        self.started.append({"provider": provider, "prompt": prompt, "cwd": cwd, "mode": mode})
        self.log = [{"seq": 1, "type": "text", "text": "cavab"}, {"seq": 2, "type": "finished", "status": "ok", "usage": {}}]
        return "run-1"

    def events(self, run_id, after=0):
        return [e for e in self.log if e["seq"] > after]

    def runs(self):
        return []

    def stop(self, run_id):
        self.stopped.append(run_id)


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        root = Path(cls.folder.name, "root")
        (root / "docs").mkdir(parents=True)
        (root / "docs" / "note.md").write_text("salam", encoding="utf-8")
        (root / "docs" / "page.html").write_text("<script>1</script>", encoding="utf-8")
        (root / ".env").write_text("X=1", encoding="utf-8")
        Path(cls.folder.name, "outside.txt").write_text("kənar", encoding="utf-8")
        cls.old_root, server.build.ROOT = server.build.ROOT, root.resolve()
        cls.fake, cls.journal = FakeAgents(), Path(cls.folder.name, "data", "journal.jsonl")
        cls.server = server.make(0, journal=cls.journal, agents=cls.fake)
        cls.server.RequestHandlerClass.log_message = lambda *a: None
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_port
        cls.cookie = f"aether{cls.port}={cls.server.token}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        server.build.ROOT = cls.old_root
        cls.folder.cleanup()

    def get(self, path, cookie=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        if cookie:
            headers["Cookie"] = cookie
        c.request("GET", path, headers=headers)
        r = c.getresponse()
        out = r.status, dict(r.getheaders()), r.read()
        c.close()
        return out

    def test_key_becomes_a_cookie(self):
        status, headers, _ = self.get(f"/?t={self.server.token}")
        self.assertEqual(status, 303)
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])

    def test_nothing_without_the_key(self):
        for path in ("/", "/versiya.js", "/o/docs/note.md", "/z/docs", "/?t=wrong"):
            self.assertEqual(self.get(path)[0], 403, path)
        self.assertEqual(self.get("/", cookie=f"aether{self.port}=wrong")[0], 403)

    def test_another_host_name_is_refused(self):
        for host in ("evil.example", f"localhost:{self.port}"):
            self.assertEqual(self.get("/", self.cookie, host)[0], 403, host)

    def test_page_and_listed_file(self):
        status, headers, body = self.get("/", self.cookie)
        self.assertEqual(status, 200)
        self.assertIn(b"<title>AETHER</title>", body)
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(self.get("/o/docs/note.md", self.cookie)[2], b"salam")

    def test_a_file_never_runs_as_a_page(self):
        headers = self.get("/o/docs/page.html", self.cookie)[1]
        self.assertTrue(headers["Content-Type"].startswith("text/plain"))
        self.assertIn("sandbox", headers["Content-Security-Policy"])

    def test_closed_and_outside_files(self):
        for path in ("/o/.env", "/f/.env", "/o/../outside.txt", "/o/..%2foutside.txt", "/o/docs/..%2f..%2foutside.txt"):
            self.assertEqual(self.get(path, self.cookie)[0], 404, path)


    def post(self, path, body, cookie=None, origin=None, kind="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Content-Type": kind, "Origin": origin or f"http://127.0.0.1:{self.port}"}
        if cookie:
            headers["Cookie"] = cookie
        c.request("POST", path, body=json.dumps(body).encode(), headers=headers)
        r = c.getresponse()
        out = r.status, r.read()
        c.close()
        return out

    def task(self, **change):
        return {"provider": "claude", "model": "m", "effort": "low", "prompt": "bax\ntoken = abc123456789", "folder": "docs", **change}

    def test_only_the_apps_own_page_can_start_an_agent(self):
        before = len(self.fake.started)
        self.assertEqual(self.post("/api/start", self.task())[0], 403)
        self.assertEqual(self.post("/api/start", self.task(), self.cookie, origin="http://127.0.0.1:1")[0], 403)
        self.assertEqual(self.post("/api/start", self.task(), self.cookie, kind="text/plain")[0], 403)
        self.assertEqual(self.get("/api/runs")[0], 403)
        self.assertEqual(len(self.fake.started), before)

    def test_only_the_mapped_folders(self):
        before = len(self.fake.started)
        for folder in ("..", "../", "docs/..", str(Path(self.folder.name)), "missing"):
            status, body = self.post("/api/start", self.task(folder=folder), self.cookie)
            self.assertEqual((status, json.loads(body)["code"]), (400, "invalid_cwd"), folder)
        self.assertEqual(len(self.fake.started), before)

    def test_a_run_is_read_only_and_journalled_without_secrets_or_answers(self):
        status, body = self.post("/api/start", self.task(prompt="token = abc123456789 ilə bax\nikinci sətir", mode="write"), self.cookie)
        self.assertEqual((status, json.loads(body)), (200, {"run_id": "run-1"}))
        self.assertEqual(self.fake.started[-1]["mode"], "read")
        self.assertEqual(Path(self.fake.started[-1]["cwd"]), server.build.ROOT / "docs")
        for _ in range(100):
            if self.journal.is_file() and "finish" in self.journal.read_text(encoding="utf-8"):
                break
            time.sleep(0.05)
        written = self.journal.read_text(encoding="utf-8")
        self.assertIn('"status": "ok"', written)
        for private in ("abc123456789", "ikinci", "cavab"):
            self.assertNotIn(private, written)
        events = json.loads(self.get("/api/events?run=run-1&after=1", self.cookie)[2])["events"]
        self.assertEqual([e["type"] for e in events], ["finished"])


if __name__ == "__main__":
    unittest.main()
