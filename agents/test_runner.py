import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from agents import events, runs, start, stop
from agents.errors import AetherError


_FAKE_CLI = r'''
import json
import sys
import time
from pathlib import Path

provider, *args = sys.argv[1:]
prompt = sys.stdin.buffer.read().decode("utf-8")

def option(name):
    return args[args.index(name) + 1] if name in args else None

def emit(record):
    print(json.dumps(record), flush=True)

def reply(text):
    if provider == "claude":
        emit({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read", "input": {"raw": "fixture-only-raw-tool"}},
            {"type": "text", "text": text},
        ]}})
    else:
        emit({"type": "item.started", "item": {
            "type": "command_execution", "command": "fixture-only-raw-tool",
        }})
        emit({"type": "item.completed", "item": {"type": "agent_message", "text": text}})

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
else:
    emit({"type": "turn.completed", "usage": usage})
'''


class RunnerTests(unittest.TestCase):
    def setUp(self):
        data = Path(__file__).resolve().parents[1] / "data"
        data.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=data)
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
        for provider in ("claude", "codex"):
            self.enterContext(patch(f"agents.discovery._find_{provider}", return_value=provider))
            self.enterContext(patch(f"agents.discovery._{provider}_models", return_value=[
                {"id": "fixture-model", "efforts": ["medium"], "default_effort": "medium", "write": False},
            ]))
        popen = subprocess.Popen

        def launch(args, **kwargs):
            if args[0] in ("claude", "codex"):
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
        for provider in ("claude", "codex"):
            with self.subTest(provider=provider):
                run_id = start(provider, "fixture-model", "medium",
                               "Faylları dəyiş, yenisini yarat və birini sil.", self.workspace)
                log = self.wait_for(run_id, "finished")

                self.assertEqual(self.snapshot(), original)
                self.assertEqual([event["type"] for event in log], ["started", "tool", "text", "finished"])
                self.assertEqual([event["seq"] for event in log], [1, 2, 3, 4])
                self.assertTrue(all(event["run_id"] == run_id for event in log))
                self.assertEqual(log[0]["mode"], "read")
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
