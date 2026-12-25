"""The agent panel's side of the server: what can be run, running it, and the journal of every run.

The agents themselves live in `agents/` (Codex's part); this file only calls its interface (docs/INTERFACE.md).
"""
import json
import re
import threading
import time
from pathlib import Path

import build

SECRET = re.compile(
    r"(?i)(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|eyJ)[\w.-]{8,}"
    r"|(?<![a-z])(?:password|passwd|secret|token|api[_ -]?key|şifrə|parol)\s*[:=]\s*\S+"
)
MODE = "read"  # the only mode until agents can ask for approval (Codex K3 and K6)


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


def load_agents():
    import agents
    return agents


class Agents:
    def __init__(self, journal, module=None):
        self.journal = Path(journal)
        self.lock = threading.Lock()
        self.notes = {}  # run_id -> {"title", "folder"}: what the agents package does not keep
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
        out = {"providers": [], "folders": self.folders(), "mode": MODE, "error": ""}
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
        if text["folder"] not in {f["path"] for f in self.folders()}:
            raise Refused("invalid_cwd", "Bu qovluqda agent işə salınmır.")
        run_id = self.call("start", text["provider"], text["model"], text["effort"], text["prompt"],
                           str(build.ROOT / text["folder"]), mode=MODE)
        note = {"title": title(text["prompt"]), "folder": text["folder"] or build.ROOT.name}
        self.notes[run_id] = note
        self.write("start", run_id, provider=text["provider"], model=text["model"], effort=text["effort"], mode=MODE, **note)
        threading.Thread(target=self.follow, args=(run_id,), daemon=True).start()
        return {"run_id": run_id}

    def follow(self, run_id):
        """Waits for the end of a run so that the journal gets it even when no page is looking."""
        seen = 0
        while True:
            try:
                new = self.call("events", run_id, after=seen)
            except Refused:
                return
            for event in new:
                seen = event["seq"]
                if event["type"] == "finished":
                    return self.write("finish", run_id, status=event.get("status"), usage=event.get("usage"))
            time.sleep(0.4)

    def events(self, run_id, after):
        return {"events": self.call("events", run_id, after=after)}

    def stop(self, run_id):
        self.call("stop", run_id)
        self.write("stop", run_id)
        return {}

    def stop_all(self):
        if self.module is not None:
            for run in self.module.runs():
                if run["finished"] is None:
                    self.module.stop(run["run_id"])

    def runs(self):
        """This session's runs, newest first, then earlier ones as the journal remembers them."""
        live = []
        if self.module is not None:
            live = [{**run, **self.notes.get(run["run_id"], {}), "old": False} for run in self.call("runs")]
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

    # ---------- the journal: one line per thing that happened; no answers and no file contents ----------
    def write(self, event, run_id, **fields):
        line = json.dumps({"ts": time.time(), "event": event, "run_id": run_id, **fields}, ensure_ascii=False)
        with self.lock:
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            with self.journal.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def read(self, last=400):
        try:
            with self.lock:
                lines = self.journal.read_text(encoding="utf-8", errors="replace").splitlines()[-last:]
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
