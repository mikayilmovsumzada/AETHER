"""What IDENTITY keeps when AETHER is closed: notes, reminders and the end of the last conversation.

One file on this computer (data/memory.json, not in Git). The person sees every note in the page's «Yaddaş» and deletes it there.
"""
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from agentapi import SECRET, Refused

NOTES, LONG, TALK = 100, 300, 24  # how many notes, characters of one, lines of the last conversation
LESSONS, ANSWER = 300, 900  # how many answers the person has taught, characters of one
EMPTY = {"next": 1, "notes": [], "talk": [], "talked": 0, "own": True, "met": 0, "told": {}, "brain": "", "lessons": [], "brief": "", "ahead": [], "net": True, "lang": "az"}
MONTHS = "yanvar fevral mart aprel may iyun iyul avqust sentyabr oktyabr noyabr dekabr".split()


def day(ts):
    d = datetime.fromtimestamp(ts)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def moment(ts):
    return f"{day(ts)} {datetime.fromtimestamp(ts):%H:%M}"


def sound(data):
    """Only what has the right shape is taken from the file: it may have been edited by hand."""
    out = json.loads(json.dumps(EMPTY))
    if not isinstance(data, dict):
        raise ValueError
    for key, first in EMPTY.items():
        if type(data.get(key)) is type(first) or type(first) is int and type(data.get(key)) is float:
            out[key] = data[key]
    out["notes"] = [{"id": n["id"], "text": n["text"][:LONG], "ts": n.get("ts") or 0, "when": n.get("when")} for n in out["notes"]
                    if isinstance(n, dict) and type(n.get("id")) is int and isinstance(n.get("text"), str) and type(n.get("ts") or 0) in (int, float)
                    and type(n.get("when") or 0) in (int, float)][:NOTES]
    out["ahead"] = [line for line in out["ahead"] if isinstance(line, str)][:200]
    out["talk"] = [line for line in out["talk"] if isinstance(line, str)][-TALK:]
    out["lessons"] = [{"id": n["id"], "said": n["said"][:LONG], "answer": n["answer"][:ANSWER], "ts": n.get("ts") or 0} for n in out["lessons"]
                      if isinstance(n, dict) and type(n.get("id")) is int and isinstance(n.get("said"), str) and isinstance(n.get("answer"), str) and type(n.get("ts") or 0) in (int, float)][:LESSONS]
    out["next"] = max([out["next"], *(n["id"] + 1 for n in out["notes"] + out["lessons"])])
    return out


