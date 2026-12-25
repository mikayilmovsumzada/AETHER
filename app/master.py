"""The master folder: what the map shows and where agents may be started. It can be changed while AETHER is open.

The choice is written in cortex/root.txt. The page can only name a folder that was the master before; a new one comes from
Windows' own folder window, which the person sees and answers.
"""
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import build
from agentapi import Refused, closed

MOST = 10000  # files; a bigger folder makes the map unusable
RECENT = 8
DIALOG = """
import sys, tkinter
from tkinter import filedialog
window = tkinter.Tk(); window.withdraw(); window.attributes("-topmost", True)
picked = filedialog.askdirectory(parent=window, title="AETHER: \\u0259sas qovluq", initialdir=sys.argv[1], mustexist=True)
sys.stdout.buffer.write((picked or "").encode())
"""


def ask(start):
    """Opens Windows' folder window and waits. Empty when it was closed without a choice."""
    done = subprocess.run([sys.executable, "-c", DIALOG, str(start)], capture_output=True, stdin=subprocess.DEVNULL, timeout=600,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise Refused("no_dialog", "Qovluq pəncərəsi açılmadı.")
    return done.stdout.decode()


def fit(path):
    """The folder itself, if it can be the master."""
    try:
        folder = Path(path).resolve(strict=True)
    except (OSError, ValueError):
        raise Refused("missing", "Bu qovluq tapılmadı.") from None
    if not folder.is_dir():
        raise Refused("missing", "Bu qovluq tapılmadı.")
    parts = folder.parts[1:]
    system = [Path(os.environ[k]).resolve() for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA") if os.environ.get(k)]
    if not parts or Path.home().resolve().is_relative_to(folder) or any(folder.is_relative_to(s) or s.is_relative_to(folder) for s in system):
        raise Refused("too_wide", "Bütöv disk, istifadəçi qovluğu və sistem qovluqları əsas qovluq ola bilməz. İçindən bir qovluq seçin.")
    if any(closed(parts[:n]) for n in range(1, len(parts) + 1)):
        raise Refused("closed", "Bu qovluq bağlıdır.")
    count = 0
    for base, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not build.skip(d) and Path(base, d) != build.DATA]
        count += len(names)
        if count > MOST:
            raise Refused("too_many", f"Bu qovluqda {MOST}-dən çox fayl var, xəritə üçün çoxdur. İçindən bir qovluq seçin.")
    return folder


class Master:
    def __init__(self, agents, chosen=None, dialog=ask):
        self.agents, self.dialog = agents, dialog
        self.chosen = Path(chosen or build._CHOSEN)
        self.list = agents.journal.with_name("folders.json")
        self.lock = threading.Lock()  # one folder window at a time

    def recent(self):
        try:
            found = json.loads(self.list.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            found = []
        found = [p for p in found if isinstance(p, str)] if isinstance(found, list) else []
        return list(dict.fromkeys([str(build.ROOT), *found]))[:RECENT]

    def info(self):
        return {"folders": [{"path": p, "name": Path(p).name, "now": p == str(build.ROOT)} for p in self.recent() if Path(p).is_dir()]}

    def change(self, path):
        """Back to a folder that was the master before."""
        if path not in self.recent():
            raise Refused("unknown", "Bu qovluğu «Başqa qovluq seç» ilə açın.")
        return self.turn(fit(path))

    def pick(self):
        if not self.lock.acquire(blocking=False):
            raise Refused("open", "Qovluq pəncərəsi artıq açıqdır.")
        try:
            picked = self.dialog(build.ROOT.parent)
        except (OSError, subprocess.SubprocessError):
            raise Refused("no_dialog", "Qovluq pəncərəsi açılmadı.") from None
        finally:
            self.lock.release()
        return self.turn(fit(picked)) if picked else self.info()

    def turn(self, folder):
        before = self.recent()
        with self.agents.still():  # nobody may be working while the folder changes under them
            new = self.chosen.with_suffix(".tmp")
            new.write_text(f"{folder}\n", encoding="utf-8")
            os.replace(new, self.chosen)
            build.ROOT = folder
        self.list.parent.mkdir(parents=True, exist_ok=True)
        self.list.write_text(json.dumps(list(dict.fromkeys([str(folder), *before]))[:RECENT], ensure_ascii=False), encoding="utf-8")
        return self.info()
