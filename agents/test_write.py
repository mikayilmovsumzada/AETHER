import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import agents
from agents import discovery, runner, worktree
from agents.errors import AetherError


_SERVER = r'''
import json
import sys
from pathlib import Path

def send(**record):
    print(json.dumps(record), flush=True)

def receive():
    return json.loads(sys.stdin.buffer.readline())

assert sys.argv[1:3] == ["app-server", "--stdio"]
assert receive()["method"] == "initialize"
send(id=1, result={})
assert receive()["method"] == "initialized"
thread = receive()
assert thread["method"] == "thread/start"
settings = thread["params"]
assert settings["ephemeral"] and settings["sandbox"] == "workspace-write"
assert settings["approvalsReviewer"] == "user" and settings["approvalPolicy"] == "on-request"
assert Path(settings["cwd"]) == Path.cwd()
assert settings["model"] == "fixture"
send(id=2, result=dict(settings, thread={"id":"thread"}, sandbox={"type":"workspaceWrite"}))
turn = receive()
assert turn["method"] == "turn/start"
assert turn["params"]["effort"] == "medium"
assert turn["params"]["sandboxPolicy"]["networkAccess"] is False
prompt = turn["params"]["input"][0]["text"]
assert prompt not in sys.argv
send(id=3, result={"turn":{"id":"turn"}})
ids = {"threadId":"thread","turnId":"turn"}
if prompt == "requests":
    send(id=91, method="item/permissions/requestApproval", params=ids)
    assert receive() == {"id":91, "result":{"permissions":{}}}
    send(id=92, method="item/commandExecution/requestApproval",
         params=dict(ids, itemId="x", command="API_TOKEN=fixture-only-private"))
    assert receive() == {"id":92,"result":{"decision":"decline"}}
    send(id=93, method="item/commandExecution/requestApproval",
         params=dict(ids, itemId="a",command="git status",cwd=str(Path.cwd())))
    change = {"path":"new.txt","kind":{"type":"add"},"diff":"+new"}
    send(method="item/started", params=dict(ids, item={"id":"b","type":"fileChange","changes":[change]}))
    send(id="94", method="item/fileChange/requestApproval", params=dict(ids, itemId="b"))
    assert receive() == {"id":"94","result":{"decision":"accept"}}
    assert receive() == {"id":93,"result":{"decision":"decline"}}
    Path("new.txt").write_bytes(b"new\n")
elif prompt in ("stop", "disconnect", "resolved"):
    send(id=7,method="item/commandExecution/requestApproval",params=dict(ids,itemId="a",command="git status"))
    if prompt == "disconnect":
        sys.exit(1)
    if prompt == "resolved":
        send(method="serverRequest/resolved",params={"threadId":"thread","requestId":7})
        send(method="item/completed",params=dict(ids,item={"type":"agentMessage","text":"resolved"}))
    receive()
elif prompt == "blocked":
    Path("client_secret.json").touch()
elif prompt == "outside":
    Path("../outside.txt").write_bytes(b"outside")
elif prompt == "delete":
    Path("README.md").unlink()
elif prompt == "fail":
    send(method="turn/completed",params={"threadId":"thread","turn":{"id":"turn","status":"failed"}})
    sys.exit(0)
else:
    assert Path("README.md").exists()
    Path("README.md").write_bytes(b"reviewed\n")
    Path("new.txt").write_bytes(b"new\n")
send(method="item/completed",params=dict(ids,item={"type":"agentMessage","text":"Hazır"}))
send(method="thread/tokenUsage/updated",params=dict(ids,tokenUsage={"total":{"inputTokens":4}}))
send(method="turn/completed",params={"threadId":"thread","turn":{"id":"turn","status":"completed"}})
if prompt == "crash":
    sys.exit(1)
'''


