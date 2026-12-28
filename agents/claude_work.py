"""Claude Code stream-json with a local permission host.

Every tool call is asked here first, so protected files (.env, keys, databases) may lie in the folder: they cannot be read,
searched or changed, a folder that holds one is not searched as a whole, and any command there waits for the user.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path
from threading import Lock

from . import read_cli
from .direct import Direct, command_allowed, local_command, names_closed, snapshot, target
from .errors import AetherError

_TOOLS = ("Read", "Grep", "Glob", "Write", "Edit", "Bash")
_LS = {"-a", "-A", "-l", "-la", "-al", "-lh", "-lah", "-1"}
_STATUS = {"-s", "-sb", "--short", "--branch", "--porcelain", "--porcelain=v1"}
_RECHECK = 60  # seconds a clean folder check is trusted while no command runs


def _relative_glob(pattern):
    """Validate the file selector, independent of Grep's search expression."""
    if not command_allowed(pattern) or re.search(r"[:\x00-\x1f]", pattern) or ".." in pattern:
        return False
    # Allow ordinary extension choices, but not alternatives that introduce path syntax.
    pattern = re.sub(r"\{[\w*?-][\w*?.-]*(?:,[\w*?-][\w*?.-]*)+\}", "*", pattern.replace("\\", "/"))
    if "{" in pattern or "}" in pattern:
        return False
    return all(not word.lstrip("!").startswith(("/", "~"))
               for word in re.split(r"[\s,|()]+", pattern))


