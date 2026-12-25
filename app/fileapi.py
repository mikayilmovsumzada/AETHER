"""The file panel's side of the server: looking into the allowed folders and changing them only after a plan was shown.

The file service lives in `files/` (Codex's part); this file only calls its interface (docs/INTERFACE.md).
A change takes two requests: `propose` checks it and says what would happen, `apply` does exactly that, once.
"""
import os
import re
from pathlib import Path

import build
from agentapi import Refused

# Writing text into files is ready in the service since K7; the panel has no editor for it yet.
OPS = ("mkdir", "move", "rename", "delete")
MOST = 200  # operations in one plan
SHOWN = 200  # of one plan, in the journal
TRASH = "data/trash"
BINS = 50  # deletions listed in the trash at once
PROGRAM = {"app", "agents", "files", "cortex", "aether.bat"}  # AETHER does not start without these


def top(path):
    return path.replace("\\", "/").strip("/").split("/")[0].casefold()


class Files:
    def __init__(self, write, module=None):
        self.write = write  # one line into the journal
        self.plan = None  # the last plan shown: (its number, what it is about)
        self.error = ""
        if module is None:
            try:
                import files as module
            except Exception as e:  # the rest of the app works without it
                self.error = f"Fayl xidməti açılmadı ({type(e).__name__})."
        self.module = module

    def call(self, name, *args):
        if self.module is None:
            raise Refused("unavailable", self.error)
        try:
            return getattr(self.module, name)(*args)
        except Exception as e:
            code, message = getattr(e, "code", None), getattr(e, "message", None)
            if isinstance(code, str) and isinstance(message, str):
                raise Refused(code, message) from None
            raise Refused("failed", f"Fayl xidməti xəta verdi ({type(e).__name__}).") from None

    def root(self, root_id):
        found = next((r for r in self.call("roots") if r["id"] == root_id), None)
        if found is None:
            raise Refused("unknown_root", "İcazəli qovluq tapılmadı.")
        return found

    def look(self, root_id, path):
        """One folder. `fixed` things can be looked at but not changed here."""
        roots = self.call("roots")
        root_id = root_id or roots[0]["id"]
        entries = self.call("tree", root_id, path)
        for e in entries:
            e["fixed"] = top(e["path"]) == "data"
        return {
            "root": root_id, "path": path.replace("\\", "/").strip("/"), "entries": entries,
            "roots": [{"id": r["id"], "name": Path(r["path"]).name, "writable": r["writable"],
                       "mapped": Path(r["path"]) == build.ROOT} for r in roots],
        }

    def propose(self, body):
        root_id, ops = body.get("root"), body.get("ops")
        if not isinstance(ops, list) or not 0 < len(ops) <= MOST:
            raise Refused("invalid_ops", f"Bir dəfəyə 1-dən {MOST}-ə qədər əməliyyat olar.")
        if any(not isinstance(op, dict) or op.get("op") not in OPS for op in ops):
            raise Refused("unsupported_op", "Bu əməliyyat hələ yoxdur.")
        folder = Path(self.root(root_id)["path"])
        self.plan = None
        plan = self.call("propose", root_id, ops)
        warnings = list(plan["warnings"])
        for op in plan["ops"]:
            if op["op"] == "mkdir":
                continue
            here = folder / op["path"]
            if here.is_dir():
                op["inside"] = sum(len(names) for _, _, names in os.walk(here))
            if folder == Path(__file__).resolve().parents[1] and top(op["path"]) in PROGRAM:
                warnings.append(f"Bu, AETHER-in öz proqram faylıdır, dəyişsə, AETHER açılmaya bilər — {op['path']}")
        self.plan = plan["plan_id"]
        return {"plan_id": plan["plan_id"], "ops": plan["ops"], "warnings": warnings}

    def apply(self, body):
        """The person's yes. Only the plan that was shown last can be carried out."""
        plan_id = body.get("plan_id")
        if not isinstance(plan_id, str) or plan_id != self.plan:
            raise Refused("unknown_plan", "Bu plan artıq etibarlı deyil. Yenidən seçin.")
        self.plan = None
        return self.note(self.call("apply", plan_id))

    def note(self, result):
        keep = lambda items, *keys: [{k: i[k] for k in keys if k in i} for i in items[:SHOWN]]
        self.write("files", None, done=keep(result["done"], "op", "path", "to", "trash"),
                   failed=keep(result["failed"], "op", "path", "to", "code"))
        return result

    # ---------- the trash folder: what a plan deleted or replaced, and where it was ----------
    def saved(self, root, plan_id):
        """What one plan left in the trash and nobody has taken back: {step: item}."""
        base, found = f"{TRASH}/{plan_id}", {}
        entries = self.call("tree", root["id"], base)
        for e in entries:
            if not e["dir"] or not e["name"].isdigit():
                continue
            kept = self.call("tree", root["id"], e["path"])
            if not kept:
                continue  # already back in its place
            try:
                path = self.call("read", root["id"], e["path"] + ".path")["text"]
            except Refused:
                path = None  # deleted before the service wrote places down
            found[int(e["name"])] = {"path": path or kept[0]["name"], "dir": kept[0]["dir"], "known": bool(path),
                                     "taken": bool(path) and os.path.lexists(Path(root["path"], path))}
        return found

    def trash(self, root_id):
        root = self.root(root_id)
        try:
            entries = self.call("tree", root_id, TRASH)
        except Refused as e:
            if e.code != "not_found":
                raise
            entries = []  # nothing was ever deleted here
        bins = []
        for e in sorted((e for e in entries if re.fullmatch("[0-9a-f]{32}", e["name"])), key=lambda e: -(e["modified"] or 0)):
            items = self.saved(root, e["name"])
            if items:
                bins.append({"plan_id": e["name"], "ts": e["modified"], "items": [items[n] for n in sorted(items)]})
            if len(bins) == BINS:
                break
        return {"root": root_id, "bins": bins}

    def restore(self, body):
        """Puts one deletion back. The service never writes over something that is in the place now."""
        root, plan_id = self.root(body.get("root")), body.get("plan_id")
        if not isinstance(plan_id, str) or not re.fullmatch("[0-9a-f]{32}", plan_id):
            raise Refused("unknown_plan", "Zibildə belə qeyd yoxdur.")
        items = self.saved(root, plan_id)
        result = self.call("restore", plan_id)
        return self.note({
            "done": [{"op": "restore", "path": d["path"]} for d in result["done"]],
            "failed": [{"op": "restore", "path": items.get(f["step"], {}).get("path", "?"), "code": f["code"], "message": f["message"]}
                       for f in result["failed"]],
        })