class WriteTests(unittest.TestCase):
    def setUp(self):
        project = Path(__file__).resolve().parents[1]
        data = project / "data"
        data.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=data)
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.source = self.home / "sample repo"
        # A local disposable clone gives us a real HEAD without making commits.
        worktree._git(self.home, "clone", "--local", "--no-hardlinks", "--quiet",
                      str(project), str(self.source))
        self.folder = self.source / "agents"
        self.original = (self.folder / "README.md").read_bytes()
        server = self.home / "server.py"
        server.write_text(_SERVER, encoding="utf-8")
        self.enterContext(patch.object(worktree, "_PROJECT", self.source))
        self.enterContext(patch.object(runner, "_runs", {}))
        self.enterContext(patch.object(discovery, "_find_codex", return_value="fake-codex"))
        self.enterContext(patch.object(discovery, "supports_write", return_value=True))
        self.enterContext(patch.object(discovery, "_codex_models", return_value=[
            {"id": "fixture", "efforts": ["medium"], "write": True}
        ]))
        popen = subprocess.Popen

        def launch(args, **kwargs):
            if args[0] == "fake-codex":
                self.assertIsInstance(args, list)
                self.assertFalse(kwargs.get("shell", False))
                self.assertEqual(Path(kwargs["cwd"]).parent.parent, self.source / "data" / "worktrees")
                return popen([sys.executable, "-B", str(server), *args[1:]], **kwargs)
            return popen(args, **kwargs)

        self.enterContext(patch.object(subprocess, "Popen", side_effect=launch))
        self.addCleanup(self.stop_remaining)

    def test_copy_of_a_project_outside_aether_stays_under_aether(self):
        home = self.home / "AETHER nüsxəsi"
        (home / "data").mkdir(parents=True)
        with patch.object(worktree, "_PROJECT", home):
            work = worktree.create(self.folder, "a" * 32)
            self.assertEqual((work.root.parent, work.source), (home / "data" / "worktrees", self.source))
            self.assertEqual((work.cwd / "README.md").read_bytes(), self.original)
            (work.cwd / "README.md").write_bytes(self.original + b"yeni\n")
            self.assertEqual((self.folder / "README.md").read_bytes(), self.original)
            changes, patch_text = work.review()
            work.apply(changes, patch_text)
            self.assertEqual((self.folder / "README.md").read_bytes().replace(b"\r\n", b"\n"), self.original.replace(b"\r\n", b"\n") + b"yeni\n")
            with self.assertRaises(AetherError):
                worktree.create(work.cwd, "b" * 32)

    def start(self, prompt):
        return agents.start("codex", "fixture", "medium", prompt, self.folder, mode="write")

    def wait(self, run_id, kind, action=None):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            log = agents.events(run_id)
            for event in log:
                if event["type"] == kind and (action is None or event.get("action") == action):
                    return event
            if log[-1]["type"] == "finished":
                break
            time.sleep(0.02)
        self.fail(f"Missing {kind} {action}: {[e['type'] for e in agents.events(run_id)]}")

    def stop_remaining(self):
        for run in agents.runs():
            if run["finished"] is None:
                agents.stop(run["run_id"])
                self.wait(run["run_id"], "finished")

    def assert_original(self):
        self.assertEqual((self.folder / "README.md").read_bytes(), self.original)
        self.assertFalse((self.folder / "new.txt").exists())

    def test_two_pending_requests_and_separate_final_approval(self):
        run_id = self.start("requests")
        command = self.wait(run_id, "approval", "command")
        file = self.wait(run_id, "approval", "file")
        self.assertIn("git status", command["detail"])
        self.assertIn("new.txt", file["detail"])
        with self.assertRaises(AetherError):
            agents.approve(run_id, command["approval_id"], 1)
        agents.approve(run_id, file["approval_id"], True)
        with self.assertRaises(AetherError):
            agents.approve(run_id, file["approval_id"], True)
        agents.approve(run_id, command["approval_id"], False)
        review = self.wait(run_id, "approval", "apply")
        self.assertIn("+new", review["detail"])
        self.assert_original()
        agents.approve(run_id, review["approval_id"], False)
        finished = self.wait(run_id, "finished")
        self.assertEqual(finished["status"], "ok")
        self.assertEqual(finished["usage"], {"input_tokens": 4})
        self.assertNotIn("fixture-only-private", json.dumps(agents.events(run_id)))
        self.assertEqual((Path(agents.runs()[0]["cwd"]) / "new.txt").read_bytes(), b"new\n")
        self.assert_original()

    def test_accepted_copy_removed_and_checkout_endings_kept(self):
        worktree._git(self.source, "config", "core.autocrlf", "true")
        for ending in (b"\n", b"\r\n"):
            with self.subTest(ending=ending):
                original = self.original.replace(b"\r\n", b"\n").replace(b"\n", ending)
                (self.folder / "README.md").write_bytes(original)
                run_id = self.start("edit")
                review = self.wait(run_id, "approval", "apply")
                copy = self.source / "data" / "worktrees" / run_id
                self.assertTrue(copy.exists())
                agents.approve(run_id, review["approval_id"], True)
                self.assertEqual(self.wait(run_id, "finished")["status"], "ok")
                self.assertEqual((self.folder / "README.md").read_bytes(), b"reviewed" + ending)
                self.assertFalse(copy.exists())
                self.assertNotIn(run_id.encode(), worktree._git(self.source, "worktree", "list"))
                (self.folder / "new.txt").unlink()

    def test_concurrent_runs_only_apply_reviewed_bytes(self):
        first = self.start("first")
        second = self.start("second")
        review = self.wait(first, "approval", "apply")
        other = self.wait(second, "approval", "apply")
        self.assert_original()
        folders = {run["run_id"]: Path(run["cwd"]) for run in agents.runs()}
        self.assertNotEqual(folders[first], folders[second])
        self.assertNotEqual(folders[first], self.folder)
        self.assertTrue((folders[first].parent / ".git").is_file())
        with self.assertRaises(AetherError):
            agents.approve(second, review["approval_id"], True)
        (folders[first] / "new.txt").write_bytes(b"unreviewed")
        agents.approve(first, review["approval_id"], True)
        self.assertEqual(self.wait(first, "finished")["status"], "ok")
        self.assertEqual((self.folder / "README.md").read_text(), "reviewed\n")
        self.assertEqual((self.folder / "new.txt").read_text(), "new\n")
        self.assertEqual((folders[first] / "new.txt").read_bytes(), b"unreviewed")
        agents.approve(second, other["approval_id"], True)
        self.assertEqual(self.wait(second, "finished")["status"], "failed")
        with self.assertRaises(AetherError):
            agents.approve(first, review["approval_id"], True)

    def test_local_edits_block_whole_patch(self):
        run_id = self.start("edit")
        review = self.wait(run_id, "approval", "apply")
        (self.folder / "README.md").write_bytes(b"local")
        agents.approve(run_id, review["approval_id"], True)
        self.assertEqual(self.wait(run_id, "finished")["status"], "failed")
        self.assertEqual((self.folder / "README.md").read_bytes(), b"local")
        self.assertFalse((self.folder / "new.txt").exists())

    def test_pending_requests_expire(self):
        for prompt in ("stop", "resolved", "disconnect", "review"):
            with self.subTest(prompt=prompt):
                run_id = self.start(prompt)
                request = self.wait(run_id, "approval")
                if prompt == "resolved":
                    self.wait(run_id, "text")
                    with self.assertRaises(AetherError):
                        agents.approve(run_id, request["approval_id"], True)
                if prompt != "disconnect":
                    agents.stop(run_id)
                expected = "failed" if prompt == "disconnect" else "stopped"
                self.assertEqual(self.wait(run_id, "finished")["status"], expected)
                with self.assertRaises(AetherError):
                    agents.approve(run_id, request["approval_id"], True)
                self.assert_original()

    def test_rejected_output_does_not_offer_apply(self):
        for prompt in ("fail", "blocked", "outside", "crash"):
            with self.subTest(prompt=prompt):
                run_id = self.start(prompt)
                self.assertEqual(self.wait(run_id, "finished")["status"], "failed")
                self.assertFalse(any(e["type"] == "approval" for e in agents.events(run_id)))
                self.assert_original()
                self.assertFalse((self.source / "outside.txt").exists())

    def test_deletion_requires_a_separate_decision(self):
        run_id = self.start("delete")
        review = self.wait(run_id, "approval", "apply")
        self.assertEqual(self.wait(run_id, "file")["change"], "deleted")
        self.assert_original()
        agents.approve(run_id, review["approval_id"], False)
        self.assertEqual(self.wait(run_id, "finished")["status"], "ok")
        self.assert_original()

    def test_failed_launch_removes_unused_worktree(self):
        with patch("agents.write_cli.arguments", return_value=[str(self.home / "missing.exe")]):
            with self.assertRaises(AetherError) as caught:
                self.start("fail")
        self.assertEqual(caught.exception.code, "start_failed")
        self.assertEqual(list((self.source / "data" / "worktrees").iterdir()), [])
        self.assertEqual(agents.runs(), [])

    def test_unsupported_provider_and_untracked_folder(self):
        with self.assertRaises(AetherError):
            agents.start("claude", "fixture", "medium", "task", self.folder, mode="write")
        self.folder = self.source / "untracked"
        self.folder.mkdir()
        with self.assertRaises(AetherError):
            self.start("task")
        self.assertEqual(agents.runs(), [])
