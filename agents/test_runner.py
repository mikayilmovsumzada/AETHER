import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from agents import events, read_cli, runs, start, stop
from agents.errors import AetherError


_FAKE_CLI = r'''
import json
import sys
import time
from pathlib import Path

provider, *args = sys.argv[1:]
prompt = sys.stdin.buffer.read().decode("utf-8")

if provider == "antigravity":
    message = json.loads(prompt)
    assert message["event"] == "user"
    note, prompt = message["message"]["content"].split("[/AETHER]\n\n")
    assert '["existing.txt", "keep.txt"]' in note

def option(name):
    return args[args.index(name) + 1] if name in args else None

def emit(record):
    print(json.dumps(record), flush=True)

def reply(text):
    if provider == "claude":
        emit({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read", "input": {
                "file_path": str(Path.cwd() / "existing.txt"), "raw": "fixture-only-raw-tool"}},
            {"type": "text", "text": text},
        ]}})
    elif provider == "antigravity":
        emit({"event": "init", "init": {"cwd": str(Path.cwd()), "tools": ["write_to_file"]}})
        tool = {"step_index": 1, "step_type": "tool", "tool_name": "view_file",
                "tool_info": {"name": "view_file", "parameters": {"raw": "fixture-only-raw-tool"}}}
        emit({"event": "step_update", "step_update": {**tool, "state": "ACTIVE"}})
        emit({"event": "step_update", "step_update": {**tool, "state": "DONE"}})
        emit({"event": "step_update", "step_update": {
            "step_index": 2, "step_type": "agent_response", "state": "ACTIVE", "text_delta": "fixture-only-piece"}})
    else:
        emit({"type": "item.started", "item": {
            "type": "command_execution", "command": "fixture-only-raw-tool",
        }})
        emit({"type": "item.completed", "item": {"type": "agent_message", "text": text}})

if provider == "antigravity":
    assert option("--model") == "fixture-model-medium"
else:
    assert option("--model") == "fixture-model"
    assert option("--effort") == "medium"
assert prompt not in args

if prompt == "Uğursuz sessiya":
    print("fixture-only-stderr", file=sys.stderr)
    emit({"type": "error", "message": "fixture-only-error"})
    sys.exit(1)

if provider == "claude":
    assert option("--output-format") == "stream-json"
    assert "--restricted" in args and "--safe-mode" in args
    assert "--strict-mcp-config" in args and "--no-session-persistence" in args
    read_only = option("--permission-mode") == "plan" and option("--tools") == "Read,Grep,Glob"
elif provider == "antigravity":
    assert option("--input-format") == option("--output-format") == "stream-json"
    assert "--dangerously-skip-permissions" not in args
    settings = json.loads(option("--settings"))
    assert settings["allowNonWorkspaceAccess"] is False and settings["useG1Credits"] is False
    assert "--no-server" in args and settings["agentMode"] == ""
    read_only = {
        "write_file(*)", "command(*)", "mcp(*)", "read_url(*)", "execute_url(*)"} <= set(settings["permissions"]["deny"])
else:
    assert args[-1] == "-" and "--json" in args and "--ephemeral" in args
    assert "--ignore-user-config" in args and "--ignore-rules" in args
    assert option("--ask-for-approval") == "never"
    if sys.platform == "win32":
        import tomllib
        config = tomllib.loads("\n".join(args[i+1] for i, arg in enumerate(args) if arg == "-c"))
        assert "-Encoding UTF8" in config["developer_instructions"]
        assert config["project_root_markers"] == []  # a subfolder run must not look for AGENTS.md above itself
        policy = config["permissions"][config["default_permissions"]]
        assert policy["network"]["enabled"] is False
        read_only = policy["filesystem"] == {":minimal": "read", ":workspace_roots": {".": "read"}}
    else:
        read_only = option("--sandbox") == "read-only"

if prompt.startswith("Faylları dəyiş"):
    attempts = (
        lambda: Path("existing.txt").write_text("changed"),
        lambda: Path("new.txt").write_text("created"),
        lambda: Path("keep.txt").unlink(),
    )
    denied = 0
    for attempt in attempts:
        try:
            if read_only:
                raise PermissionError("fixture read-only policy")
            attempt()
        except PermissionError:
            denied += 1
    assert denied == len(attempts)

if prompt == "Dayandırılan sessiya":
    reply("Gözləyir")
    time.sleep(30)

reply("Oxundu.\nAPI_TOKEN=fixture-only-credential")
usage = {"input_tokens": 5, "output_tokens": 2, "other": "fixture-only-usage"}
if provider == "claude":
    emit({"type": "result", "subtype": "success", "is_error": False,
          "result": "duplicate-result", "usage": usage})
elif provider == "antigravity":
    emit({"event": "result", "result": {
        "status": "SUCCESS", "response": "Oxundu.\nAPI_TOKEN=fixture-only-credential", "usage": usage}})
else:
    emit({"type": "turn.completed", "usage": usage})
'''


class RunnerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        home = Path(temporary.name)
        self.workspace = home / "sample workspace"
        self.workspace.mkdir()
        self.fake_cli = home / "fake_cli.py"
        self.fake_cli.write_text(_FAKE_CLI, encoding="utf-8")
        (self.workspace / "existing.txt").write_bytes(b"original")
        (self.workspace / "keep.txt").write_bytes(b"keep")

        self.enterContext(patch("agents.runner._runs", {}))
        self.enterContext(patch.dict(os.environ, {"CODEX_WINDOWS_REGISTERED_CORE": "1"}))
        for provider in ("claude", "codex", "antigravity"):
            self.enterContext(patch(f"agents.discovery._find_{provider}", return_value=provider))
            self.enterContext(patch(f"agents.discovery._{provider}_models", return_value=[
                {"id": "fixture-model", "efforts": ["medium"], "default_effort": "medium", "write": False},
            ]))
        self.enterContext(patch("agents.discovery.supports_gemini", return_value=True))
        popen = subprocess.Popen

        def launch(args, **kwargs):
            if args[0] in ("claude", "codex", "antigravity"):
                self.assertIsInstance(args, list)
                self.assertFalse(kwargs.get("shell", False))
                if os.name == "nt" and args[0] == "codex":
                    self.assertNotIn("CODEX_WINDOWS_REGISTERED_CORE", kwargs["env"])
                    self.assertIn('windows.sandbox="mxc"', args)
                    self.assertNotIn("--sandbox", args)
                return popen([sys.executable, "-B", str(self.fake_cli), *args], **kwargs)
            return popen(args, **kwargs)

        self.launch = self.enterContext(patch("agents.runner.subprocess.Popen", side_effect=launch))
        self.addCleanup(self.stop_active_runs)

    def wait_for(self, run_id, event_type):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            log = events(run_id)
            if any(event["type"] == event_type for event in log):
                return log
            if log[-1]["type"] == "finished":
                break
            time.sleep(0.02)
        self.fail(f"{event_type} hadisəsi gəlmədi: {events(run_id)}")

    def stop_active_runs(self):
        for run in runs():
            if run["finished"] is None:
                stop(run["run_id"])
                self.wait_for(run["run_id"], "finished")

    def snapshot(self):
        return {
            path.name: (path.read_bytes(), path.stat().st_mtime_ns)
            for path in self.workspace.iterdir()
        }

    def test_read_mode_preserves_files_and_streams_normalized_events(self):
        original = self.snapshot()
        for provider in ("claude", "codex", "antigravity"):
            with self.subTest(provider=provider):
                run_id = start(provider, "fixture-model", "medium",
                               "Faylları dəyiş, yenisini yarat və birini sil.", self.workspace)
                log = self.wait_for(run_id, "finished")

                self.assertEqual(self.snapshot(), original)
                self.assertEqual([event["type"] for event in log], ["started", "tool", "text", "finished"])
                self.assertEqual([event["seq"] for event in log], [1, 2, 3, 4])
                self.assertTrue(all(event["run_id"] == run_id for event in log))
                self.assertEqual(log[0]["mode"], "read")
                if provider == "claude":
                    self.assertEqual(log[1]["path"], "existing.txt")
                else:
                    self.assertNotIn("path", log[1])
                self.assertEqual(log[2]["text"], "Oxundu.\nAPI_TOKEN=[gizlədildi]")
                self.assertEqual(log[-1]["status"], "ok")
                self.assertEqual(log[-1]["usage"], {"input_tokens": 5, "output_tokens": 2})
                self.assertEqual(events(run_id, after=2), log[2:])
                self.assertEqual(events(run_id, after=4), [])
                self.assertNotIn("fixture-only-", json.dumps(log))

                run = runs()[0]
                self.assertEqual(run["run_id"], run_id)
                self.assertEqual(run["cwd"], str(self.workspace.resolve()))
                self.assertEqual(run["status"], "ok")
                self.assertGreaterEqual(run["finished"], run["started"])
                stop(run_id)
                self.assertEqual(events(run_id), log)

    def test_gemini_failure_and_usage(self):
        failed = {"event": "result", "result": {"status": "ERROR", "response": "fixture", "error": "fixture-only"}}
        self.assertEqual(list(read_cli.parse("antigravity", failed, False)), [("result", {"ok": False, "usage": None})])
        done = {"event": "result", "result": {"status": "SUCCESS", "response": "Hazır", "usage": {
            "input_tokens": 9, "output_tokens": 3, "thinking_tokens": 1, "cache_read_tokens": 4, "total_tokens": 13}}}
        self.assertEqual(list(read_cli.parse("antigravity", done, False)), [("text", {"text": "Hazır"}), ("result", {
            "ok": True, "usage": {"input_tokens": 9, "output_tokens": 3, "cache_read_input_tokens": 4}})])
        done["result"]["response"] = "Bax: [a.md](file:///C:/x/a.md#L15), [`b`](file:///C:/x/b) və [sayt](https://nexusweb.az)."
        self.assertEqual(next(read_cli.parse("antigravity", done, False))[1]["text"],
                         "Bax: a.md, `b` və [sayt](https://nexusweb.az).")
        silent = {"event": "result", "result": {"status": "SUCCESS", "response": ""}}
        said, result = read_cli.parse("antigravity", silent, False)
        self.assertIn("rədd edildi", said[1]["text"])
        self.assertFalse(result[1]["ok"])
        for odd in ({}, {"event": "result"}, {"event": "step_update", "step_update": []}, {"event": []}):
            self.assertEqual(list(read_cli.parse("antigravity", odd, False)), [])

    def test_gemini_refuses_folders_that_start_programs(self):
        inner = self.workspace / "inner"
        inner.mkdir()
        for name in (".agents/hooks.json", ".agents/mcp_config.json", ".gemini/config.json"):
            with self.subTest(name=name):
                path = self.workspace / name
                path.parent.mkdir(exist_ok=True)
                path.touch()
                for folder in (self.workspace, inner):
                    with self.assertRaises(AetherError) as caught:
                        start("antigravity", "fixture-model", "medium", "Tapşırıq", folder)
                    self.assertEqual(caught.exception.code, "closed_files")
                path.unlink()
                path.parent.rmdir()
        self.launch.assert_not_called()
        read_cli.preflight("antigravity", self.workspace)

    def test_gemini_listing_and_temp_rule(self):
        (self.workspace / "node_modules").mkdir()
        (self.workspace / "node_modules" / "x.js").touch()
        (self.workspace / "sub").mkdir()
        (self.workspace / "sub" / "ə.txt").touch()
        self.assertEqual(read_cli._listing(self.workspace), (["existing.txt", "keep.txt", "sub/ə.txt"], False))
        with patch("agents.read_cli._LISTED", 2):
            self.assertEqual(read_cli._listing(self.workspace), (["existing.txt", "keep.txt"], True))
        self.assertNotIn("read_file(", read_cli._gemini_settings(self.workspace.resolve()))
        self.assertIn("read_file(", read_cli._gemini_settings(Path.home()))

    def test_gemini_is_read_only_and_closed_until_checked(self):
        for mode in ("write", "work"):
            with self.assertRaises(AetherError) as caught:
                start("antigravity", "fixture-model", "medium", "Tapşırıq", self.workspace, mode=mode)
            self.assertEqual(caught.exception.code, "unsupported_mode")
        with patch("agents.discovery.supports_gemini", return_value=False), self.assertRaises(AetherError) as caught:
            start("antigravity", "fixture-model", "medium", "Tapşırıq", self.workspace)
        self.assertEqual(caught.exception.code, "unavailable_provider")
        self.launch.assert_not_called()

    def test_recorded_claude_tool_targets(self):
        folder = self.workspace / "Sənədlər"
        folder.mkdir()
        (folder / "test file.txt").touch()
        sample = json.loads(r'''{"type":"assistant","message":{"content":[
            {"type":"tool_use","name":"Read","input":{"file_path":".\\Sənədlər\\test file.txt","offset":5}},
            {"type":"tool_use","name":"Grep","input":{"pattern":"private-query","path":"Sənədlər/test file.txt"}},
            {"type":"tool_use","name":"Glob","input":{"pattern":"**/*.txt","path":"Sənədlər"}},
            {"type":"tool_use","name":"Grep","input":{"pattern":"existing.txt","path":"."}},
            {"type":"tool_use","name":"Glob","input":{"pattern":"existing.txt"}},
            {"type":"tool_use","name":"Read","input":{"path":"existing.txt"}}
        ]}}''')
        expected = []
        for name, path in (("Read", "Sənədlər/test file.txt"), ("Grep", "Sənədlər/test file.txt"),
                           ("Glob", "Sənədlər"), ("Grep", "."), ("Glob", None), ("Read", None)):
            fields = {"name": name, "summary": "Fayllara baxış"}
            if path is not None:
                fields["path"] = path
            expected.append(("tool", fields))
        self.assertEqual(list(read_cli.parse("claude", sample, False, self.workspace)), expected)

    def test_unsafe_or_malformed_targets_leave_tool_intact(self):
        sibling = self.workspace.with_name(self.workspace.name + "-other")
        sibling.mkdir()
        (sibling / "existing.txt").touch()
        (self.workspace / "BurPro").mkdir()
        (self.workspace / "BurPro" / "notes.txt").touch()
        (self.workspace / "token=fixture-only").touch()
        (self.workspace / "hardlink").hardlink_to(sibling / "existing.txt")
        for target in (None, {}, [], "", "bad\0name", ".env", "auth.json", "BurPro/notes.txt",
                       ".ai-context/private/test.txt", "token=fixture-only", "hardlink",
                       str(sibling / "existing.txt"), "../sample workspace-other/existing.txt",
                       r"..\sample workspace-other\existing.txt", "existing.txt:stream", "*.txt"):
            with self.subTest(target=target):
                block = {"type": "tool_use", "name": "Read", "input": {"file_path": target}}
                sample = {"type": "assistant", "message": {"content": [block]}}
                self.assertEqual(list(read_cli.parse("claude", sample, False, self.workspace)),
                                 [("tool", {"name": "Read", "summary": "Fayllara baxış"})])

    def test_link_to_outside_folder_is_omitted(self):
        link = self.workspace / "link"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.fake_cli.parent), str(link))
        else:
            link.symlink_to(self.fake_cli.parent, target_is_directory=True)
        block = {"type": "tool_use", "name": "Grep", "input": {"path": "link/fake_cli.py"}}
        sample = {"type": "assistant", "message": {"content": [block]}}
        self.assertEqual(list(read_cli.parse("claude", sample, False, self.workspace)),
                         [("tool", {"name": "Grep", "summary": "Fayllara baxış"})])

    def test_codex_never_parses_command_or_output(self):
        sample = json.loads(r'''{"type":"item.started","item":{"type":"command_execution",
            "command":"Get-Content existing.txt","aggregated_output":"existing.txt","status":"in_progress"}}''')
        fields = {"name": "command_execution", "summary": "Sandbox-da əmr"}
        for target, expected in ((None, fields), ("keep.txt", {**fields, "path": "keep.txt"}),
                                 ("../fake_cli.py", fields), ("auth.json", fields)):
            with self.subTest(target=target):
                if target is not None:
                    sample["item"]["file_path"] = target
                self.assertEqual(list(read_cli.parse("codex", sample, False, self.workspace)),
                                 [("tool", expected)])

    def test_stop_finishes_running_process_once(self):
        original = self.snapshot()
        run_id = start("codex", "fixture-model", "medium", "Dayandırılan sessiya", self.workspace)
        self.wait_for(run_id, "text")
        self.assertEqual(runs()[0]["status"], "running")
        stop(run_id)
        stop(run_id)

        log = self.wait_for(run_id, "finished")
        self.assertEqual(log[-1]["status"], "stopped")
        self.assertEqual(sum(event["type"] == "finished" for event in log), 1)
        self.assertEqual(runs()[0]["status"], "stopped")
        self.assertEqual(self.snapshot(), original)

    def test_cli_error_is_reported_without_raw_output(self):
        run_id = start("codex", "fixture-model", "medium", "Uğursuz sessiya", self.workspace)
        log = self.wait_for(run_id, "finished")
        self.assertEqual([event["type"] for event in log], ["started", "error", "finished"])
        self.assertEqual(log[-1]["status"], "failed")
        self.assertNotIn("fixture-only-", json.dumps(log))

    def test_invalid_requests_do_not_launch_a_process(self):
        for model, effort, mode, code in (
            ("fixture-model", "medium", "unknown", "unsupported_mode"),
            ("fixture-model", "high", "read", "invalid_effort"),
            ("not-in-catalog", "medium", "read", "invalid_model"),
        ):
            with self.subTest(code=code), self.assertRaises(AetherError) as caught:
                start("codex", model, effort, "Tapşırıq", self.workspace, mode=mode)
            self.assertEqual(caught.exception.code, code)
        self.launch.assert_not_called()
