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
        self.started, self.stopped, self.log, self.answers = [], [], [], []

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

    def approve(self, run_id, approval_id, allow):
        self.answers.append((run_id, approval_id, allow))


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
        self.assertEqual(self.get("/api/journal?days=0")[0], 403)
        self.assertEqual(self.get("/api/nexus?now=1")[0], 403)
        self.assertEqual(self.get("/api/journal?days=5", self.cookie)[0], 404)
        self.assertEqual(self.get("/api/journal?days=1", self.cookie)[0], 200)
        self.assertEqual(len(self.fake.started), before)

    def test_answering_needs_the_apps_own_page_too(self):
        self.assertEqual(self.post("/api/approve", {"run_id": "r", "approval_id": "a", "allow": True})[0], 403)
        self.assertEqual(self.post("/api/approve", {"run_id": "r", "approval_id": "a", "allow": True}, self.cookie, origin="http://127.0.0.1:1")[0], 403)
        self.assertEqual(self.fake.answers, [])

    def test_the_mode_is_read_unless_asked_and_nothing_else_is_accepted(self):
        self.assertEqual(self.post("/api/start", self.task(mode="write"), self.cookie)[0], 200)
        self.assertEqual(self.fake.started[-1]["mode"], "write")
        before = len(self.fake.started)
        for mode in ("full", "", None, True, ["write"]):
            self.assertEqual(self.post("/api/start", self.task(mode=mode), self.cookie)[0], 400, mode)
        self.assertEqual(len(self.fake.started), before)

    def test_only_the_mapped_folders(self):
        before = len(self.fake.started)
        for folder in ("..", "../", "docs/..", str(Path(self.folder.name)), "missing"):
            status, body = self.post("/api/start", self.task(folder=folder), self.cookie)
            self.assertEqual((status, json.loads(body)["code"]), (400, "invalid_cwd"), folder)
        self.assertEqual(len(self.fake.started), before)

    def test_a_run_is_read_only_and_journalled_without_secrets_or_answers(self):
        status, body = self.post("/api/start", self.task(prompt="token = abc123456789 ilə bax\nikinci sətir"), self.cookie)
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



class JournalTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.agents = server.agentapi.Agents(Path(folder.name, "journal.jsonl"), FakeAgents())

    def write(self, *lines):
        self.agents.journal.write_text("\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines), encoding="utf-8")

    def test_tokens_are_counted_the_same_way_for_both_agents(self):
        count = server.agentapi.tokens
        self.assertEqual(count({"input_tokens": 8, "output_tokens": 5, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 20}),
                         {"new": 28, "cached": 100, "out": 5})
        self.assertEqual(count({"input_tokens": 120, "cached_input_tokens": 100, "output_tokens": 5}), {"new": 20, "cached": 100, "out": 5})
        for nothing in (None, {}, "x", {"input_tokens": "5"}):
            self.assertIsNone(count(nothing))

    def test_periods_sums_and_damaged_lines(self):
        now = time.time()
        self.write(
            {"ts": now - 40 * 86400, "event": "start", "run_id": "old", "provider": "claude", "model": "a", "title": "köhnə"},
            {"ts": now - 40 * 86400 + 5, "event": "finish", "run_id": "old", "status": "ok", "usage": {"input_tokens": 7, "output_tokens": 1}},
            "{broken", "[]", {"event": "start", "run_id": 5}, {"ts": now, "event": "finish", "run_id": "nobody", "status": "ok"},
            {"ts": now, "event": "start", "run_id": "one", "provider": "claude", "model": "a", "title": "bir"},
            {"ts": now, "event": "finish", "run_id": "one", "status": "ok", "usage": {"input_tokens": 10, "output_tokens": 2}, "tools": {"Read": 3}},
            {"ts": now, "event": "start", "run_id": "two", "provider": "codex", "model": "b", "title": "iki"},
            {"ts": now, "event": "stop", "run_id": "two"},
            {"ts": now, "event": "finish", "run_id": "two", "status": "stopped", "usage": None},
        )
        today = self.agents.past(1)
        self.assertEqual([r["run_id"] for r in today["runs"]], ["two", "one"])
        self.assertEqual((today["runs"][1]["tools"], today["runs"][0]["tokens"]), ({"Read": 3}, None))
        self.assertEqual([(m["model"], m["runs"], m["new"], m["out"], m["unknown"]) for m in today["models"]], [("a", 1, 10, 2, 0), ("b", 1, 0, 0, 1)])
        self.assertEqual((self.agents.past(30)["count"], self.agents.past(0)["count"]), (2, 3))

    def test_the_end_of_a_run_keeps_how_often_tools_were_used(self):
        self.agents.module.log = [{"seq": 1, "type": "tool", "name": "Read", "summary": "x"}, {"seq": 2, "type": "tool", "name": "Read", "summary": "x"},
                                  {"seq": 3, "type": "finished", "status": "ok", "usage": None}]
        self.agents.follow("r")
        self.assertEqual(self.agents.read()[-1]["tools"], {"Read": 2})

    def test_answers_reach_the_agent_and_the_journal_without_the_change_itself(self):
        a, fake = self.agents, self.agents.module
        a.write("start", "r", provider="codex", model="m", mode="write", title="t")
        fake.log = [
            {"seq": 1, "type": "approval", "approval_id": "cmd", "action": "command", "detail": "xəbərdarlıq\nC:/x\ngit push token=abc123456"},
            {"seq": 2, "type": "file", "path": "şəkil.txt", "change": "edited"},
            {"seq": 3, "type": "approval", "approval_id": "end", "action": "apply", "detail": "diff --git a/x b/x\n+gizli mətn"},
        ]
        for body in ({"approval_id": "nope", "allow": True}, {"approval_id": "cmd", "allow": "yes"}, {"approval_id": "cmd"}, {"approval_id": "cmd", "allow": 1}):
            with self.assertRaises(server.agentapi.Refused):
                a.approve({"run_id": "r", **body})
        self.assertEqual(fake.answers, [])
        a.approve({"run_id": "r", "approval_id": "cmd", "allow": False})
        a.approve({"run_id": "r", "approval_id": "end", "allow": True})
        self.assertEqual(fake.answers, [("r", "cmd", False), ("r", "end", True)])
        self.assertEqual([e.get("allowed") for e in a.events("r", 0)["events"]], [False, None, True])
        run = a.past(0)["runs"][0]
        self.assertEqual([(d["allowed"], d["action"], d["what"]) for d in run["decisions"]],
                         [(False, "command", "git push [gizlədildi]"), (True, "apply", "şəkil.txt")])
        self.assertNotIn("gizli mətn", a.journal.read_text(encoding="utf-8"))

    def test_an_unanswered_request_is_counted_until_the_run_ends(self):
        a, fake = self.agents, self.agents.module
        fake.runs = lambda: [{"run_id": "r", "finished": None}]
        fake.log = [{"seq": 1, "type": "approval", "approval_id": "x", "action": "file", "detail": ""}]
        thread = threading.Thread(target=a.follow, args=("r",), daemon=True)
        thread.start()
        time.sleep(0.2)
        self.assertEqual(a.runs()["runs"][0]["waiting"], 1)
        fake.log.append({"seq": 2, "type": "finished", "status": "stopped", "usage": None})
        thread.join(3)
        self.assertEqual(a.runs()["runs"][0]["waiting"], 0)

    def test_an_empty_journal(self):
        self.assertEqual(self.agents.past(0), {"runs": [], "count": 0, "models": [], "files": []})


if __name__ == "__main__":
    unittest.main()
