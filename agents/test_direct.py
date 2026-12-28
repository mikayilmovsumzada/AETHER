import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import agents
from agents import direct, discovery, runner
from agents.errors import AetherError

_FAKE = r'''
import json, sys
from pathlib import Path

def send(**msg):
    print(json.dumps(msg), flush=True)

def receive():
    return json.loads(sys.stdin.buffer.readline())

args = sys.argv[1:]
if args[0] == "app-server":
    assert receive()["params"]["capabilities"]["experimentalApi"]
    send(id=1, result={})
    assert receive()["method"] == "initialized"
    settings = receive()["params"]
    assert settings["sandbox"] == "workspace-write" and settings["isolatedDynamicTools"]
    assert settings["environments"] == [] and settings["ephemeral"]
    assert Path(settings["cwd"]) == Path.cwd()
    settings.update(thread={"id":"t"},sandbox={"type":"readOnly","networkAccess":False})
    if Path("fail-isolation").exists():
        settings["isolatedDynamicTools"] = False
        send(id=2, result=settings)
        sys.exit()
    send(id=2, result=settings)
    prompt = receive()["params"]["input"][0]["text"]
    assert prompt not in args
    send(id=3, result={"turn":{"id":"run"}})

    def tool(name, **kwargs):
        send(id=9, method="item/tool/call", params={"threadId":"t","turnId":"run",
             "tool":name,"arguments":kwargs})
        reply=receive()
        if reply.get("method") == "command/exec":
            p=reply["params"]
            assert p["sandboxPolicy"]["type"]=="workspaceWrite"
            assert not p["sandboxPolicy"]["networkAccess"]
            send(id=reply["id"], result={"exitCode":0,"stdout":"fixture"})
            reply=receive()
        assert reply["id"]==9
        return reply["result"]["success"]

    assert not tool("read_text",path="../other")
    assert not tool("write_text",path=".git/config",text="bad")
    assert not tool("read_text",path=".env")
    assert tool("write_text",path="sub/created.txt",text="sample")
    assert tool("read_text",path="sub/created.txt")
    assert tool("run_command",argv=["npm","run","build"],network=False)
    assert not tool("run_command",argv=["git","push"],network=True)
    assert tool("delete_file",path="keep.txt") == (prompt=="allow")
    send(method="turn/completed",params={"threadId":"t","turn":{"id":"run","status":"completed"}})
else:
    assert args[args.index("--setting-sources")+1]==""
    assert "--strict-mcp-config" in args and "--restricted" in args and "--safe-mode" in args
    assert args[args.index("--permission-prompt-tool")+1]=="stdio"
    assert args[args.index("--input-format")+1]=="stream-json"
    assert args[args.index("--permission-mode")+1]=="manual"
    assert "Bash" in json.loads(args[args.index("--settings")+1])["permissions"]["ask"]
    assert receive()["request"]["subtype"]=="initialize"
    send(type="control_response",response={"request_id":"init","subtype":"success"})
    prompt=receive()["message"]["content"]
    assert prompt not in args

    def tool(name, **kwargs):
        send(type="control_request",request_id="r",request={"subtype":"can_use_tool",
             "tool_name":name,"input":kwargs})
        reply=receive()["response"]
        assert reply["request_id"]=="r"
        if reply["response"]["behavior"]=="allow":
            assert reply["response"]["updatedInput"]==kwargs
            return True
        return False

    assert not tool("Read",file_path="BurPro/notes")
    assert not tool("Write",file_path="../outside",content="bad")
    assert not tool("Bash",command="cat .env")
    assert tool("Write",file_path="edit.txt",content="edited")
    Path("edit.txt").write_bytes(b"edited")
    assert tool("Bash",command="npm run build")
    assert not tool("Bash",command="npm run build && git push")
    if tool("Bash",command="rm keep.txt"):
        Path("keep.txt").unlink()
    send(type="result",subtype="success",result="Done")
'''


class DirectTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cwd = self.home / "project"
        self.cwd.mkdir()
        (self.cwd / "keep.txt").touch()
        (self.cwd / "edit.txt").touch()
        (self.cwd / "package.json").write_text('{"scripts":{"build":"tsc"}}', encoding="utf-8")
        fake = self.home / "fake.py"
        fake.write_text(_FAKE, encoding="utf-8")
        self.enterContext(patch.object(runner, "_runs", {}))
        self.enterContext(patch.object(discovery, "supports_work", return_value=True))
        for provider in ("claude", "codex"):
            self.enterContext(patch.object(discovery, "_find_" + provider, return_value="fixture"))
            self.enterContext(patch.object(discovery, "_" + provider + "_models",
                                           return_value=[{"id":"fixture", "efforts":["low"]}]))
        popen = subprocess.Popen

        def launch(args, **kwargs):
            if args[0] != "fixture":
                return popen(args, **kwargs)
            self.assertEqual(args[0], "fixture")
            self.assertEqual(kwargs["cwd"], self.cwd)
            return popen([sys.executable, "-B", str(fake), *args[1:]], **kwargs)

        self.launch = self.enterContext(patch.object(subprocess, "Popen", side_effect=launch))
        self.addCleanup(self.stop)

    def stop(self):
        for run in agents.runs():
            if not run["finished"]:
                agents.stop(run["run_id"])
                self.wait(run["run_id"], "finished")

    def start(self, provider, prompt="deny", mode="work"):
        return agents.start(provider, "fixture", "low", prompt, self.cwd, mode)

    def wait(self, rid, kind, after=0):
        deadline = time.monotonic()+8
        while time.monotonic() < deadline:
            log = agents.events(rid, after)
            for event in log:
                if event["type"]==kind:
                    return event
            if log and log[-1]["type"]=="finished":
                break
            time.sleep(.02)
        self.fail(str(agents.events(rid)))

    def test_no_start_with_protected_descendant_or_link(self):
        folder = self.cwd / "nested"
        folder.mkdir()
        (folder / ".env").touch()
        # Claude in work mode keeps out of them by itself (test_claude_work.py), but links stop it too.
        for provider, mode in (("claude","read"), ("codex","read"), ("codex","write"), ("codex","work")):
            with self.assertRaises(AetherError) as raised:
                self.start(provider, "search parent with shell", mode)
            self.assertEqual(raised.exception.code, "closed_files")
        folder.rename(self.home / "outside")
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.home / "outside"), str(folder))
        else:
            folder.symlink_to(self.home / "outside", target_is_directory=True)
        for provider, mode in (("codex","read"), ("claude","work")):
            with self.assertRaises(AetherError):
                self.start(provider, mode=mode)
        self.launch.assert_not_called()

    def test_codex_requires_isolation(self):
        (self.cwd / "fail-isolation").touch()
        rid = self.start("codex")
        self.assertEqual(self.wait(rid, "finished")["status"], "failed")
        self.assertFalse((self.cwd / "sub").exists())

    def test_unknown_commands_and_script_hooks_require_approval(self):
        for argv in (("npm", "install"), ("git", "push"), ("deploy",), ("rm", "keep.txt"),
                     ("npm", "run", "build", "--", "other"), ("python", "-c", "pass")):
            self.assertFalse(direct.local_command(self.cwd, argv))
        for scripts in ({"build": "git push"}, {"build": "tsc", "postbuild": "deploy"}):
            (self.cwd / "package.json").write_text(json.dumps({"scripts": scripts}), encoding="utf-8")
            self.assertFalse(direct.local_command(self.cwd, ("npm", "run", "build")))

    def test_unverified_cli_never_starts_work(self):
        with patch.object(discovery, "supports_work", return_value=False):
            with self.assertRaises(AetherError):
                self.start("claude")
        self.launch.assert_not_called()

    def test_stop_expires_approval(self):
        for provider in ("claude", "codex"):
            rid = self.start(provider)
            pending = self.wait(rid, "approval")
            agents.stop(rid)
            self.assertEqual(self.wait(rid, "finished")["status"], "stopped")
            with self.assertRaises(AetherError):
                agents.approve(rid, pending["approval_id"], True)

    def exercise(self, provider, allow):
        rid = self.start(provider, "allow" if allow else "deny")
        first = self.wait(rid, "approval")
        self.assertIn("push", first["detail"])
        agents.approve(rid, first["approval_id"], False)
        second = self.wait(rid, "approval", first["seq"])
        self.assertIn("keep.txt", second["detail"])
        self.assertTrue((self.cwd / "keep.txt").exists())
        with self.assertRaises(AetherError):
            agents.approve(rid, first["approval_id"], True)
        agents.approve(rid, second["approval_id"], allow)
        self.assertEqual(self.wait(rid, "finished")["status"], "ok")
        self.assertEqual((self.cwd / "keep.txt").exists(), not allow)
        log = agents.events(rid)
        self.assertFalse(any(e.get("action")=="apply" for e in log))
        files = {e["path"]: e["change"] for e in log if e["type"]=="file"}
        expected = {"edit.txt":"edited"} if provider=="claude" else {"sub/created.txt":"created"}
        if allow:
            expected["keep.txt"] = "deleted"
        self.assertEqual(files, expected)

    def test_codex_accept(self):
        self.exercise("codex", True)

    def test_codex_refuse(self):
        self.exercise("codex", False)

    def test_claude_accept(self):
        self.exercise("claude", True)

    def test_claude_refuse(self):
        self.exercise("claude", False)
