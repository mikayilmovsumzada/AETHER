"""The file panel's side of the server: looking into the allowed folders and changing them only after a plan was shown.

The file service lives in `files/` (Codex's part); this file only calls its interface (docs/INTERFACE.md).
A change takes two requests: `propose` checks it and says what would happen, `apply` does exactly that, once.
"""
import difflib
import hashlib
import json
import os
import re
from pathlib import Path

import build
from agentapi import Refused

OPS = ("mkdir", "move", "rename", "delete", "write")
TEXT = 200_000  # characters the editor opens and saves
MOST = 200  # operations in one plan
SHOWN = 200  # of one plan, in the journal
TRASH = "data/trash"
MASTERS = TRASH + "/master"
BINS = 50  # deletions listed in the trash at once
PROGRAM = {"app", "agents", "files", "cortex", "aether.bat"}  # AETHER does not start without these


def top(path):
    return path.replace("\\", "/").strip("/").split("/")[0].casefold()


def mark(text):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def difference(old, new):
    lines = lambda text: text.split("\n") if text else []
    return list(difflib.unified_diff(lines(old), lines(new), n=3, lineterm=""))[2:]


class Files:
    def __init__(self, write, module=None):
        self.write = write  # one line into the journal
        self.plan = None  # the last plan shown: (its number, the name of its folder)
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

    def roots(self):
        """AETHER first, then the master folder. `home` is where AETHER itself lives, `own`: this one is AETHER."""
        found = self.call("roots")
        return [{**r, "own": n == 0, "home": found[0]["path"]} for n, r in enumerate(found)]

    def root(self, root_id):
        found = next((r for r in self.roots() if r["id"] == root_id), None)
        if found is None:
            raise Refused("unknown_root", "Bu qovluq artıq siyahıda deyil: əsas qovluq dəyişib.")
        return found

    @staticmethod
    def shut(root, path):
        """Why nothing can be changed at this place. Empty when it can be."""
        if not root["writable"]:
            return "Bu qovluğa yazmaq olmur."
        if root["own"]:
            return "AETHER-in daxili məlumatıdır, yalnız baxmaq olar." if top(path) == "data" else ""
        return f"AETHER-in faylları yalnız «{Path(root['home']).name}» bölməsindən dəyişdirilir." if Path(root["path"], path).is_relative_to(root["home"]) else ""

    def look(self, root_id, path):
        """One folder. `fixed` things can be looked at but not changed here. The root "mapped" is the one the map shows."""
        roots = self.roots()
        if root_id == "mapped":
            root_id = next((r["id"] for r in roots if Path(r["path"]) == build.ROOT), "")
            path = path if root_id else ""  # the path belonged to another folder
        root = self.root(root_id or roots[0]["id"])
        entries = self.call("tree", root["id"], path)
        for e in entries:  # a folder that holds AETHER can be opened, but not moved or deleted
            e["fixed"] = bool(self.shut(root, e["path"])) or not root["own"] and Path(root["home"]).is_relative_to(Path(root["path"], e["path"]))
        return {
            "root": root["id"], "path": path.replace("\\", "/").strip("/"), "entries": entries, "fixed": self.shut(root, path),
            "roots": [{"id": r["id"], "name": Path(r["path"]).name, "writable": r["writable"],
                       "mapped": Path(r["path"]) == build.ROOT} for r in roots],
        }

    # ---------- the text editor ----------
    def text(self, root_id, path):
        """A file's text, a mark to notice later changes by, and why it cannot be edited (if it cannot)."""
        root = self.root(root_id)
        got = self.call("read", root_id, path, TEXT)
        why = self.shut(root, path)
        if not why and got["truncated"]:
            why = f"Fayl çox uzundur: yalnız ilk {TEXT // 1000} min simvolu görünür, burada dəyişmək olmaz."
        return {"path": path, "text": got["text"], "seen": mark(got["text"]), "why": why, "private": self.private(got["text"])}

    @staticmethod
    def private(text):
        """Something in it looks like a key or password: the page must not store a draft of it."""
        from agents.read_cli import redact
        return redact(text) != text

    def written(self, root_id, op):
        """Checks an edit against the file as it is now. Returns its text on disk (None: a new file)."""
        path, text, seen = op.get("path"), op.get("text"), op.get("seen")
        if not isinstance(text, str) or len(text) > TEXT:
            raise Refused("invalid_text", f"Mətn {TEXT // 1000} min simvoldan uzun ola bilməz.")
        try:
            now = self.call("read", root_id, path, TEXT)
        except Refused as e:
            if e.code != "not_found":
                raise
            if seen is not None:
                raise Refused("changed", "Bu fayl artıq yerində deyil: silinib və ya köçürülüb.") from None
            return None
        if seen is None:
            raise Refused("exists", "Bu adda fayl artıq var.")
        if now["truncated"] or mark(now["text"]) != seen:
            raise Refused("changed", "Siz açandan sonra bu faylı başqa proqram dəyişib. Mətninizi köçürüb saxlayın və faylı yenidən açın.")
        if now["text"] == text:
            raise Refused("same", "Mətndə dəyişiklik yoxdur.")
        return now["text"]

    def propose(self, body):
        root_id, ops = body.get("root"), body.get("ops")
        if not isinstance(ops, list) or not 0 < len(ops) <= MOST:
            raise Refused("invalid_ops", f"Bir dəfəyə 1-dən {MOST}-ə qədər əməliyyat olar.")
        if any(not isinstance(op, dict) or op.get("op") not in OPS for op in ops):
            raise Refused("unsupported_op", "Bu əməliyyat hələ yoxdur.")
        root = self.root(root_id)
        folder = Path(root["path"])
        self.plan = None
        edit = next((op for op in ops if op["op"] == "write"), None)
        if edit:
            if len(ops) > 1:
                raise Refused("invalid_ops", "Mətn dəyişikliyi ayrıca təsdiqlənir.")
            old = self.written(root_id, edit)
            ops = [{k: v for k, v in edit.items() if k != "seen"}]
        plan = self.call("propose", root_id, ops)
        if edit and self.written(root_id, edit) != old:  # changed while the plan was made
            raise Refused("changed", "Fayl indicə dəyişdi. Yenidən yoxlayın.")
        warnings = list(plan["warnings"])
        if edit:  # the difference says it better
            warnings, op = [], plan["ops"][0]
            op.update(new=old is None, diff=difference(old or "", op.pop("text")))
        for op in plan["ops"]:
            if op["op"] == "mkdir":
                continue
            here = folder / op["path"]
            if here.is_dir():
                op["inside"] = sum(len(names) for _, _, names in os.walk(here))
            if root["own"] and folder == Path(__file__).resolve().parents[1] and top(op["path"]) in PROGRAM:
                warnings.append(f"Bu, AETHER-in öz proqram faylıdır, dəyişsə, AETHER açılmaya bilər — {op['path']}")
        self.plan = plan["plan_id"], folder.name
        return {"plan_id": plan["plan_id"], "ops": plan["ops"], "warnings": warnings}

    def apply(self, body):
        """The person's yes. Only the plan that was shown last can be carried out."""
        plan_id = body.get("plan_id")
        if not isinstance(plan_id, str) or not self.plan or plan_id != self.plan[0]:
            raise Refused("unknown_plan", "Bu plan artıq etibarlı deyil. Yenidən seçin.")
        name, self.plan = self.plan[1], None
        return self.note(name, self.call("apply", plan_id))

    def note(self, name, result):
        keep = lambda items, *keys: [{k: i[k] for k in keys if k in i} for i in items[:SHOWN]]
        self.write("files", None, root=name, done=keep(result["done"], "op", "path", "to", "trash"),
                   failed=keep(result["failed"], "op", "path", "to", "code"))
        return result

    # ---------- the trash folder: what a plan deleted or replaced, and where it was ----------
    # It is always in AETHER: its own deletions in data/trash/<plan>, those of a master folder in data/trash/master/<plan> with
    # root.json, which says whose they are.
    def saved(self, root, plan_id):
        """What one plan left in the trash and nobody has taken back: {step: item}."""
        keeper, found = self.keeper(), {}
        base = f"{TRASH if root['own'] else MASTERS}/{plan_id}"
        if not root["own"]:
            try:
                origin = json.loads(self.call("read", keeper, base + "/root.json")["text"])
            except (Refused, ValueError):
                return {}
            if not isinstance(origin, dict) or origin.get("id") != root["id"]:
                return {}  # deleted from another folder
        entries = self.call("tree", keeper, base)
        for e in entries:
            if not e["dir"] or not e["name"].isdigit():
                continue
            kept = self.call("tree", keeper, e["path"])
            if not kept:
                continue  # already back in its place
            try:
                path = self.call("read", keeper, e["path"] + ".path")["text"]
            except Refused:
                path = None  # deleted before the service wrote places down
            found[int(e["name"])] = {"path": path or kept[0]["name"], "dir": kept[0]["dir"], "known": bool(path),
                                     "taken": bool(path) and os.path.lexists(Path(root["path"], path)), "kept": kept[0]["path"]}
        return found

    def keeper(self):
        return self.roots()[0]["id"]

    def trash(self, root_id):
        """`kept` paths belong to the root `keeper`, all others to the folder that was asked about."""
        root = self.root(root_id)
        try:
            entries = self.call("tree", self.keeper(), TRASH if root["own"] else MASTERS)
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
        return {"root": root_id, "keeper": self.keeper(), "bins": bins}

    def restore(self, body):
        """Puts one deletion back. The service never writes over something that is in the place now."""
        root, plan_id = self.root(body.get("root")), body.get("plan_id")
        if not isinstance(plan_id, str) or not re.fullmatch("[0-9a-f]{32}", plan_id):
            raise Refused("unknown_plan", "Zibildə belə qeyd yoxdur.")
        items = self.saved(root, plan_id)
        result = self.call("restore", plan_id, root["id"])
        return self.note(Path(root["path"]).name, {
            "done": [{"op": "restore", "path": d["path"]} for d in result["done"]],
            "failed": [{"op": "restore", "path": items.get(f["step"], {}).get("path", "?"), "code": f["code"], "message": f["message"]}
                       for f in result["failed"]],
        })
