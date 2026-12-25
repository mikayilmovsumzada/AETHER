"""One Codex app-server connection per isolated write run."""

import json
import os
from pathlib import Path
from threading import Event, Lock
from uuid import uuid4

from .errors import AetherError
from .read_cli import WINDOWS_TEXT, redact
from .worktree import _check_path


def arguments(executable):
    args = [executable, "app-server", "--stdio"]
    for feature in ("hooks", "plugins", "apps", "browser_use", "computer_use",
                    "multi_agent", "multi_agent_v2", "shell_snapshot", "memories", "goals"):
        args.extend(["--disable", feature])
    for setting in (
        'shell_environment_policy.inherit="core"',
        "shell_environment_policy.ignore_default_excludes=false",
        "allow_login_shell=false", 'web_search="disabled"', "mcp_servers={}",
        "sandbox_workspace_write.network_access=false",
        "sandbox_workspace_write.exclude_slash_tmp=true",
        "sandbox_workspace_write.exclude_tmpdir_env_var=true",
    ):
        args.extend(["-c", setting])
    if os.name == "nt":
        args.extend(["-c", "features.prefer_mxc=true", "-c", 'windows.sandbox="unelevated"',
                     "-c", f"developer_instructions={json.dumps(WINDOWS_TEXT)}"])
    return args


