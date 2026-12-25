"""Claude Code stream-json with a local permission host."""

import json

from . import read_cli
from .direct import Direct, command_allowed, local_command, target
from .errors import AetherError

_TOOLS = ("Read", "Grep", "Glob", "Write", "Edit", "Bash")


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
    def permission(self, request_id, request):
        name = request.get("tool_name")
        inputs = request.get("input")

        def respond(allow):
            result = ({"behavior": "allow", "updatedInput": inputs} if allow else
                      {"behavior": "deny", "message": "Permission denied. Do not retry this action."})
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
            self.tool(name, "İş qovluğunda əmr")
            if local_command(self.cwd, tuple(command.split(" "))):
                return respond(True)
            return self.confirm(request_id, "command",
                                f"Əmr sistemdə işləyəcək, şəbəkəyə və başqa qovluqlara çıxa bilər.\n{command}",
                                respond)

        raw = inputs.get("path", ".") if name in ("Glob", "Grep") else inputs.get("file_path")
        try:
            path = target(self.cwd, raw)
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
                for event, fields in read_cli.parse("claude", msg, has_text, self.cwd):
                    if event == "result":
                        self.usage = fields["usage"]
                        return fields["ok"]
                    has_text |= event == "text"
                    with self.lock:
                        if not self.run.stopping:
                            self.run.record(event, **fields)
        return False
