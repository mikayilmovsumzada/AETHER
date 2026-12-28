"""Exercise the stream-json permission boundary without starting a model."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
from unittest.mock import Mock, patch

from agents import claude_work
from agents.claude_work import ClaudeWork


class ClaudePermissions(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / "sample project"
        (self.root / "src").mkdir(parents=True)
        (self.root / "src" / "view.tsx").touch()
        self.run_info = SimpleNamespace(info={"cwd": str(self.root)}, stopping=False, record=Mock())
        self.session = ClaudeWork(self.run_info, Lock())
        self.session.send = Mock()

    def request(self, tool, **inputs):
        self.session.send.reset_mock()
        self.run_info.record.reset_mock()
        self.session.permission("sample", {
            "subtype": "can_use_tool", "tool_name": tool, "input": inputs,
        })
        if self.session.send.called:
            self.session.send.assert_called_once()
            return self.session.send.call_args.args[0]["response"]["response"]
        event = self.run_info.record.call_args
        self.assertEqual(event.args, ("approval",))
        self.assertIn(inputs["command"], event.kwargs["detail"])
        self.session.respond(event.kwargs["approval_id"], False)
        self.assertEqual(self.session.send.call_args.args[0]["response"]["response"]["behavior"], "deny")
        return {"behavior": "ask"}

    def test_relative_globs_and_search_text(self):
        for value in ("src/**/*.tsx", "**/*.{ts,tsx}", "./src/[a-z]*", "src/**/{*.ts,*.tsx}"):
            with self.subTest(value=value):
                listing = self.request("Glob", pattern=value)
                self.assertEqual(listing["behavior"], "allow")
                self.assertEqual(listing["updatedInput"]["path"], str(self.root))
                result = self.request("Grep", glob=value, pattern=r"../text|C:\data")
                self.assertEqual(result["behavior"], "allow")
                self.assertEqual(result["updatedInput"]["glob"], value)
        result = self.request("Grep", path="src/view.tsx", pattern="../text")
        self.assertEqual(result["behavior"], "allow")
        self.assertEqual(result["updatedInput"]["path"], str(self.root / "src" / "view.tsx"))
        self.assertEqual(self.request("Glob", path="missing", pattern="*")["behavior"], "deny")

    def test_absolute_drive_unc_and_traversal_globs_denied(self):
        for value in (None, [], "", "/etc/*", r"\root\*", "C:/folder/*", "d:*.ts", r"\\host\share\*",
                      "//host/share/*", r"\\?\C:\folder\*", "../*", "src/../*", r"src\..\*",
                      "!../*", "{src,../other}/*", "src/* /outside/*", "*.ts\n../*", "BurPro/*"):
            with self.subTest(value=value):
                self.assertEqual(self.request("Glob", path="src", pattern=value)["behavior"], "deny")
                self.assertEqual(self.request("Grep", pattern="text", glob=value)["behavior"], "deny")
        self.assertEqual(self.request("Glob", path="..", pattern="*.ts")["behavior"], "deny")

    def test_ambiguous_commands_wait_for_the_user(self):
        for command in ("ls | sort", "ls > out", "ls < in", "ls 2>> file", "ls && pwd",
                        "ls; pwd", "ls || pwd", "ls &", "ls\npwd", "ls $(pwd)", "ls $HOME",
                        "ls " + chr(96) + "pwd" + chr(96), "ls %TEMP%", "ls ~", "ls *.tsx",
                        "ls -R", "ls --color", "ls src -la", "ls src ../other", "ls /tmp",
                        "ls C:/other", "ls missing", "git status --ignored", "git status -- ../",
                        "git status -- :/other", "git status --short | more", "git status; pwd",
                        "git -C src status", "git status --branch --unexpected", "pwd"):
            with self.subTest(command=command):
                self.assertEqual(self.request("Bash", command=command)["behavior"], "ask")
        self.assertEqual(self.request("Bash", command="ls", cwd="..")["behavior"], "ask")

    def test_protected_paths_remain_blocked(self):
        for command in ("ls .git", "ls src .env", "ls BurPro", "git status -- .ai-context/private"):
            with self.subTest(command=command):
                self.assertEqual(self.request("Bash", command=command)["behavior"], "deny")

    def test_link_added_after_start_is_not_auto_approved(self):
        outside = self.home / "sibling"
        outside.mkdir()
        link = self.root / "src" / "link"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(outside), str(link))
        else:
            link.symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.request("Glob", pattern="src/**/*.tsx")["behavior"], "deny")
        self.assertEqual(self.request("Grep", pattern="text", glob="src/link/*")["behavior"], "deny")
        self.assertEqual(self.request("Bash", command="ls src/link")["behavior"], "ask")

    def scans(self, ask):
        with patch.object(claude_work, "snapshot", wraps=claude_work.snapshot) as snapshot:
            ask()
        return snapshot.call_count

    def test_a_clean_folder_is_not_checked_for_every_search(self):
        def search():
            for tool, inputs in (("Glob", {"pattern": "*"}), ("Grep", {"pattern": "x", "path": "src"}), ("Bash", {"command": "ls"})):
                self.assertEqual(self.request(tool, **inputs)["behavior"], "allow")

        self.assertEqual(self.scans(search), 1)
        self.assertEqual(self.scans(search), 0)
        with patch.object(claude_work.time, "monotonic", return_value=claude_work.time.monotonic() + claude_work._RECHECK + 1):
            self.assertEqual(self.scans(search), 1)
        self.session.checked.clear()  # a check of one part says nothing about the rest
        self.request("Grep", pattern="x", path="src")
        self.assertEqual(self.scans(lambda: self.request("Glob", pattern="*")), 1)

    def test_a_command_ends_the_trust_in_an_earlier_check(self):
        look = lambda: self.request("Glob", pattern="*")["behavior"]
        self.assertEqual(look(), "allow")
        self.assertEqual(self.request("Bash", command="node x.js")["behavior"], "ask")  # refused: nothing ran
        self.assertEqual(self.scans(look), 0)
        self.session.send.reset_mock()
        self.session.permission("cmd", {"subtype": "can_use_tool", "tool_name": "Bash", "tool_use_id": "t1", "input": {"command": "node x.js"}})
        self.session.respond(self.run_info.record.call_args.kwargs["approval_id"], True)
        self.assertEqual([self.scans(look), self.scans(look)], [1, 1])  # still running: always again
        (self.root / ".env").touch()  # what the command left behind
        self.session._command(returned="t1")
        self.assertIn("protected", self.request("Grep", pattern="x")["message"])
        self.assertEqual(look(), "allow")  # names only
        (self.root / ".env").unlink()
        self.session.checked.clear()
        self.assertEqual([self.scans(look), self.scans(look)], [1, 0])
        self.request("Bash", command="python -m unittest")  # allowed without a question, and without an ID here
        self.assertEqual([self.scans(look), self.scans(look)], [1, 1])

    def test_protected_files_stay_closed_while_the_rest_is_worked_on(self):
        for name in (".env.local", ".dev.vars", "data/site.db", "state/v3/x.sqlite"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("SECRET", encoding="utf-8")
        (self.root / "node_modules").mkdir()
        for name in (".env.local", ".ENV.LOCAL", ".dev.vars", "data/site.db", "data/../.env.local", "state/v3/x.sqlite"):
            for tool, more in (("Read", {}), ("Edit", {"new_string": "x"}), ("Write", {"content": "x"}), ):
                self.assertEqual(self.request(tool, file_path=name, **more)["behavior"], "deny", (tool, name))
            self.assertEqual(self.request("Grep", path=name, pattern="S")["behavior"], "deny", name)
        for path in (".", "data", "state"):
            self.assertEqual(self.request("Grep", path=path, pattern="S")["behavior"], "deny", path)
        self.assertIn("instead: src.", self.request("Grep", pattern="S")["message"])
        self.assertEqual(self.request("Grep", path="src", pattern="S")["behavior"], "allow")
        self.assertEqual(self.request("Glob", pattern="**/*")["behavior"], "allow")
        self.assertEqual(self.request("Edit", file_path="src/view.tsx", new_string="x")["behavior"], "allow")
        # Commands: listing goes, one that names a protected file does not, everything else (tests too) waits for the person.
        self.assertEqual(self.request("Bash", command="ls -la")["behavior"], "allow")
        for command in ("cat .env.local", "cat .e*", "cat .d?v.vars", "cat data/*", "type data\\*.db", "cat ./state/*/*"):
            self.assertEqual(self.request("Bash", command=command)["behavior"], "deny", command)
        for command in ("python -m unittest", "node x.js", "cat src/*"):
            self.assertEqual(self.request("Bash", command=command)["behavior"], "ask", command)
        self.session.permission("w", {"subtype": "can_use_tool", "tool_name": "Bash", "input": {"command": "node x.js"}})
        self.assertIn(".dev.vars, .env.local, site.db, x.sqlite", self.run_info.record.call_args.kwargs["detail"])

    def test_a_check_is_not_kept_when_a_command_starts_during_it(self):
        def busy(path, collect, closed):
            self.session._command(started="t2")
            self.session._command(returned="t2")

        with patch.object(claude_work, "snapshot", side_effect=busy):
            self.request("Glob", pattern="*")
        self.assertEqual(self.session.checked, {})

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=10)

    def init_git(self):
        self.env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.git("add", "--", "src/view.tsx")
        (self.root / "src" / "view.tsx").write_bytes(b"changed")

    def test_only_explicit_local_arguments(self):
        self.init_git()
        for command in ("ls", "ls -la", "ls -- src", "ls -l src src/view.tsx",
                        "git status", "git status --short", "git status -sb -- src"):
            with self.subTest(command=command):
                result = self.request("Bash", command=command)
                self.assertEqual(result["behavior"], "allow")
                rewritten = result["updatedInput"]["command"]
                self.assertIn(self.root.as_posix(), rewritten)
                if command.startswith("git"):
                    for flag in ("--no-pager", "--no-optional-locks", "--no-lazy-fetch",
                                 "core.fsmonitor=false", "core.hooksPath=/dev/null", "--ignore-submodules=all"):
                        self.assertIn(flag, rewritten)
        self.assertEqual(self.request("Bash", command="git status -- src missing")["behavior"], "ask")

    def test_git_config_with_external_helpers_or_includes_needs_approval(self):
        self.init_git()
        for key in ("filter.fixture.clean", "filter.fixture.process", "include.path", "core.worktree"):
            with self.subTest(key=key):
                self.git("config", "--local", key, "." if key == "core.worktree" else "unused")
                self.assertEqual(self.request("Bash", command="git status")["behavior"], "ask")
                self.git("config", "--local", "--unset", key)

    def test_git_never_scans_a_parent_repository(self):
        self.init_git()
        self.session.cwd = self.root / "src"
        self.assertEqual(self.request("Bash", command="git status")["behavior"], "ask")

    def test_git_bash_returns_local_output_without_running_helpers(self):
        self.init_git()
        bash = (Path(shutil.which("git")).parents[1] / "bin/bash.exe" if os.name == "nt"
                else Path("/bin/bash"))
        if not bash.is_file():
            self.skipTest("Bash unavailable")
        hooks = self.root / ".git" / "hooks"
        marker = self.root / "helper-ran"
        for name in ("monitor", "post-index-change"):
            helper = hooks / name
            helper.write_bytes(b"#!/bin/sh\nprintf ran > helper-ran\n")
            helper.chmod(0o755)
        self.git("config", "core.fsmonitor", ".git/hooks/monitor")
        self.git("config", "core.hooksPath", ".git/hooks")
        self.env.update(GIT_DIR=str(self.home), GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.fsmonitor",
                        GIT_CONFIG_VALUE_0=".git/hooks/monitor")
        index = self.root / ".git" / "index"
        before = index.read_bytes(), index.stat().st_mtime_ns
        for command in ("ls -l src", "git status --short -- src"):
            result = self.request("Bash", command=command)
            self.assertEqual(result["behavior"], "allow")
            out = subprocess.run([str(bash), "--noprofile", "--norc", "-c", result["updatedInput"]["command"]],
                                 cwd=self.home, env=self.env, capture_output=True, check=True, timeout=10)
            self.assertIn(b"view.tsx", out.stdout)
            self.assertFalse(marker.exists())
        self.assertEqual((index.read_bytes(), index.stat().st_mtime_ns), before)