class Session:
    def __init__(self, run, lock, work):
        self.run = run
        self.lock = lock
        self.work = work
        self.output_lock = Lock()
        self.pending = {}
        self.final_answer = Event()
        self.applying = False
        self.thread_id = None
        self.turn_id = None
        self.items = {}
        self.usage = None

    def send(self, message):
        data = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
        with self.output_lock:
            stream = self.run.process.stdin
            stream.write(data)
            stream.flush()

    def ask(self, request_id, action, detail):
        with self.lock:
            if self.run.stopping or request_id in self.pending.values():
                raise ValueError
            approval_id = uuid4().hex
            self.pending[approval_id] = request_id
            self.run.record("approval", approval_id=approval_id, action=action, detail=detail)

    def respond(self, approval_id, allow):
        with self.lock:
            if self.run.stopping or approval_id not in self.pending:
                raise AetherError("unknown_approval", "Bu təsdiq sorğusu artıq aktiv deyil.")
            request_id = self.pending.pop(approval_id)
            if request_id is None:
                self.applying = allow
                self.final_answer.set()
                return
        try:
            self.reply(request_id, allow)
        except (OSError, ValueError):
            raise AetherError("approval_failed", "Cavab agentə çatmadı.") from None

    def reply(self, request_id, allow):
        self.send({"id": request_id, "result": {"decision": "accept" if allow else "decline"}})

    def cancel(self):
        # Called with the run lock held.
        self.pending.clear()
        self.final_answer.set()

    def review(self):
        changes, patch = self.work.review()
        if not changes:
            return
        with self.lock:
            for path, change in changes.items():
                self.run.record("file", path=path, change=change)
        self.ask(None, "apply", patch.decode("utf-8"))
        self.final_answer.wait()
        if self.applying:
            self.work.apply(changes, patch)

    def request(self, method, params, request_id):
        if type(request_id) not in (str, int):
            raise ValueError
        if method == "item/permissions/requestApproval":
            self.send({"id": request_id, "result": {"permissions": {}}})
            return
        if method not in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"):
            self.send({"id": request_id, "error": {"code": -32601, "message": "Unsupported request"}})
            return
        if self.turn_id and params.get("threadId") == self.thread_id and params.get("turnId") == self.turn_id:
            if method == "item/commandExecution/requestApproval":
                command = params.get("command")
                cwd = params.get("cwd") or str(self.work.cwd)
                if (params.get("kind", "command") == "command"
                        and params.get("networkApprovalContext") is None and not params.get("additionalPermissions")
                        and isinstance(command, str) and command.strip() and redact(command) == command
                        and redact(cwd) == cwd and Path(cwd).resolve().is_relative_to(self.work.cwd)):
                    detail = f"Əmr sandbox xaricində işləyə bilər.\n{cwd}\n{command}"
                    self.ask(request_id, "command", detail)
                    return
            else:
                changes = self.items.get(params.get("itemId"))
                if changes and not params.get("grantRoot"):
                    detail = self.file_detail(changes)
                    if detail:
                        self.ask(request_id, "file", detail)
                        return
        self.send({"id": request_id, "result": {"decision": "decline"}})

    def file_detail(self, changes):
        lines = []
        for change in changes:
            kind = change["kind"]["type"]
            if kind not in ("add", "update", "delete") or change["kind"].get("move_path"):
                return None
            try:
                path = (self.work.cwd / change["path"]).relative_to(self.work.cwd)
                _check_path(self.work.cwd, path.as_posix())
            except (AetherError, ValueError):
                return None
            lines.append(f"{kind} {path}\n{change['diff']}")
        detail = "\n".join(lines)
        if len(detail) <= 200_000 and redact(detail) == detail:
            return detail

    def notify(self, method, params):
        if not self.thread_id or not isinstance(params, dict) or params.get("threadId") != self.thread_id:
            return
        if method == "serverRequest/resolved":
            with self.lock:
                self.pending = {key: value for key, value in self.pending.items()
                                if value != params["requestId"]}
            return
        if not self.turn_id or params.get("turnId") != self.turn_id:
            return
        if method == "thread/tokenUsage/updated":
            total = params["tokenUsage"]["total"]
            self.usage = {name: total[key] for key, name in (
                ("inputTokens", "input_tokens"), ("outputTokens", "output_tokens"),
                ("cachedInputTokens", "cached_input_tokens"),
            ) if type(total.get(key)) is int and total[key] >= 0}
        if method not in ("item/started", "item/completed"):
            return
        item = params["item"]
        kind = item["type"]
        if kind == "fileChange":
            if method == "item/started":
                self.items[item["id"]] = item["changes"]
            else:
                self.items.pop(item["id"], None)
        with self.lock:
            if self.run.stopping:
                return
            if method == "item/completed" and kind == "agentMessage" and item.get("text"):
                self.run.record("text", text=redact(item["text"]))
            elif method == "item/started" and kind == "commandExecution":
                self.run.record("tool", name="command_execution", summary="İş nüsxəsində əmr")

    def command_result(self, message):
        return False

    def receive(self, expected_id=None):
        for line in self.run.process.stdout:
            message = json.loads(line)
            method = message.get("method")
            params = message.get("params", {})
            if "id" in message and method:
                self.request(method, params, message["id"])
            elif "id" in message:
                if self.command_result(message):
                    continue
                if expected_id is None or message["id"] != expected_id or "error" in message:
                    raise ValueError
                return message["result"]
            elif (method == "turn/completed" and self.turn_id
                  and params["threadId"] == self.thread_id and params["turn"]["id"] == self.turn_id):
                return params["turn"]
            else:
                self.notify(method, params)
        raise EOFError

    def execute(self, prompt):
        self.send({"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "aether", "title": "AETHER", "version": "1"},
        }})
        self.receive(1)
        self.send({"method": "initialized"})
        cwd = str(self.work.cwd)
        self.send({"id": 2, "method": "thread/start", "params": {
            "cwd": cwd, "model": self.run.info["model"], "ephemeral": True,
            "approvalPolicy": "on-request", "approvalsReviewer": "user", "sandbox": "workspace-write",
        }})
        thread = self.receive(2)
        sandbox = thread["sandbox"]
        if (thread["approvalPolicy"] != "on-request" or thread["approvalsReviewer"] != "user"
                or thread["model"] != self.run.info["model"]
                or Path(thread["cwd"]).resolve() != self.work.cwd or sandbox["type"] != "workspaceWrite"
                or sandbox.get("networkAccess") or sandbox.get("writableRoots")):
            raise AetherError("unsafe_session", "Agent tələb olunan təsdiq və giriş qaydalarını qəbul etmədi.")
        self.thread_id = thread["thread"]["id"]
        params = {
            "threadId": self.thread_id,
            "input": [{"type": "text", "text": prompt}],
            "sandboxPolicy": {"type": "workspaceWrite", "networkAccess": False,
                              "writableRoots": [], "excludeSlashTmp": True, "excludeTmpdirEnvVar": True},
        }
        if self.run.info["effort"]:
            params["effort"] = self.run.info["effort"]
        self.send({"id": 3, "method": "turn/start", "params": params})
        self.turn_id = self.receive(3)["turn"]["id"]
        turn = self.receive()
        return turn["status"] == "completed"
