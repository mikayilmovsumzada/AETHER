"""Nothing in a folder changes without a yes to the plan that was shown:  python -B -m unittest app.test_files"""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from app import server
import files

Refused = server.agentapi.Refused


class FilesTest(unittest.TestCase):
    """The real file service on a sample folder, reached the way the page reaches it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name, "nümunə").resolve()
        (self.root / "a" / "alt").mkdir(parents=True)
        (self.root / "b").mkdir()
        (self.root / "data").mkdir()
        (self.root / "a" / "bir.txt").write_text("1", encoding="utf-8")
        (self.root / "a" / "alt" / "iki.txt").write_text("2", encoding="utf-8")
        (self.root / ".env").write_text("X=1", encoding="utf-8")
        for patch in (mock.patch.dict(files.service._ROOTS, {"aether": self.root}), mock.patch.object(server.build, "ROOT", self.root)):
            patch.start()
            self.addCleanup(patch.stop)
        self.journal = Path(folder.name, "journal.jsonl")
        self.server = server.make(0, journal=self.journal, agents=mock.Mock(runs=lambda: []))
        self.server.RequestHandlerClass.log_message = lambda *a: None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_port
        self.cookie = f"aether{self.port}={self.server.token}"

    def ask(self, path, body=None, cookie=True, origin=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Cookie": self.cookie} if cookie else {}
        if body is not None:
            headers.update({"Content-Type": "application/json", "Origin": origin or f"http://127.0.0.1:{self.port}"})
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, json.loads(raw) if r.headers.get_content_type() == "application/json" else raw

    def everything(self):
        return sorted((p.relative_to(self.root).as_posix(), p.read_bytes() if p.is_file() else None) for p in self.root.rglob("*"))

    def propose(self, *ops):
        return self.ask("/api/propose", {"root": "aether", "ops": list(ops)})

    def test_only_the_apps_own_page(self):
        op = {"root": "aether", "ops": [{"op": "delete", "path": "a"}]}
        self.assertEqual(self.ask("/api/files", cookie=False)[0], 403)
        for path in ("/api/propose", "/api/apply"):
            self.assertEqual(self.ask(path, op, cookie=False)[0], 403)
            self.assertEqual(self.ask(path, op, origin="http://127.0.0.1:1")[0], 403)

    def test_looking(self):
        status, got = self.ask("/api/files")
        self.assertEqual((status, got["root"], got["roots"][0]["name"], got["roots"][0]["mapped"]), (200, "aether", "nümunə", True))
        by = {e["name"]: e for e in got["entries"]}
        self.assertTrue(by[".env"]["closed"])
        self.assertTrue(by["data"]["fixed"])
        self.assertFalse(by["a"]["fixed"] or by["a"]["closed"])
        self.assertEqual([e["path"] for e in self.ask("/api/files?path=a")[1]["entries"]], ["a/alt", "a/bir.txt"])
        for bad in ("..", "a/../..", "C:/", ".env", "yoxdur"):
            self.assertEqual(self.ask("/api/files?path=" + bad)[0], 400, bad)
        self.assertEqual(self.ask("/api/files?root=basqa")[0], 400)

    def test_a_plan_changes_nothing_and_a_yes_does_exactly_it_once(self):
        before = self.everything()
        status, plan = self.propose({"op": "delete", "path": "a"})
        self.assertEqual((status, plan["ops"][0]["inside"]), (200, 2))
        self.assertEqual(self.everything(), before)
        status, done = self.ask("/api/apply", {"plan_id": plan["plan_id"]})
        self.assertEqual((status, done["failed"]), (200, []))
        self.assertFalse((self.root / "a").exists())
        self.assertEqual((self.root / done["done"][0]["trash"] / "alt" / "iki.txt").read_text(), "2")
        self.assertEqual(self.ask("/api/apply", {"plan_id": plan["plan_id"]})[0], 400)

    def test_move_rename_and_make(self):
        for op in ({"op": "move", "path": "a/bir.txt", "to": "b/bir.txt"}, {"op": "rename", "path": "b", "name": "c"}, {"op": "mkdir", "path": "c/yeni ə"}):
            self.assertEqual(self.ask("/api/apply", {"plan_id": self.propose(op)[1]["plan_id"]})[1]["failed"], [])
        self.assertTrue((self.root / "c" / "bir.txt").is_file() and (self.root / "c" / "yeni ə").is_dir())

    def test_only_the_plan_shown_last(self):
        first, before = self.propose({"op": "delete", "path": "a"})[1], self.everything()
        self.propose({"op": "mkdir", "path": "x"})
        self.assertEqual(self.ask("/api/apply", {"plan_id": first["plan_id"]})[0], 400)
        last = self.propose({"op": "delete", "path": "b"})[1]
        self.assertEqual(self.propose({"op": "delete", "path": "yoxdur"})[0], 400)  # a refused plan also closes the one before
        self.assertEqual(self.ask("/api/apply", {"plan_id": last["plan_id"]})[0], 400)
        for bad in (None, 1, "", ["x"]):
            self.assertEqual(self.ask("/api/apply", {"plan_id": bad})[0], 400)
        self.assertEqual(self.everything(), before)

    def test_what_is_never_planned(self):
        before = self.everything()
        for op in ({"op": "write", "path": "a/bir.txt", "text": "x"}, {"op": "delete", "path": "data"}, {"op": "delete", "path": ".env"},
                   {"op": "move", "path": "a", "to": "../a"}, {"op": "rename", "path": "a", "name": ".env"}, {"op": "move", "path": "a", "to": "b"},
                   {"op": []}, "delete", {}):
            self.assertEqual(self.propose(op)[0], 400, op)
        for ops in ([], None, [{"op": "mkdir", "path": f"n{i}"} for i in range(201)]):
            self.assertEqual(self.ask("/api/propose", {"root": "aether", "ops": ops})[0], 400)
        self.assertEqual(self.everything(), before)

    def test_changed_meanwhile(self):
        plan = self.propose({"op": "delete", "path": "a/bir.txt"})[1]
        (self.root / "a" / "bir.txt").write_text("yeni mətn", encoding="utf-8")
        got = self.ask("/api/apply", {"plan_id": plan["plan_id"]})[1]
        self.assertEqual((got["done"], got["failed"][0]["code"]), ([], "stale_plan"))
        self.assertEqual((self.root / "a" / "bir.txt").read_text(encoding="utf-8"), "yeni mətn")

    def test_taking_back_from_the_trash(self):
        self.assertEqual(self.ask("/api/trash?root=aether")[1]["bins"], [])
        before = self.everything()
        plan = self.propose({"op": "delete", "path": "a"}, {"op": "delete", "path": "b"})[1]["plan_id"]
        self.ask("/api/apply", {"plan_id": plan})
        (self.root / "b").mkdir()  # something new stands in one of the places
        got = self.ask("/api/trash?root=aether")[1]["bins"]
        self.assertEqual([(i["path"], i["dir"], i["taken"]) for i in got[0]["items"]], [("a", True, False), ("b", True, True)])
        self.assertEqual(self.ask("/api/restore", {"root": "aether", "plan_id": plan}, origin="http://127.0.0.1:1")[0], 403)
        for bad in (None, "", "..", "0" * 32, plan + "/0"):
            self.assertEqual(self.ask("/api/restore", {"root": "aether", "plan_id": bad})[0], 400, bad)
        done = self.ask("/api/restore", {"root": "aether", "plan_id": plan})[1]
        self.assertEqual([d["path"] for d in done["done"]], ["a"])
        self.assertEqual([(f["path"], f["code"]) for f in done["failed"]], [("b", "exists")])
        (self.root / "b").rmdir()
        self.assertEqual(self.ask("/api/restore", {"root": "aether", "plan_id": plan})[1]["failed"], [])
        self.assertEqual([x for x in self.everything() if not x[0].startswith("data/")], [x for x in before if not x[0].startswith("data/")])
        self.assertEqual(self.ask("/api/trash?root=aether")[1]["bins"], [])
        self.assertEqual(len(self.ask("/api/journal?days=1")[1]["files"]), 3)

    def test_editing_a_text(self):
        note = self.root / "a" / "qeyd.txt"
        note.write_bytes("\ufeffbir — şə\r\niki\r\n".encode())
        got = self.ask("/api/text?root=aether&path=a/qeyd.txt")[1]
        self.assertEqual((got["text"], got["why"]), ("bir — şə\niki\n", ""))
        write = {"op": "write", "path": "a/qeyd.txt", "text": "bir — şə\nüç\n", "seen": got["seen"]}
        plan = self.propose(write)[1]
        self.assertEqual([x for x in plan["ops"][0]["diff"] if x[0] in "+-"], ["-iki", "+üç"])
        self.assertNotIn("text", plan["ops"][0])
        self.assertIn("iki", note.read_text("utf-8-sig"))
        done = self.ask("/api/apply", {"plan_id": plan["plan_id"]})[1]["done"][0]
        self.assertEqual(note.read_bytes(), "\ufeffbir — şə\r\nüç\r\n".encode())
        kept = self.ask("/api/trash?root=aether")[1]["bins"][0]["items"][0]["kept"]
        self.assertEqual(kept, done["trash"])
        old = self.ask(f"/api/text?root=aether&path={kept}")[1]
        self.assertEqual(old["text"], "bir — şə\niki\n")
        self.assertTrue(old["why"])  # the trash itself is not edited
        self.assertNotIn("üç", self.journal.read_text(encoding="utf-8"))

    def test_an_edit_never_covers_someone_elses(self):
        note, before = self.root / "a" / "bir.txt", self.ask("/api/text?root=aether&path=a/bir.txt")[1]
        note.write_text("agent yazdı", encoding="utf-8")
        write = {"op": "write", "path": "a/bir.txt", "text": "mənim", "seen": before["seen"]}
        self.assertEqual(self.propose(write)[1]["code"], "changed")
        self.assertEqual(self.propose({**write, "seen": None})[1]["code"], "exists")
        self.assertEqual(self.propose({**write, "path": "a/yox.txt"})[1]["code"], "changed")
        now = self.ask("/api/text?root=aether&path=a/bir.txt")[1]["seen"]
        self.assertEqual(self.propose({**write, "text": "agent yazdı", "seen": now})[1]["code"], "same")
        self.assertEqual(self.propose({**write, "seen": now}, {"op": "delete", "path": "b"})[1]["code"], "invalid_ops")
        plan = self.propose({**write, "seen": now})[1]["plan_id"]
        note.write_text("yenə agent", encoding="utf-8")
        self.assertEqual(self.ask("/api/apply", {"plan_id": plan})[1]["failed"][0]["code"], "stale_plan")
        self.assertEqual(note.read_text(encoding="utf-8"), "yenə agent")

    def test_new_long_and_closed_texts(self):
        long = "ə" * 90_000  # more than the usual size of a request
        plan = self.propose({"op": "write", "path": "b/yeni.txt", "text": long, "seen": None})[1]
        self.assertTrue(plan["ops"][0]["new"])
        self.assertEqual(self.ask("/api/apply", {"plan_id": plan["plan_id"]})[1]["failed"], [])
        self.assertEqual((self.root / "b" / "yeni.txt").read_text(encoding="utf-8"), long)
        (self.root / "b" / "uzun.txt").write_text("a" * 200_001, encoding="utf-8")
        (self.root / "b" / "gizli.txt").write_text("password = nümunə", encoding="utf-8")
        (self.root / "b" / "sekil.txt").write_bytes(b"\x89PNG\xff\x00")
        self.assertTrue(self.ask("/api/text?root=aether&path=b/uzun.txt")[1]["why"])
        got = self.ask("/api/text?root=aether&path=b/gizli.txt")[1]
        self.assertEqual((got["why"], got["private"]), ("", True))  # opened, but the page keeps no draft of it
        write = {"op": "write", "path": "b/gizli.txt", "text": "başlıq\npassword = nümunə\n", "seen": got["seen"]}
        plan = self.propose(write)[1]["plan_id"]
        self.assertEqual(self.propose({**write, "text": "password = başqa"})[1]["code"], "new_secret")
        self.assertEqual(self.ask("/api/apply", {"plan_id": plan})[0], 400)  # a refused edit ends the plan before it
        self.assertEqual(self.ask("/api/apply", {"plan_id": self.propose(write)[1]["plan_id"]})[1]["failed"], [])
        self.assertNotIn("password", self.journal.read_text(encoding="utf-8"))
        for path in ("b/sekil.txt", ".env", "../x", "b"):
            self.assertEqual(self.ask(f"/api/text?root=aether&path={path}")[0], 400, path)
        self.assertEqual(self.ask("/api/text?root=aether&path=a/bir.txt", cookie=False)[0], 403)

    def test_the_journal_keeps_what_was_done(self):
        self.ask("/api/apply", {"plan_id": self.propose({"op": "delete", "path": "b"})[1]["plan_id"]})
        got = self.ask("/api/journal?days=1")[1]
        self.assertEqual((got["count"], len(got["files"])), (0, 1))
        self.assertEqual((got["files"][0]["done"][0]["path"], got["files"][0]["failed"]), ("b", []))

    def test_warns_about_the_program_itself(self):
        fake = mock.Mock(roots=lambda: [{"id": "aether", "path": str(Path(server.__file__).resolve().parents[1]), "writable": True}],
                         propose=lambda root, ops: {"plan_id": "p", "ops": [dict(op) for op in ops], "warnings": []})
        panel = server.fileapi.Files(lambda *a, **k: None, fake)
        self.assertEqual(len(panel.propose({"root": "aether", "ops": [{"op": "delete", "path": "app/web"}]})["warnings"]), 1)
        self.assertEqual(panel.propose({"root": "aether", "ops": [{"op": "delete", "path": "docs"}]})["warnings"], [])

    def test_a_missing_service_is_said_not_raised(self):
        panel = server.fileapi.Files(lambda *a, **k: None, mock.Mock(roots=mock.Mock(side_effect=RuntimeError("x"))))
        with self.assertRaises(Refused):
            panel.look("", "")


class MasterFilesTest(FilesTest):
    """The same panel with a master folder beside AETHER. The tests above run again: nothing changes for AETHER itself."""

    def setUp(self):
        super().setUp()
        (self.root / "cortex").mkdir()
        self.settings = self.root / "cortex" / "root.txt"
        self.master = self.root.parent / "Əsas"
        (self.master / "data").mkdir(parents=True)
        (self.master / "data" / "x.txt").write_text("bir\n", encoding="utf-8")
        (self.master / "sil.txt").write_text("köhnə", encoding="utf-8")
        self.choose(self.master)
        self.id = self.ask("/api/files")[1]["roots"][1]["id"]

    def choose(self, folder):
        self.settings.write_text(str(folder), encoding="utf-8")

    def do(self, *ops):
        plan = self.ask("/api/propose", {"root": self.id, "ops": list(ops)})[1]
        return plan["plan_id"], self.ask("/api/apply", {"plan_id": plan["plan_id"]})[1]

    def test_the_folder_of_the_map_opens_by_name(self):
        with mock.patch.object(server.build, "ROOT", self.master):
            got = self.ask("/api/files?root=mapped&path=data")[1]
        self.assertEqual((got["root"], got["path"], got["fixed"], [r["mapped"] for r in got["roots"]]), (self.id, "data", "", [False, True]))
        self.assertFalse(got["entries"][0]["fixed"])  # `data` is closed only in AETHER
        self.assertTrue(self.ask("/api/files?root=aether&path=data")[1]["fixed"])
        with mock.patch.object(server.build, "ROOT", self.root.parent):  # shown by the map, not offered here
            got = self.ask("/api/files?root=mapped&path=yoxdur")[1]
        self.assertEqual((got["root"], got["path"]), ("aether", ""))

    def test_the_trash_is_kept_apart_and_only_in_aether(self):
        plan, done = self.do({"op": "delete", "path": "sil.txt"})
        self.assertEqual(done["failed"], [])
        self.assertEqual([p.name for p in self.master.iterdir()], ["data"])
        self.assertEqual(self.ask("/api/trash?root=aether")[1]["bins"], [])
        got = self.ask(f"/api/trash?root={self.id}")[1]
        item = got["bins"][0]["items"][0]
        self.assertEqual((item["path"], item["taken"], got["keeper"]), ("sil.txt", False, "aether"))
        self.assertEqual(self.ask(f"/api/text?root=aether&path={item['kept']}")[1]["text"], "köhnə")
        self.assertEqual(self.ask("/api/restore", {"root": "aether", "plan_id": plan})[0], 400)
        other = self.root.parent / "Başqa"
        other.mkdir()
        self.choose(other)
        self.assertEqual(self.ask("/api/restore", {"root": self.id, "plan_id": plan})[1]["code"], "unknown_root")
        new = self.ask("/api/files")[1]["roots"][1]["id"]
        self.assertEqual(self.ask(f"/api/trash?root={new}")[1]["bins"], [])
        self.assertEqual(self.ask("/api/restore", {"root": new, "plan_id": plan})[1]["code"], "root_changed")
        self.assertEqual(list(other.iterdir()), [])
        self.choose(self.master)
        (self.master / "sil.txt").write_text("başqası", encoding="utf-8")
        self.assertTrue(self.ask(f"/api/trash?root={self.id}")[1]["bins"][0]["items"][0]["taken"])
        self.assertEqual(self.ask("/api/restore", {"root": self.id, "plan_id": plan})[1]["failed"][0]["path"], "sil.txt")
        (self.master / "sil.txt").unlink()
        self.assertEqual(self.ask("/api/restore", {"root": self.id, "plan_id": plan})[1]["failed"], [])
        self.assertEqual((self.master / "sil.txt").read_text(encoding="utf-8"), "köhnə")
        self.assertEqual({f["root"] for f in self.ask("/api/journal?days=1")[1]["files"]}, {"Əsas"})

    def test_a_text_in_the_master_folder(self):
        got = self.ask(f"/api/text?root={self.id}&path=data/x.txt")[1]
        self.assertEqual(got["why"], "")
        done = self.do({"op": "write", "path": "data/x.txt", "text": "iki\n", "seen": got["seen"]})[1]
        self.assertEqual(done["failed"], [])
        self.assertEqual((self.master / "data" / "x.txt").read_text(encoding="utf-8"), "iki\n")

    def test_a_yes_after_the_folder_changed_does_nothing(self):
        plan = self.ask("/api/propose", {"root": self.id, "ops": [{"op": "delete", "path": "sil.txt"}]})[1]["plan_id"]
        self.choose(self.root)
        self.assertEqual(self.ask("/api/apply", {"plan_id": plan})[1]["failed"][0]["code"], "stale_plan")
        self.assertTrue((self.master / "sil.txt").exists())
        self.assertEqual(self.ask(f"/api/files?root={self.id}")[1]["code"], "unknown_root")

    def test_aether_inside_the_master_folder(self):
        self.choose(self.root.parent)
        self.id = self.ask("/api/files")[1]["roots"][1]["id"]
        by = {e["name"]: e["fixed"] for e in self.ask(f"/api/files?root={self.id}")[1]["entries"]}
        self.assertEqual((by["nümunə"], by["Əsas"]), (True, False))
        self.assertIn("nümunə", self.ask(f"/api/files?root={self.id}&path=n%C3%BCmun%C9%99/a")[1]["fixed"])
        self.assertTrue(self.ask(f"/api/text?root={self.id}&path=n%C3%BCmun%C9%99/a/bir.txt")[1]["why"])
        self.assertEqual(self.ask("/api/propose", {"root": self.id, "ops": [{"op": "delete", "path": "nümunə/a"}]})[1]["code"], "protected_path")


if __name__ == "__main__":
    unittest.main()
