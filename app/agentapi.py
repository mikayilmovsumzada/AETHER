"""The agent panel's side of the server: what can be run, running it, and the journal of every run.

The agents themselves live in `agents/` (Codex's part); this file only calls its interface (docs/INTERFACE.md).
"""
import json
import re
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import build

SECRET = re.compile(
    r"(?i)(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|eyJ)[\w.-]{8,}"
    r"|(?<![a-z])(?:password|passwd|secret|token|api[_ -]?key|şifrə|parol)\s*[:=]\s*\S+"
)
LISTED = 200  # runs shown in the journal at once; the sums cover all of them
MODES = ("read", "write")  # write: in a copy of its own, and every step out of it waits for the person


class Refused(Exception):
    """Something to tell the person, in their words."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def title(prompt):
    """One short line for lists and the journal, with anything that looks like a secret left out."""
    first = next((line.strip() for line in prompt.splitlines() if line.strip()), "")
    first = SECRET.sub("[gizlədildi]", first)
    return first if len(first) <= 90 else first[:89] + "…"


def about(event, files):
    """What was decided on, for the journal: file names or the command, never the contents of a change."""
    detail = event.get("detail", "")
    if event.get("action") == "command":
        lines = detail.splitlines()[2:] or detail.splitlines()  # after the warning and the folder
        return SECRET.sub("[gizlədildi]", " ".join(lines))[:200]
    if event.get("action") == "apply":
        names = files
    else:
        names = re.findall(r"^(?:add|update|delete) (.+)$", detail, re.M)
    return ", ".join(names[:20]) + (f" və daha {len(names) - 20} fayl" if len(names) > 20 else "")


def uncommitted():
    """How many changes an agent's copy will not have, because it starts from the last commit. None: no Git here."""
    try:
        done = subprocess.run(["git", "--no-optional-locks", "status", "--porcelain", "-z", "--no-renames"], cwd=build.ROOT, timeout=10,
                              capture_output=True, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return None if done.returncode else done.stdout.count(b"\0")


def tokens(usage):
    """The same three numbers for every agent: new text in, text read again from the cache, and text out.

    Codex counts the cached part inside its input, Claude beside it. None: the agent did not say (a stopped run).
    """
    if not isinstance(usage, dict):
        return None
    n = {key: value for key, value in usage.items() if type(value) is int and value >= 0}
    if not n:
        return None
    inside = n.get("cached_input_tokens", 0)
    return {
        "new": max(0, n.get("input_tokens", 0) - inside) + n.get("cache_creation_input_tokens", 0),
        "cached": inside + n.get("cache_read_input_tokens", 0),
        "out": n.get("output_tokens", 0),
    }


def load_agents():
    import agents
    return agents


class Agents:
    def __init__(self, journal, module=None):
        self.journal = Path(journal)
        self.lock = threading.Lock()
        self.notes = {}  # run_id -> {"title", "folder", "mode"}: what the agents package does not keep
        self.waiting = {}  # run_id -> approvals nobody has answered yet
        self.decided = {}  # approval_id -> True or False
        self.module, self.broken = module, ""
        if module is None:
            try:
                self.module = load_agents()
            except Exception as e:  # half-written or missing agents must not stop the map
                self.broken = f"Agent modulu yüklənmədi ({type(e).__name__}). AETHER-i yenidən açın."

    def agents(self):
        if self.module is None:
            raise Refused("unavailable", self.broken)
        return self.module

    def call(self, name, *args, **kwargs):
        try:
            return getattr(self.agents(), name)(*args, **kwargs)
        except Refused:
            raise
        except Exception as e:
            message = getattr(e, "message", None)
            if message is None:  # not one of the interface's own errors: say so without its contents
                raise Refused("failed", f"Agent modulunda xəta: {type(e).__name__}.") from None
            raise Refused(getattr(e, "code", "failed"), message) from None

    # ---------- where an agent may be started ----------
    def folders(self):
        """The mapped folder and the folders directly in it. Nothing else can be picked."""
        found = [{"path": "", "name": f"{build.ROOT.name} (hamısı)"}]
        for p in sorted(build.ROOT.iterdir(), key=lambda p: p.name.lower()):
            try:
                ok = p.is_dir() and not p.name.startswith(".") and not build.skip(p.name) and p != build.DATA \
                    and p.resolve().is_relative_to(build.ROOT)  # a link may lead out
            except OSError:
                continue
            if ok:
                found.append({"path": p.name, "name": p.name})
        return found

    def info(self):
        out = {"providers": [], "folders": self.folders(), "uncommitted": uncommitted(), "error": ""}
        try:
            out["providers"] = self.call("providers")
        except Refused as e:
            out["error"] = e.message
        return out

    # ---------- runs ----------
    def start(self, body):
        text = {key: body.get(key) for key in ("provider", "model", "effort", "prompt", "folder")}
        if not all(isinstance(value, str) for value in text.values()):
            raise Refused("bad_request", "Sorğu natamamdır.")
        if not text["prompt"].strip():
            raise Refused("invalid_prompt", "Tapşırıq boş ola bilməz.")
        mode = body.get("mode", "read")
        if mode not in MODES:
            raise Refused("unsupported_mode", "Belə rejim yoxdur.")
        if text["folder"] not in {f["path"] for f in self.folders()}:
            raise Refused("invalid_cwd", "Bu qovluqda agent işə salınmır.")
        run_id = self.call("start", text["provider"], text["model"], text["effort"], text["prompt"],
                           str(build.ROOT / text["folder"]), mode=mode)
        note = {"title": title(text["prompt"]), "folder": text["folder"] or build.ROOT.name, "mode": mode}
        self.notes[run_id] = note
        self.write("start", run_id, provider=text["provider"], model=text["model"], effort=text["effort"], **note)
        threading.Thread(target=self.follow, args=(run_id,), daemon=True).start()
        return {"run_id": run_id}

    def follow(self, run_id):
        """Waits for the end of a run so that the journal gets it even when no page is looking."""
        seen, tools = 0, {}
        while True:
            try:
                new = self.call("events", run_id, after=seen)
            except Refused:
                return
            for event in new:
                seen = event["seq"]
                if event["type"] == "tool":  # how often it looked at something, not what it saw
                    name = str(event.get("name"))[:40]
                    tools[name] = tools.get(name, 0) + 1
                if event["type"] == "approval":
                    with self.lock:
                        if event["approval_id"] not in self.decided:
                            self.waiting.setdefault(run_id, set()).add(event["approval_id"])
                if event["type"] == "finished":
                    self.waiting.pop(run_id, None)
                    return self.write("finish", run_id, status=event.get("status"), usage=event.get("usage"), tools=tools)
            time.sleep(0.4)

    def events(self, run_id, after):
        found = self.call("events", run_id, after=after)
        for event in found:
            if event["type"] == "approval":
                event["allowed"] = self.decided.get(event["approval_id"])
        return {"events": found}

    def approve(self, body):
        """The person's answer to one request. Only a request that is really there can be answered, and only once."""
        run_id, approval_id, allow = body.get("run_id"), body.get("approval_id"), body.get("allow")
        if type(allow) is not bool:
            raise Refused("bad_request", "Sorğu natamamdır.")
        log = self.call("events", run_id, after=0)
        asked = next((e for e in log if e["type"] == "approval" and e["approval_id"] == approval_id), None)
        if asked is None:
            raise Refused("unknown_approval", "Belə təsdiq sorğusu yoxdur.")
        try:
            self.call("approve", run_id, approval_id, allow)
        finally:  # refused means that it is no longer open
            with self.lock:
                self.waiting.get(run_id, set()).discard(approval_id)
                self.decided.setdefault(approval_id, None)
        self.decided[approval_id] = allow
        self.write("allow" if allow else "decline", run_id, action=asked.get("action"), what=about(asked, [e["path"] for e in log if e["type"] == "file"]))
        return {}

    def stop(self, run_id):
        self.call("stop", run_id)
        self.write("stop", run_id)
        return {}

    def stop_all(self):
        if self.module is not None:
            for run in self.module.runs():
                if run["finished"] is None:
                    try:
                        self.call("stop", run["run_id"])
                    except Refused:  # an accepted change is being written right now: it ends by itself
                        pass

    def runs(self):
        """This session's runs, newest first, then earlier ones as the journal remembers them."""
        live = []
        if self.module is not None:
            live = [{**run, **self.notes.get(run["run_id"], {}), "old": False,
                     "waiting": len(self.waiting.get(run["run_id"], ()))} for run in self.call("runs")]
        have = {run["run_id"] for run in live}
        past = {}
        for line in self.read():
            run_id = line.get("run_id")
            if run_id in have:
                continue
            if line.get("event") == "start":
                past[run_id] = {"run_id": run_id, "started": line.get("ts"), "status": "unknown", "old": True,
                                **{k: line.get(k) for k in ("provider", "model", "effort", "title", "folder")}}
            elif line.get("event") == "finish" and run_id in past:
                past[run_id]["status"] = line.get("status")
        return {"runs": live + list(past.values())[::-1][:30]}

    def past(self, days):
        """What agents did today, in the last days, or ever (0): every run with its cost, and sums for each model.

        The person's own changes in the file panel come beside them.
        """
        since = 0
        if days:
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            since = (today - timedelta(days=days - 1)).timestamp()
        going = set()
        if self.module is not None:
            going = {run["run_id"] for run in self.call("runs") if run["finished"] is None}
        found, changes = {}, []
        for line in self.read(None):
            run_id, ts = line.get("run_id"), line.get("ts")
            if line.get("event") == "files" and isinstance(ts, (int, float)) and ts >= since:
                changes.append({"ts": ts, "done": line.get("done") or [], "failed": line.get("failed") or []})
            if not isinstance(run_id, str) or not isinstance(ts, (int, float)):
                continue
            if line.get("event") == "start" and ts >= since:
                found[run_id] = {"run_id": run_id, "started": ts, "ended": None, "tokens": None, "tools": None, "decisions": [],
                                 "status": "running" if run_id in going else "unknown",
                                 **{k: line.get(k) for k in ("provider", "model", "effort", "title", "folder", "mode")}}
            elif line.get("event") in ("allow", "decline") and run_id in found:
                found[run_id]["decisions"].append({"allowed": line["event"] == "allow", "action": line.get("action"), "what": line.get("what")})
            elif line.get("event") == "finish" and run_id in found:
                tools = line.get("tools")
                found[run_id].update(ended=ts, status=line.get("status"), tokens=tokens(line.get("usage")),
                                     tools=tools if isinstance(tools, dict) else None)
        sums = {}
        for run in found.values():
            row = sums.setdefault((run["provider"], run["model"]), {
                "provider": run["provider"], "model": run["model"], "runs": 0, "unknown": 0, "new": 0, "cached": 0, "out": 0})
            row["runs"] += 1
            for key, value in (run["tokens"] or {}).items():
                row[key] += value
            row["unknown"] += run["tokens"] is None and run["status"] != "running"
        rows = sorted(sums.values(), key=lambda r: -(r["new"] + r["cached"] + r["out"]))
        return {"runs": list(found.values())[::-1][:LISTED], "count": len(found), "models": rows, "files": changes[::-1][:LISTED]}

    # ---------- the journal: one line per thing that happened; no answers and no file contents ----------
    def write(self, event, run_id, **fields):
        line = json.dumps({"ts": time.time(), "event": event, "run_id": run_id, **fields}, ensure_ascii=False)
        with self.lock:
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            with self.journal.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def read(self, last=400):
        """The newest lines, or all of them with None."""
        try:
            with self.lock:
                lines = self.journal.read_text(encoding="utf-8", errors="replace").splitlines()[-last if last else 0:]
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                out.append(value)
        return out
