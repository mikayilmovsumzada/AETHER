"""Codex direct mode. Only AETHER tools are exposed to the model."""

import json
import os
from contextlib import ExitStack
from uuid import uuid4

from .direct import Direct, command_allowed, local_command, target
from .errors import AetherError
from .read_cli import WINDOWS_TEXT, redact
from .write_cli import arguments as server_arguments


def arguments(executable):
    return [*server_arguments(executable), "-c", "project_root_markers=[]"]


def _spec(name, description, **properties):
    return {"type": "function", "name": name, "description": description, "inputSchema": {
        "type": "object", "properties": properties, "required": list(properties),
        "additionalProperties": False,
    }}


_STRING = {"type": "string"}
_TOOLS = [
    _spec("list_folder", "List local entries. Use . for the selected folder.", path=_STRING),
    _spec("read_text", "Read a UTF-8 file in the selected folder.", path=_STRING),
    _spec("write_text", "Create or update local UTF-8 text, including parent folders.",
          path=_STRING, text=_STRING),
    _spec("delete_file", "Ask the user to delete a file.", path=_STRING),
    _spec("run_command", "Run an argument list in the selected folder. Set network only if needed.",
          argv={"type": "array", "items": _STRING}, network={"type": "boolean"}),
]


def _file(root, name, args):
    from files.operations import _formatted, _publish
    from files.service import _closed, _open_checked

    path = target(root, args["path"])
    relative = path.relative_to(root)
    if name != "list_folder" and not relative.parts:
        raise ValueError
    with ExitStack() as stack:
        current = root
        parent, _ = _open_checked(stack, current, mutation=True)
        for part in relative.parts[:-1]:
            current /= part
            if name == "write_text":
                current.mkdir(exist_ok=True)
            parent, _ = _open_checked(stack, current, parent, mutation=True)
        if name == "list_folder":
            if path != root:
                _open_checked(stack, path, parent)
            names = [p.name for p in path.iterdir() if not _closed((*relative.parts, p.name))]
            return json.dumps(sorted(names), ensure_ascii=False)
        if name == "delete_file":
            path.unlink()
            return "Deleted"
        exists = path.exists()
        if exists:
            with ExitStack() as reader:
                fd, info = _open_checked(reader, path, parent)
                if info.st_size > 1_000_000:
                    raise ValueError
                with open(fd, "rb", closefd=False) as stream:
                    original = stream.read(1_000_001)
                if len(original) > 1_000_000 or b"\0" in original:
                    raise ValueError
        if name == "read_text" and exists:
            return original.decode("utf-8-sig")
        if name != "write_text":
            raise ValueError
        value = args["text"]
        if not isinstance(value, str) or "\0" in value or redact(value) != value:
            raise ValueError
        payload = _formatted(value, original) if exists else value.encode("utf-8")
        _publish(path, payload, os.replace if exists else None)
        return "Saved"


