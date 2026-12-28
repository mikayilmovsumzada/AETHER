import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from app import server
from app.server import agentapi

undo = agentapi.undo


class UndoTest(unittest.TestCase):
    """A working agent's changes can be taken back, and nothing else is touched."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name, "root").resolve()
        self.work = self.root / "Mətnlər"
        (self.work / "alt").mkdir(parents=True)
        (self.root / "adi").mkdir()
        for name, data in (("a.md", b"bir\r\niki\n"), ("alt/b c.txt", "şəkil\n".encode()), ("sil.txt", b"qalsin\n"), ("film.mp4", b"0"), (".gitignore", b"*.mp4\n"), (".gitattributes", b"* text=auto\n")):
            (self.work / name).write_bytes(data)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "ilk")
        patch = mock.patch.object(server.build, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)
        self.over, self.count = {}, 0
        self.journal = Path(folder.name, "data", "journal.jsonl")
        self.agents = self.open()
        self.addCleanup(lambda: self.over.update(dict.fromkeys(self.over, True)))

    def open(self):
        fake = mock.Mock(start=self.begin, runs=lambda: [], events=lambda r, after=0: [{"seq": 1, "type": "finished", "status": "ok"}] if self.over[r] and not after else [],
                         providers=lambda: [{"id": "claude", "closes": ["read", "work"], "models": []}])
        return agentapi.Agents(self.journal, fake)

    def begin(self, *args, mode):
        self.count += 1
        self.over[f"run-{self.count}"] = False
        return f"run-{self.count}"

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.work, capture_output=True, check=True).stdout.decode().strip()

    def run_agent(self, change, folder="Mətnlər", end=True):
        run = self.agents.start({"provider": "claude", "model": "m", "effort": "low", "prompt": "iş", "folder": folder, "mode": "work"})["run_id"]
        change()
        if end:
            self.over[run] = True
            self.wait()
        return run

    def wait(self):
        for _ in range(200):
            if not self.agents.working:
                return
            time.sleep(0.05)
        self.fail("iş bitmədi")

    def write(self, name, data):
        (self.work / name).parent.mkdir(parents=True, exist_ok=True)
        (self.work / name).write_bytes(data)

    def look(self):
        return {p.relative_to(self.work).as_posix(): p.read_bytes() for p in self.work.rglob("*") if p.is_file() and ".git" not in p.parts}

    def refused(self, *args, **kwargs):
        with self.assertRaises(agentapi.Refused) as raised:
            self.agents.undo(*args, **kwargs)
        return raised.exception.code

    def test_one_run_goes_back_to_the_exact_bytes(self):
        self.write("a.md", b"menim\r\nsetrim\n")  # not committed, mixed line endings
        self.write("yeni qeyd.md", b"menim\n")  # Git does not know it
        before, state = self.look(), (self.git("status", "--porcelain"), self.git("rev-parse", "HEAD"), self.git("branch", "-a"))

        def change():
            self.write("a.md", b"agent\n")
            self.write("alt/b c.txt", b"agent\n")
            self.write("yeni qeyd.md", b"agent\n")
            self.write("çıxış/yeni.md", b"agent\n")
            (self.work / "sil.txt").unlink()

        run = self.run_agent(change)
        after = self.look()
        shown = self.agents.undo(run)
        self.assertEqual({s["path"]: s["what"] for s in shown["steps"]},
                         {"a.md": "restore", "alt/b c.txt": "restore", "yeni qeyd.md": "restore", "çıxış/yeni.md": "remove", "sil.txt": "return"})
        self.assertEqual((shown["left"], shown["loose"], self.look()), ([], False, after))  # looking changes nothing
        self.agents = self.open()  # it also works after AETHER was opened again
        self.assertEqual(len(self.agents.undo(run, do=True)["done"]), 5)
        self.assertEqual(self.look(), before)
        self.assertEqual((self.git("status", "--porcelain"), self.git("rev-parse", "HEAD"), self.git("branch", "-a")), state)
        self.assertEqual(self.agents.past(1)["runs"][0]["undone"], 5)
        self.assertEqual(self.agents.undo(run)["steps"], [])
        self.assertNotIn("menim", self.journal.read_text(encoding="utf-8"))

    def test_later_changes_are_left_alone(self):
        first = self.run_agent(lambda: (self.write("a.md", b"agent 1\n"), self.write("alt/b c.txt", b"agent 1\n"), self.write("n.md", b"1\n")))
        second = self.run_agent(lambda: self.write("a.md", b"agent 2\n"))
        self.write("n.md", b"menim\n")
        result = self.agents.undo(first, do=True)
        self.assertEqual(([d["path"] for d in result["done"]], result["left"]), (["alt/b c.txt"], ["a.md", "n.md"]))
        self.assertEqual((self.look()["a.md"], self.look()["n.md"]), (b"agent 2\n", b"menim\n"))
        self.agents.undo(second, do=True)
        self.assertEqual(self.look()["a.md"], b"agent 1\n")
        self.assertEqual(self.agents.undo(first, do=True)["left"], ["n.md"])  # the last one first, then the earlier one
        self.assertEqual(self.look()["a.md"], b"bir\r\niki\n")

    def test_closed_and_ignored_files_are_never_kept(self):
        self.write(".env", b"X=fixture-secret\n")
        run = self.run_agent(lambda: (self.write(".env", b"X=2\n"), self.write("film.mp4", b"1"), self.write(".gitignore", b"*.mp4\na.md\n"), self.write("a.md", b"2\n")))
        points = [undo.tree(self.work, ref) for ref in self.git("for-each-ref", "--format=%(refname)", "refs/aether/").split()]
        self.assertEqual(len(points), 2)
        for point in points:
            self.assertFalse({".env", "film.mp4"} & set(point))
        blob = subprocess.run(["git", "hash-object", "--no-filters", "--stdin"], input=b"X=fixture-secret\n", cwd=self.work, capture_output=True).stdout.decode().strip()
        self.assertNotEqual(subprocess.run(["git", "cat-file", "-e", blob], cwd=self.work, capture_output=True).returncode, 0)
        self.assertEqual([s["path"] for s in self.agents.undo(run)["steps"]], [".gitignore", "a.md"])  # hiding a file from Git does not hide the change

    @unittest.skipUnless(os.name == "nt", "junction")
    def test_a_link_put_there_later_is_not_followed(self):
        run = self.run_agent(lambda: self.write("alt/b c.txt", b"agent\n"))
        outside = self.root / "adi"
        (outside / "b c.txt").write_bytes(b"agent\n")
        (self.work / "alt" / "b c.txt").unlink()
        (self.work / "alt").rmdir()
        import _winapi
        _winapi.CreateJunction(str(outside), str(self.work / "alt"))
        self.assertEqual(self.agents.undo(run, do=True), {"done": [], "left": ["alt/b c.txt"]})
        self.assertEqual((outside / "b c.txt").read_bytes(), b"agent\n")

    def test_not_while_an_agent_works_and_not_without_a_point(self):
        run = self.run_agent(lambda: self.write("a.md", b"agent\n"), end=False)
        self.assertEqual((self.refused(run), self.refused(run, do=True)), ("busy", "busy"))
        self.over[run] = True
        self.wait()
        plain = self.run_agent(lambda: None, folder="adi")  # no Git in this folder: the job runs, but cannot be taken back
        for wrong in (plain, "yoxdur", None, 5, ""):
            self.assertEqual(self.refused(wrong), "no_point")
        lines = self.journal.read_text(encoding="utf-8").splitlines()
        bad = {**json.loads(lines[0]), "run_id": "bad", "point": {"key": "../../heads/main", "folder": "Mətnlər"}}
        self.journal.write_text("\n".join([*lines, json.dumps(bad)]) + "\n", encoding="utf-8")
        self.assertEqual(self.refused("bad"), "no_point")

    def test_a_run_whose_end_was_missed(self):
        run = self.run_agent(lambda: self.write("a.md", b"agent\n"), end=False)
        self.agents = self.open()  # AETHER was closed in the middle
        for _ in range(2):
            self.assertTrue(self.agents.undo(run)["loose"])
        self.agents.undo(run, do=True)
        self.assertEqual(self.look()["a.md"], b"bir\r\niki\n")

    def test_only_the_last_runs_are_kept(self):
        with mock.patch.object(undo, "KEPT", 2):
            runs = [self.run_agent(lambda n=n: self.write("a.md", b"%d\n" % n)) for n in range(3)]
        keys = {r.split("/")[2] for r in self.git("for-each-ref", "--format=%(refname)", "refs/aether/").split()}
        self.assertEqual(len(keys), 2)
        self.assertEqual(self.agents.undo(runs[2])["steps"], [{"path": "a.md", "what": "restore"}])

    def test_nothing_starts_without_its_point(self):
        with mock.patch.object(undo, "keep", side_effect=undo.Failed), self.assertRaises(agentapi.Refused):
            self.run_agent(lambda: None)
        self.assertEqual((self.count, self.agents.working), (0, {}))

    def test_hooks_of_the_folder_are_not_run(self):
        hook = self.work / ".git" / "hooks" / "reference-transaction"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho x > ../hook-ran.txt\necho x > hook-ran.txt\n", encoding="utf-8")
        hook.chmod(0o755)
        self.run_agent(lambda: None)
        self.assertEqual(list(self.root.rglob("hook-ran.txt")), [])
