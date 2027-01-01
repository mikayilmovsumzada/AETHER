"""The agent panel's side of the server: what can be run, running it, and the journal of every run.

The agents themselves live in `agents/` (Codex's part); this file only calls its interface (docs/INTERFACE.md).
"""
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import build
import undo
from cards import FIELDS, Cards

SECRET = re.compile(
    r"(?i)(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|eyJ)[\w.-]{8,}"
    r"|(?<![a-z])(?:password|passwd|secret|token|api[_ -]?key|şifrə|parol)\s*[:=]\s*\S+"
)
LISTED = 200  # runs shown in the journal at once; the sums cover all of them
LOOKED = 12  # files named per run in the journal, the rest are only counted
MODES = ("read", "write", "work")  # write: in a copy of its own, every step out of it waits for the person; work: in the folder itself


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


def uncommitted(folder):
    """How many changes an agent's copy will not have, because it starts from the last commit. None: no Git here."""
    try:
        return undo.git(folder, "status", "--porcelain", "-z", "--no-renames").count(b"\0")
    except undo.Failed:
        return None


def closed(parts):
    from files.service import _closed  # the one list of names that stay closed: keys, .env, databases, BurPro
    return _closed(parts)


def holds_closed(folder):
    """Whether something in the folder is closed. Packages and Git's own files are not looked into."""
    folder = Path(folder)
    above = folder.relative_to(build.ROOT).parts
    for base, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("node_modules", ".git")]
        parts = [*above, *Path(base).relative_to(folder).parts]
        if any(closed([*parts, name]) for name in (*dirs, *names)):
            return True
    return False


def overlap(a, b):
    """Two folders of the list share files when they are the same or one of them is the whole map."""
    return a == b or not a or not b