def _git_status(root, options, paths):
    """Keep Git in a standalone repository and ignore settings outside it."""
    from files.service import _unsafe

    git = shutil.which("git")
    if not git:
        return None
    binary = Path(git).resolve(strict=True)
    if os.name == "nt" and binary.parent.name == "cmd":
        # Invoke the Git for Windows binary directly, not its launcher.
        binary = binary.parents[1] / "mingw64" / "bin" / "git.exe"
    binary = binary.resolve(strict=True)
    if not binary.is_file() or binary.is_relative_to(root):
        return None
    metadata = root / ".git"
    config = metadata / "config"
    indirect = ("commondir", "config.worktree", "objects/info/alternates", "objects/info/http-alternates")
    if (not metadata.is_dir() or _unsafe(metadata.lstat()) or not config.is_file()
            or _unsafe(config.lstat()) or any(os.path.lexists(metadata / name) for name in indirect)):
        return None

    # No global/system settings, inherited GIT_* overrides or shell-provided pager.
    env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_ATTR_NOSYSTEM": "1",
           "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ["SystemRoot"]
    prefix = [binary.as_posix(), "--no-pager", "--no-optional-locks", "--no-lazy-fetch",
              "--literal-pathspecs", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
              "-c", "submodule.recurse=false", "-c", "status.submoduleSummary=false"]
    # Filters can execute programs even during status. Check names only, without following includes.
    check = subprocess.run(
        [*prefix, "config", "--file", str(config), "--no-includes", "--name-only", "--get-regexp",
         r"^(filter|include|includeif|extensions|diff)\.|^core\.(worktree|attributesfile|excludesfile)$"],
        env=env, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=3, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if check.returncode != 1:  # Only "no matches" is safe.
        return None
    return shlex.join(["/usr/bin/env", "-i", *(f"{k}={v}" for k, v in env.items()), *prefix,
                       "-C", root.as_posix(), "--git-dir=.git", "--work-tree=.", "status",
                       "--ignore-submodules=all", *options, "--", *paths])


def _readonly(root, command, scan=lambda path: snapshot(path, collect=False, closed=[])):
    """Accept literal words only. Rebuild the approved command against the run's original cwd."""
    if not re.fullmatch(r"[\w./=-]+(?: [\w./=-]+)*", command):
        return None
    words = command.split(" ")
    if words[0] == "ls":
        allowed, args = _LS, words[1:]
    elif words[:2] == ["git", "status"]:
        allowed, args = _STATUS, words[2:]
    else:
        return None
    options, paths = [], []
    parsing_options = True
    try:
        for word in args:
            if parsing_options and word == "--":
                parsing_options = False
            elif parsing_options and word in allowed:
                options.append(word)
            else:
                if word.startswith(("-", "/")) or "=" in word:
                    return None
                parsing_options = False
                path = target(root, word)
                if not path.exists():
                    return None
                paths.append(path.relative_to(root).as_posix())
        scan(root)
        if words[0] == "ls":
            operands = [(root / name).as_posix() for name in paths or ["."]]
            return shlex.join(["/usr/bin/ls", *options, "--", *operands])
        return _git_status(root, options, paths)
    except (AetherError, OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return None


def arguments(executable, model, effort):
    args = [
        executable, "--print", "--verbose", "--input-format", "stream-json",
        "--output-format", "stream-json", "--permission-prompt-tool", "stdio",
        "--permission-mode", "manual", "--setting-sources", "", "--no-session-persistence",
        "--safe-mode", "--restricted", "--strict-mcp-config", "--disallowedTools", "mcp__*",
        "--tools", ",".join(_TOOLS), "--settings", json.dumps({"permissions": {"ask": _TOOLS}}),
        "--model", model,
    ]
    if effort:
        args.extend(["--effort", effort])
    return args


class ClaudeWork(Direct):
    keeps_out = True

    def __init__(self, run, lock):
        super().__init__(run, lock)
        self.checked = {}  # folder: when its check began, and the protected names found in it
        self.commands = set()  # allowed commands that have not returned yet
        self.version = 0  # changes whenever an earlier check stops being valid
        self.scan_lock = Lock()

    def _scan(self, path):
        """Refuse links below a folder and give the protected names there, relative to the work folder. File tools
        cannot create either, so an answer is kept until a command is allowed or returns, or it becomes old."""
        began = time.monotonic()
        with self.scan_lock:
            for done, (when, names) in self.checked.items():
                if began - when < _RECHECK and path.is_relative_to(done):
                    return [name for name in names if (self.cwd / name).is_relative_to(path)]
            version = self.version
        found = []
        snapshot(path, collect=False, closed=found)
        found = [(path / name).relative_to(self.cwd).as_posix() for name in found]
        with self.scan_lock:
            if version == self.version and not self.commands:
                self.checked[path] = (began, found)
        return found

    def _elsewhere(self, path, closed):
        """What to search instead of a folder that holds protected files."""
        base = path.relative_to(self.cwd).as_posix().removeprefix(".")
        inside = [name[len(base) + 1 if base else 0:].split("/")[0] for name in closed]
        with os.scandir(path) as entries:
            clean = sorted(e.name for e in entries if e.is_dir(follow_symlinks=False) and e.name not in (*inside, ".git", "node_modules"))
        return ("This folder contains protected files, so it is not searched as a whole. "
                + (f"Search these inside it instead: {', '.join(clean[:30])}. " if clean else "") + "A single file can also be searched.")

    def _command(self, started=None, returned=None):
        with self.scan_lock:
            if started is not None:
                self.commands.add(started)
            elif returned in self.commands:
                self.commands.remove(returned)
            else:
                return
            self.version += 1
            self.checked.clear()

    def permission(self, request_id, request):
        name = request.get("tool_name")
        inputs = request.get("input")

        def respond(allow, why="Permission denied. Do not retry this action."):
            result = ({"behavior": "allow", "updatedInput": inputs} if allow else
                      {"behavior": "deny", "message": why})
            self.send({"type": "control_response", "response": {
                "subtype": "success", "request_id": request_id, "response": result,
            }})

        if (request.get("subtype") != "can_use_tool" or name not in _TOOLS
                or not isinstance(inputs, dict)):
            return respond(False)
        if name == "Bash":
            command = inputs.get("command")
            if not command_allowed(command) or inputs.get("run_in_background"):
                return respond(False)

            def run(allow):
                if allow:  # Without an ID its end is never seen, so every later search checks again.
                    self._command(started=str(request.get("tool_use_id")))
                respond(allow)

            self.tool(name, "İş qovluğunda əmr")
            if inputs.keys() <= {"command", "description", "timeout", "run_in_background"}:
                safe = _readonly(self.cwd, command, self._scan)
                if safe:
                    inputs = {**inputs, "command": safe}
                    return respond(True)
            try:
                closed, sure = self._scan(self.cwd), True
            except (AetherError, OSError, ValueError, RuntimeError):
                closed, sure = [], False  # A link or a folder that cannot be looked into: nothing runs without a question.
            if names_closed(command, closed):
                return respond(False)
            if sure and not closed and local_command(self.cwd, tuple(command.split(" "))):
                return run(True)
            # Whatever runs here can open every file of the folder, tests too. Only the person can judge that.
            keys = sorted({name.rsplit("/", 1)[-1] for name in closed if "node_modules/" not in name})
            warning = (f"DİQQƏT: qovluqda bağlı fayllar var ({', '.join(keys[:4])}{' və s.' if len(keys) > 4 else ''}). "
                       "Bu əmr onları oxuya bilər.\n") if closed else ""
            return self.confirm(request_id, "command",
                                f"{warning}Əmr sistemdə işləyəcək, şəbəkəyə və başqa qovluqlara çıxa bilər.\n{command}",
                                run)

        if name == "Glob" and not _relative_glob(inputs.get("pattern")):
            return respond(False)
        if name == "Grep" and "glob" in inputs and not _relative_glob(inputs["glob"]):
            return respond(False)
        raw = inputs.get("path", ".") if name in ("Glob", "Grep") else inputs.get("file_path")
        try:
            path = target(self.cwd, raw)
            if name in ("Glob", "Grep"):
                if path.is_dir():
                    # Recheck links introduced after the launch scan, including below wildcards.
                    closed = self._scan(path)
                    if closed and name == "Grep":
                        return respond(False, self._elsewhere(path, closed))
                elif name == "Glob" or not path.is_file():
                    return respond(False)
                # A prior approved shell command may have changed Claude's working directory.
                inputs = {**inputs, "path": str(path)}
        except (AetherError, OSError, ValueError, RuntimeError):
            return respond(False)
        if name in ("Write", "Edit"):
            value = inputs.get("content" if name == "Write" else "new_string")
            if path == self.cwd or not isinstance(value, str) or read_cli.redact(value) != value:
                return respond(False)
            if not value.strip() and path.exists():
                return self.confirm(request_id, "file", f"Məzmun silinəcək: {path.relative_to(self.cwd)}", respond)
        respond(True)

    def execute(self, prompt):
        self.send({"type": "control_request", "request_id": "init",
                   "request": {"subtype": "initialize", "hooks": {}}})
        ready = has_text = False
        for line in self.run.process.stdout:
            msg = json.loads(line)
            kind = msg.get("type")
            if not ready:
                if kind != "control_response":
                    continue
                response = msg["response"]
                if response["request_id"] != "init" or response["subtype"] != "success":
                    return False
                ready = True
                self.send({"type": "user", "message": {"role": "user", "content": prompt},
                           "parent_tool_use_id": None, "session_id": ""})
            elif kind == "control_request":
                self.permission(msg["request_id"], msg["request"])
            elif kind == "control_cancel_request":
                with self.lock:
                    self.pending = {k: v for k, v in self.pending.items() if v != msg["request_id"]}
            else:
                content = msg.get("message", {}).get("content") if kind == "user" else None
                for item in content if isinstance(content, list) else ():
                    if isinstance(item, dict) and item.get("type") == "tool_result":
                        self._command(returned=str(item.get("tool_use_id")))
                for event, fields in read_cli.parse("claude", msg, has_text, self.cwd):
                    if event == "result":
                        self.usage = fields["usage"]
                        return fields["ok"]
                    has_text |= event == "text"
                    with self.lock:
                        if not self.run.stopping:
                            self.run.record(event, **fields)
        return False