class Memory:
    def __init__(self, path):
        self.path, self.lock = Path(path), threading.RLock()
        self.data, self.gone = json.loads(json.dumps(EMPTY)), {}  # gone: what was deleted since the start, for «Qaytar»
        try:
            self.data = sound(json.loads(self.path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        except (OSError, ValueError):  # not lost: it stays beside the new one
            try:
                os.replace(self.path, self.path.with_name(f"memory.pozulub-{int(time.time())}.json"))
            except OSError:
                pass

    def save(self):
        """Written whole beside the old one and then put in its place, so that a crash leaves one of the two."""
        with self.lock:
            text = json.dumps(self.data, ensure_ascii=False, indent=1)
            fresh = self.path.with_suffix(".tmp")
            for left in range(4, -1, -1):  # another program may hold the file for a moment
                try:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    fresh.write_text(text, encoding="utf-8")
                    os.replace(fresh, self.path)
                    return True
                except OSError:
                    if left:
                        time.sleep(0.05)
            return False

    def put(self, **fields):
        with self.lock:
            self.data.update(fields)
            self.save()

    # ---------- notes ----------
    def add(self, text, when=None, instead=None):
        text = " ".join(str(text).split())
        if not text:
            raise Refused("empty", "Qeyd boşdur.")
        if SECRET.search(text):
            raise Refused("secret", "Parol və açar yadda saxlanmır.")
        if len(text) > LONG:
            raise Refused("long", f"Qeyd {LONG} simvoldan uzundur, qısalt.")
        with self.lock:
            same = next((n for n in self.data["notes"] if n["text"].lower() == text.lower() and n["when"] == when), None)
            if same:
                return same
            old = self.note(instead) if instead is not None else None
            if not old and len(self.data["notes"]) >= NOTES:
                raise Refused("full", "Yaddaş doludur. Köhnə qeydlərdən biri silinməlidir.")
            note = {"id": self.data["next"], "text": text, "ts": time.time(), "when": when}
            self.data["next"] += 1
            if old:
                self.gone[old["id"]] = old
                self.data["notes"][self.data["notes"].index(old)] = note
            else:
                self.data["notes"].append(note)
            if not self.save():
                raise Refused("disk", "Qeyd diskə yazılmadı.")
            return note

    def note(self, number, kind="notes"):
        return next((n for n in self.data[kind] if n["id"] == number), None)

    def teach(self, said, answer):
        """The person's own better answer to what they had said. Taught again, the new one takes its place."""
        said, answer = " ".join(str(said).split())[:LONG], " ".join(str(answer).split())
        if not said or not answer:
            raise Refused("empty", "Cavab boşdur.")
        if SECRET.search(said + "\n" + answer):
            raise Refused("secret", "Parol və açar yadda saxlanmır.")
        if len(answer) > ANSWER:
            raise Refused("long", f"Cavab {ANSWER} simvoldan uzundur, qısaldın.")
        with self.lock:
            rest = [n for n in self.data["lessons"] if n["said"].lower() != said.lower()]
            if len(rest) >= LESSONS:
                raise Refused("full", "Öyrətdikləriniz çoxdur. Köhnələrdən birini silin.")
            lesson = {"id": self.data["next"], "said": said, "answer": answer, "ts": time.time()}
            self.data["next"] += 1
            self.data["lessons"] = [*rest, lesson]
            if not self.save():
                raise Refused("disk", "Cavab diskə yazılmadı.")
            return lesson

    def unteach(self, number):
        with self.lock:
            lesson = self.note(number, "lessons")
            if not lesson:
                raise Refused("no_note", "Bu artıq silinib.")
            self.data["lessons"].remove(lesson)
            self.save()
            return lesson

    def drop(self, number):
        with self.lock:
            note = self.note(number)
            if not note:
                raise Refused("no_note", "Bu qeyd artıq yoxdur.")
            self.gone[number] = note
            self.data["notes"].remove(note)
            self.save()
            return note

    def back(self, number):
        with self.lock:
            note = self.gone.pop(number, None)
            if not note:
                raise Refused("no_note", "Bu qeydi qaytarmaq mümkün deyil.")
            self.data["notes"].append(note)
            self.save()
            return note

    def due(self, now):
        """Reminders whose time has come. They are taken out: each is said once."""
        with self.lock:
            ready = sorted((n for n in self.data["notes"] if n["when"] and n["when"] <= now), key=lambda n: n["when"])
            if ready:
                self.data["notes"] = [n for n in self.data["notes"] if n not in ready]
                self.save()
            return ready

    def lines(self):
        """The notes as the model gets them."""
        with self.lock:
            return "\n".join(f"{n['id']}. " + (f"xatırlatma, {moment(n['when'])}: " if n["when"] else "") + f"{n['text']} (yazılıb: {day(n['ts'])})" for n in self.data["notes"])

    def view(self):
        with self.lock:
            return {"notes": [dict(n) for n in reversed(self.data["notes"])], "talk": len(self.data["talk"]), "talked": self.data["talked"], "own": self.data["own"], "net": self.data["net"], "lang": self.data["lang"],
                    "lessons": [dict(n) for n in reversed(self.data["lessons"])]}

    # ---------- the last conversation ----------
    def talk(self, said):
        self.put(talk=said[-TALK:], talked=time.time())