def who(run):
    """The name a person knows the agent by: its card, or its provider."""
    return run.get("card") or ("gemini" if run["provider"] == "antigravity" else run["provider"])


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
        self.cards = Cards(self.journal.with_name("agents.json"))
        self.cards.settle(str(build.ROOT))
        self.line = threading.RLock()  # guards the two below
        self.working = {}  # run or job id -> folder an agent is changing right now
        self.beginning = 0  # starts that are being looked at right now
        self.queue = []  # jobs that wait for their folder, the oldest first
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
        whole = uncommitted(build.ROOT)
        for p in sorted(build.ROOT.iterdir(), key=lambda p: p.name.lower()):
            try:
                ok = p.is_dir() and not p.name.startswith(".") and not build.skip(p.name) and p != build.DATA and not closed([p.name]) \
                    and p.resolve().is_relative_to(build.ROOT)  # a link may lead out
            except OSError:
                continue
            if ok:
                found.append({"path": p.name, "name": p.name})
        for f in found:
            here = build.ROOT / f["path"]
            f["uncommitted"] = whole if whole is not None or not (here / ".git").exists() else uncommitted(here)
            f["closed"] = holds_closed(here)
        return found

    def info(self):
        out = {"providers": [], "folders": self.folders(), "cards": self.mine(), "error": ""}
        try:
            out["providers"] = self.call("providers")
        except Refused as e:
            out["error"] = e.message
        return out

    # ---------- the person's own agents ----------
    def mine(self):
        """The cards of the master folder that is open now."""
        return [c for c in self.cards.all() if c["root"] == str(build.ROOT)]

    def card(self, body):
        """Saves a card, or removes one ({"id", "remove": true}). It starts nothing."""
        if body.get("remove") is True:
            if not any(c["id"] == body.get("id") for c in self.mine()) or not self.cards.remove(body.get("id")):
                raise Refused("unknown_card", "Belə agent yoxdur.")
            return {"cards": self.mine()}
        card = {k: body.get(k) for k in FIELDS}
        if not all(isinstance(v, str) for v in card.values()) or not isinstance(body.get("id", ""), str):
            raise Refused("bad_request", "Sorğu natamamdır.")
        card["name"], card["note"] = " ".join(card["name"].split()), card["note"].strip()
        if not card["name"]:
            raise Refused("no_name", "Agentə ad verin.")
        long = next((k for k, most in FIELDS.items() if len(card[k]) > most), None)
        if long:
            raise Refused("too_long", f"Təlimat {FIELDS['note']} simvoldan uzun ola bilməz." if long == "note" else "Ad çox uzundur.")
        if card["mode"] not in MODES:
            raise Refused("unsupported_mode", "Belə rejim yoxdur.")
        if SECRET.search(card["note"]):
            raise Refused("secret", "Təlimata açar və ya parol yazmayın.")
        if card["folder"] not in {f["path"] for f in self.folders()}:
            raise Refused("invalid_cwd", "Bu qovluqda agent işə salınmır.")
        known = not body.get("id") or any(c["id"] == body["id"] for c in self.mine())
        saved = self.cards.save({"id": body.get("id", ""), "root": str(build.ROOT), **card}) if known else None
        if saved is None:
            raise Refused("unknown_card", "Agent saxlanmadı: silinib və ya siyahı doludur.")
        return {"cards": self.mine(), "id": saved["id"]}

    # ---------- runs ----------
    @contextmanager
    def still(self):
        """Holds every start back while the master folder changes. Refused while an agent works or waits."""
        with self.line:
            going = self.module is not None and any(run["finished"] is None for run in self.call("runs"))
            if going or self.beginning or self.working or any(not j["error"] for j in self.queue):
                raise Refused("busy", "Agent işləyir və ya növbədə iş var. Əvvəl bitməsini gözləyin və ya dayandırın.")
            self.queue.clear()  # only failed starts are left
            yield

    def start(self, body):
        with self.line:
            self.beginning += 1
        try:
            return self.begin(body)
        finally:
            with self.line:
                self.beginning -= 1

    def begin(self, body):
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
        card = next((c for c in self.mine() if c["id"] == body["card"]), None) if body.get("card") else None
        if body.get("card") and card is None:
            raise Refused("unknown_card", "Bu agent silinib. Yenidən seçin.")
        self.guard(text["provider"], text["folder"], mode)
        job = {**text, "id": "job-" + uuid4().hex, "mode": mode, "card": card["name"] if card else "", "asked": time.time(), "error": "", "going": False}
        if card and card["note"]:
            job["prompt"] = f"Daimi təlimat:\n{card['note']}\n\nTapşırıq:\n{text['prompt']}"
        job["title"] = title(text["prompt"])
        if mode == "work":  # two agents must not change the same files at once
            with self.line:
                waiting = [j["folder"] for j in self.queue if not j["error"]]
                if any(overlap(job["folder"], f) for f in (*self.working.values(), *waiting)):
                    self.queue.append(job)
                    return {"run_id": job["id"]}
                self.working[job["id"]] = job["folder"]
        return {"run_id": self.launch(job)}

    def guard(self, provider, folder, mode):
        """Where there are closed files only an agent starts that is known to keep out of them in this mode."""
        kept = any(p.get("id") == provider and mode in (p.get("closes") or ()) for p in self.call("providers"))
        if not kept and holds_closed(build.ROOT / folder):
            raise Refused("closed_files", "Bu qovluqda açar və ya .env faylı var. Burada yalnız Claude, «Sərbəst iş» rejimində işə salınır: o, həmin faylları açmır.")

    def launch(self, job):
        point = None
        try:
            if job["mode"] == "work" and undo.kept(build.ROOT / job["folder"]):
                try:
                    undo.keep(build.ROOT / job["folder"], Path(job["folder"]).parts, job["id"], "before")
                except undo.Failed:
                    raise Refused("no_point", "Bərpa nöqtəsi yaradılmadı, ona görə iş başlamadı. Qovluğun Git-ini yoxlayın.") from None
                point = {"key": job["id"], "folder": job["folder"], "root": str(build.ROOT)}
            run_id = self.call("start", job["provider"], job["model"], job["effort"], job["prompt"],
                               str(build.ROOT / job["folder"]), mode=job["mode"])
        except BaseException:
            self.free(job["id"])
            raise
        with self.line:
            if job["id"] in self.working:
                self.working[run_id] = self.working.pop(job["id"])
        note = {"title": job["title"], "folder": job["folder"] or build.ROOT.name, "mode": job["mode"], "card": job["card"], "point": point}
        self.notes[run_id] = {**note, "was": job["id"]}
        self.write("start", run_id, provider=job["provider"], model=job["model"], effort=job["effort"], **note)
        threading.Thread(target=self.follow, args=(run_id,), daemon=True).start()
        return run_id

    def free(self, key):
        """A folder is no longer being changed: the next jobs in line may start."""
        with self.line:
            self.working.pop(key, None)
        while True:
            with self.line:
                ahead, job = [*self.working.values()], None
                for j in self.queue:
                    if j["error"] or j["going"]:
                        continue
                    if not any(overlap(j["folder"], f) for f in ahead):
                        job = j
                        break
                    ahead.append(j["folder"])  # whoever came first goes first
                if job is None:
                    return
                job["going"] = True  # it stays in the list until its run is there: keeping the folder takes a moment
                self.working[job["id"]] = job["folder"]
            try:
                self.guard(job["provider"], job["folder"], job["mode"])  # a file may have come since it was asked
                self.launch(job)
                with self.line:
                    if job in self.queue:
                        self.queue.remove(job)
            except Refused as e:
                with self.line:
                    self.working.pop(job["id"], None)
                    job.update(error=e.message, going=False)

    def follow(self, run_id):
        try:
            self.watch(run_id)
        finally:
            point = self.notes.get(run_id, {}).get("point")
            if point:  # the folder is still held, so nothing of the next run gets into this point
                try:
                    undo.keep(build.ROOT / point["folder"], Path(point["folder"]).parts, point["key"], "after")
                except (undo.Failed, OSError):
                    pass  # it is made when the person asks to take the run back
            if run_id in self.working:
                self.free(run_id)

    # ---------- taking a run back ----------
    def point(self, run_id):
        """Where the run's folder was kept, from the journal, so that it also works after AETHER was closed."""
        line = next((x for x in self.read(None) if x.get("event") == "start" and x.get("run_id") == run_id), {}) if isinstance(run_id, str) else {}
        point = line.get("point")
        if isinstance(point, dict) and isinstance(point.get("root"), str) and point["root"] != str(build.ROOT):
            raise Refused("other_root", f"Bu iş başqa əsas qovluqda görülüb: {point['root']}. Əvvəl ora keçin.")
        if not isinstance(point, dict) or not undo.KEY.fullmatch(str(point.get("key"))) or point.get("folder") not in {f["path"] for f in self.folders()} \
                or not undo.has(build.ROOT / point["folder"], point["key"], "before"):
            raise Refused("no_point", "Bu tapşırıq üçün bərpa nöqtəsi yoxdur.")
        return build.ROOT / point["folder"], Path(point["folder"]).parts, point["key"], point["folder"]

    def undo(self, run_id, do=False):
        """Shows what taking the run back would change; with `do` it is done."""
        folder, above, key, name = self.point(run_id)
        hold = "undo-" + uuid4().hex
        with self.line:
            if any(overlap(name, f) for f in self.working.values()):
                raise Refused("busy", "Bu qovluqda agent işləyir və ya işini indicə bitirib. Bir az sonra yenidən basın.")
            self.working[hold] = name
        try:
            loose = not undo.has(folder, key, "after")
            if loose:  # AETHER was closed during the run, so its own end is not known
                undo.keep(folder, above, key, "late")
            end = "late" if loose else "after"
            steps, left = undo.plan(folder, above, key, end)
            if not do:
                return {"steps": [{"path": s[0], "what": s[1]} for s in steps], "left": left, "loose": loose}
            done, left = undo.back(folder, above, key, end)
        except undo.Failed:
            raise Refused("git_failed", "Git əməliyyatı alınmadı. Yenidən yoxlayın.") from None
        finally:
            self.free(hold)
        if done:
            self.write("undo", run_id, files=[p for p, _ in done][:20], count=len(done))
        return {"done": [{"path": p, "what": w} for p, w in done], "left": left}

    def watch(self, run_id):
        """Waits for the end of a run so that the journal gets it even when no page is looking."""
        seen, tools, looked = 0, {}, {}  # `looked` keeps the order and drops repeats
        while True:
            try:
                new = self.call("events", run_id, after=seen)
            except Refused:
                return
            for event in new:
                seen = event["seq"]
                if event["type"] == "tool":  # how often and where it looked, not what it saw
                    name = str(event.get("name"))[:40]
                    tools[name] = tools.get(name, 0) + 1
                    if isinstance(event.get("path"), str) and event["path"] != ".":
                        looked[event["path"][:300]] = True
                if event["type"] == "approval":
                    with self.lock:
                        if event["approval_id"] not in self.decided:
                            self.waiting.setdefault(run_id, set()).add(event["approval_id"])
                if event["type"] == "finished":
                    self.waiting.pop(run_id, None)
                    return self.write("finish", run_id, status=event.get("status"), usage=event.get("usage"), tools=tools,
                                      looked=list(looked)[:LOOKED], looked_more=max(0, len(looked) - LOOKED))
            time.sleep(0.4)

    def events(self, run_id, after):
        with self.line:
            job = next((j for j in self.queue if j["id"] == run_id), None)
        if job:  # it has not started, so there is nothing to tell but a failed start
            told = [{"type": "error", "message": job["error"]}, {"type": "finished", "status": "failed", "usage": None}] if job["error"] else []
            return {"events": [{"seq": n, **e} for n, e in enumerate(told, 1) if n > after]}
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
        with self.line:
            job = next((j for j in self.queue if j["id"] == run_id), None)
            if job and job["going"]:
                raise Refused("busy", "Tapşırıq indicə başlayır. Bir saniyədən sonra yenidən basın.")
            if job:
                self.queue.remove(job)
        if job:
            self.free(run_id)  # someone behind it may be able to go now
            return {}
        self.call("stop", run_id)
        self.write("stop", run_id)
        return {}

    def stop_all(self):
        with self.line:
            self.queue.clear()
        if self.module is not None:
            for run in self.module.runs():
                if run["finished"] is None:
                    try:
                        self.call("stop", run["run_id"])
                    except Refused:  # an accepted change is being written right now: it ends by itself
                        pass

    def runs(self):
        """This session's runs, newest first, then earlier ones as the journal remembers them."""
        with self.line:
            queued = [{**{k: j[k] for k in ("provider", "model", "effort", "title", "folder", "mode", "card")}, "run_id": j["id"], "waiting": 0,
                       "started": j["asked"], "status": "failed" if j["error"] else "queued", "old": False} for j in self.queue]
        live = []
        if self.module is not None:
            live = [{**run, **self.notes.get(run["run_id"], {}), "old": False,
                     "waiting": len(self.waiting.get(run["run_id"], ()))} for run in self.call("runs")]
        begun = {run.get("was") for run in live}
        queued = [job for job in queued if job["run_id"] not in begun]
        have = {run["run_id"] for run in live}
        past = {}
        for line in self.read():
            run_id = line.get("run_id")
            if run_id in have:
                continue
            if line.get("event") == "start":
                past[run_id] = {"run_id": run_id, "started": line.get("ts"), "status": "unknown", "old": True,
                                **{k: line.get(k) for k in ("provider", "model", "effort", "title", "folder", "card")}}
            elif line.get("event") == "finish" and run_id in past:
                past[run_id]["status"] = line.get("status")
        return {"runs": queued[::-1] + live + list(past.values())[::-1][:30]}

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
                changes.append({"ts": ts, "root": line.get("root") or "", "done": line.get("done") or [], "failed": line.get("failed") or []})
            if not isinstance(run_id, str) or not isinstance(ts, (int, float)):
                continue
            if line.get("event") == "start" and ts >= since:
                found[run_id] = {"run_id": run_id, "started": ts, "ended": None, "tokens": None, "tools": None, "decisions": [],
                                 "status": "running" if run_id in going else "unknown",
                                 "point": isinstance(line.get("point"), dict), "undone": 0,
                                 **{k: line.get(k) for k in ("provider", "model", "effort", "title", "folder", "mode", "card")}}
            elif line.get("event") == "undo" and run_id in found:
                found[run_id]["undone"] += line["count"] if isinstance(line.get("count"), int) else 0
            elif line.get("event") in ("allow", "decline") and run_id in found:
                found[run_id]["decisions"].append({"allowed": line["event"] == "allow", "action": line.get("action"), "what": line.get("what")})
            elif line.get("event") == "finish" and run_id in found:
                tools, looked, more = line.get("tools"), line.get("looked"), line.get("looked_more")
                found[run_id].update(ended=ts, status=line.get("status"), tokens=tokens(line.get("usage")),
                                     tools=tools if isinstance(tools, dict) else None,
                                     looked=[p for p in looked if isinstance(p, str)] if isinstance(looked, list) else [],
                                     looked_more=more if isinstance(more, int) else 0)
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