class CodexWork(Direct):
    def __init__(self, run, lock):
        super().__init__(run, lock)
        self.commands = {}

    def result(self, rid, success, text):
        self.send({"id": rid, "result": {"success": success, "contentItems": [
            {"type": "inputText", "text": redact(text)[:200_000]},
        ]}})

    def command_result(self, message):
        rid = self.commands.pop(message["id"], None)
        if rid is None:
            return False
        result = message.get("result", {})
        code = result.get("exitCode")
        self.result(rid, code == 0, f"Exit: {code}\n{result.get('stdout', '')}\n{result.get('stderr', '')}")
        return True

    def command(self, rid, args):
        argv, network = args["argv"], args["network"]
        if (not isinstance(argv, list) or not argv or type(network) is not bool
                or not all(isinstance(arg, str) and "\0" not in arg for arg in argv)
                or not command_allowed(" ".join(argv))):
            raise ValueError

        def dispatch(allow):
            if not allow:
                return self.result(rid, False, "Denied by user")
            key = uuid4().hex
            self.commands[key] = rid
            self.send({"id": key, "method": "command/exec", "params": {
                "cwd": str(self.cwd), "command": argv, "sandboxPolicy": {
                    "type": "workspaceWrite", "networkAccess": network, "writableRoots": [],
                    "excludeSlashTmp": True, "excludeTmpdirEnvVar": True,
                },
            }})

        self.tool("command_execution", "İş qovluğunda əmr")
        if not network and local_command(self.cwd, tuple(argv)):
            return dispatch(True)
        detail = json.dumps(argv, ensure_ascii=False)
        if network:
            detail = "Şəbəkə icazəsi tələb olunur.\n" + detail
        self.confirm(rid, "command", detail, dispatch)

    def request(self, method, params, request_id):
        if method != "item/tool/call":
            self.send({"id": request_id, "error": {"code": -32601, "message": "Unsupported request"}})
            return
        name, args = params.get("tool"), params.get("arguments")

        def perform(allow):
            if not allow:
                return self.result(request_id, False, "Denied by user")
            try:
                result = _file(self.cwd, name, args)
            except (AetherError, OSError, ValueError, TypeError, KeyError, RuntimeError):
                return self.result(request_id, False, "File operation refused or unavailable")
            self.result(request_id, True, result)

        try:
            if (not self.turn_id or params.get("turnId") != self.turn_id
                    or params.get("threadId") != self.thread_id or not isinstance(args, dict)
                    or name not in [tool["name"] for tool in _TOOLS]):
                raise ValueError
            if name == "run_command":
                return self.command(request_id, args)
            path = target(self.cwd, args["path"])
            label = path.relative_to(self.cwd).as_posix()
            if name == "delete_file" or (name == "write_text" and not args["text"].strip() and path.exists()):
                return self.confirm(request_id, "file", f"{name}: {label}", perform)
            self.tool(name, "Fayl əməliyyatı", path=label)
        except (AetherError, OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError):
            return self.result(request_id, False, "Invalid or protected target")
        perform(True)

    def execute(self, prompt):
        self.send({"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "aether", "version": "1"}, "capabilities": {"experimentalApi": True}}})
        self.receive(1)
        self.send({"method": "initialized"})
        self.send({"id": 2, "method": "thread/start", "params": {
            "cwd": str(self.cwd), "ephemeral": True, "model": self.run.info["model"],
            "sandbox": "workspace-write", "approvalPolicy": "on-request", "approvalsReviewer": "user",
            "isolatedDynamicTools": True, "environments": [], "selectedCapabilityRoots": [],
            "baseInstructions": "You are a local project assistant. Use only the provided AETHER tools.",
            "developerInstructions": "Use paths relative to the selected directory. Respect denials. "
                                     "Never access secrets or make payments. " + WINDOWS_TEXT,
            "dynamicTools": _TOOLS,
        }})
        t = self.receive(2)
        policy = t["sandbox"]
        if (t.get("isolatedDynamicTools") is not True or t["approvalPolicy"] != "on-request"
                or t["approvalsReviewer"] != "user" or t["model"] != self.run.info["model"]
                or os.path.normcase(t["cwd"]) != os.path.normcase(str(self.cwd))
                or policy["type"] not in ("readOnly", "workspaceWrite")
                or policy.get("networkAccess") is not False or policy.get("writableRoots")):
            raise AetherError("unsafe_session", "Codex tələb olunan giriş qaydalarını qəbul etmədi.")
        self.thread_id = t["thread"]["id"]
        params = {"threadId": self.thread_id, "input": [{"type": "text", "text": prompt}]}
        if self.run.info["effort"]:
            params["effort"] = self.run.info["effort"]
        self.send({"id": 3, "method": "turn/start", "params": params})
        self.turn_id = self.receive(3)["turn"]["id"]
        return self.receive()["status"] == "completed" and not self.commands
