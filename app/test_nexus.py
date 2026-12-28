"""What NEXUS says about services:  python -B -m unittest app.test_nexus"""
import http.server
import json
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from app import server

nexus = server.services


def said(state, offline=False):
    return nexus.result(state, state, offline=offline)


class NexusTest(unittest.TestCase):
    def collect(self, nodes, links=(), **looks):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder, "nexus.json")
            config.write_text(json.dumps({"zones": [], "nodes": [{"zone": "z", "name": n["id"], **n} for n in nodes],
                                          "links": list(links), "hide_tasks": ["Hidden"]}), encoding="utf-8")
            found = nexus.Nexus(config, {"tasks": lambda: [], **looks}).collect()
        return {n["id"]: n for n in found["nodes"]}, found

    def test_the_real_list_is_sound(self):
        config = json.loads(nexus.CONFIG.read_text(encoding="utf-8"))
        ids = [n["id"] for n in config["nodes"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertLessEqual({n["zone"] for n in config["nodes"]}, {z["id"] for z in config["zones"]})
        self.assertLessEqual({end for link in config["links"] for end in link[:2]}, set(ids))
        for node in config["nodes"]:
            self.assertEqual(len({"http", "port", "worker", "log", "tasks", "until", "closed"} & set(node)), 1, node["id"])

    def test_a_site_that_answers_fails_or_is_gone(self):
        class Site(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(500 if self.path == "/broken" else 302)
                self.end_headers()

            def log_message(self, *args):
                pass

        site = http.server.HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{site.server_port}"
        self.assertEqual(nexus.look_http(base + "/")["state"], "ok")
        self.assertEqual(nexus.look_http(base + "/broken")["text"], "xəta verir (500)")
        self.assertEqual(nexus.look_port(f"127.0.0.1:{site.server_port}")["state"], "ok")
        site.shutdown()
        site.server_close()
        self.assertEqual((nexus.look_http(base + "/")["state"], nexus.look_port(base[7:])["state"]), ("bad", "bad"))

    def test_dates(self):
        for days, state in ((-1, "bad"), (0, "warn"), (14, "warn"), (15, "ok")):
            self.assertEqual(nexus.look_until((date.today() + timedelta(days=days)).isoformat())["state"], state, days)

    def test_a_bot_that_runs_by_the_clock(self):
        now = datetime.now(nexus.timezone.utc)

        def look(*rows):
            nexus.ACCOUNT[:] = ["a" * 32]
            data = [{"status": s, "n": str(n), "last": (now - timedelta(minutes=m)).strftime("%Y-%m-%d %H:%M:%S")} for s, n, m in rows]
            return nexus.look_worker("bot", lambda *words: json.dumps({"data": data}))
        self.addCleanup(nexus.ACCOUNT.clear)
        self.assertEqual(look(("success", 1400, 3), ("exception", 2, 300))["state"], "ok")
        self.assertEqual(look(("success", 1400, 3), ("exception", 2, 300))["rows"][1][1], "1402 işləmə, 2 xəta")
        self.assertEqual(look(("success", 900, 200))["state"], "bad")  # stopped
        self.assertEqual(look(("success", 900, 200), ("exception", 199, 1))["text"], "xəta ilə işləyir")
        self.assertEqual(look()["state"], "bad")
        self.assertEqual(nexus.look_worker("bot", lambda *words: None)["state"], "none")  # not asked, so not known
        self.assertEqual(nexus.look_worker("x' OR '1", lambda *words: self.fail("asked"))["state"], "none")

    def test_the_last_message_sent(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(nexus.Path, "home", return_value=Path(folder)):
            self.assertEqual(nexus.look_log("a.log")["state"], "none")
            Path(folder, "a.log").write_text("2026-12-24T10:00:00 FAIL x\n2026-12-25T11:23:09 sent x\n2026-12-26T09:00:00 DRY y\n", encoding="utf-8")
            self.assertEqual((nexus.look_log("a.log")["state"], nexus.look_log("a.log")["text"][:19]), ("ok", "son mesaj 25 dekabr"))
            Path(folder, "a.log").write_text("2026-12-25T11:23:09 FAIL x", encoding="utf-8")
            self.assertEqual(nexus.look_log("a.log")["state"], "bad")

    def test_tasks(self):
        later = (datetime.now() + timedelta(days=9)).isoformat(timespec="seconds")
        fine = {"name": "a", "state": "Ready", "result": 0, "next": later, "last": "2026-12-01T10:00:00"}
        for change, state in (({}, "ok"), ({"result": 0xC000013A}, "warn"), ({"result": 1}, "warn"), ({"state": "Disabled"}, "warn"),
                              ({"state": "Running", "result": 0x41301}, "ok"), ({"result": 0x41303, "last": "1999-11-30T00:00:00"}, "ok"),
                              ({"next": None}, "ok")):
            self.assertEqual(nexus.look_tasks([{**fine, **change}])["state"], state, change)
        self.assertEqual(nexus.look_tasks([])["state"], "bad")

    def test_one_lost_answer_is_asked_again(self):
        answers = [said("bad", offline=True), said("ok")]
        nodes, _ = self.collect([{"id": "a", "http": "https://a.test/"}], http=lambda url: answers.pop(0))
        self.assertEqual(nodes["a"]["state"], "ok")

    def test_no_internet_is_not_an_outage_of_everything(self):
        nodes = [{"id": "a", "http": "https://a.test/"}, {"id": "b", "port": "b.test:1"}, {"id": "c", "http": "http://localhost:1/"}]
        gone = {"http": lambda url: said("bad", offline=True), "port": lambda address: said("bad", offline=True)}
        found, _ = self.collect(nodes, **gone)
        self.assertEqual([found[i]["state"] for i in "abc"], ["none", "none", "bad"])
        found, _ = self.collect(nodes, **{**gone, "port": lambda address: said("ok")})
        self.assertEqual(found["a"]["state"], "bad")

    def test_new_tasks_appear_and_unsafe_links_do_not(self):
        tasks = [{"name": n, "state": "Ready", "result": 0, "next": None, "last": None} for n in ("Known-1", "New", "Hidden")]
        found, data = self.collect([{"id": "k", "tasks": "Known-*", "open": "javascript:alert(1)"}, {"id": "x", "closed": "səbəb"}],
                                   [["k", "x", "a"], ["k", "gone", "b"]], tasks=lambda: tasks)
        self.assertEqual(list(found), ["k", "x", "task:New"])
        self.assertEqual((found["k"]["open"], found["x"]["rows"], len(data["links"])), ("", [["Səbəb", "səbəb"]], 1))
        self.assertEqual(self.collect([{"id": "k", "tasks": "*"}], tasks=lambda: None)[0]["k"]["state"], "none")

    def test_answers_at_once_and_looks_behind(self):
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder, "nexus.json")
            broken.write_text("{", encoding="utf-8")
            n = nexus.Nexus(broken)
            self.assertTrue(n.now()["checking"])
            for _ in range(100):
                if not n.now()["checking"]:
                    break
                time.sleep(0.02)
            self.assertIn("nexus.json", n.now()["error"])


if __name__ == "__main__":
    unittest.main()
