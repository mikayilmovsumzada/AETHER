"""Shared checks for direct work in the selected directory."""

import fnmatch
import json
import os
import re
import stat
from pathlib import Path

from .errors import AetherError
from .read_cli import redact
from .write_cli import Session


def snapshot(root, *, collect=True, closed=None):
    """Fail closed at launch. Check metadata only, without following links.

    With a list in `closed`, protected names are written there instead of refusing the folder. Links still refuse it.
    """
    from files.service import _closed, _invalid_name, _unsafe

    def refuse():
        raise AetherError("closed_files", "Qovluqda qorunan fayl, keçid və ya yoxlanmayan yol var.")

    state = {}
    try:
        if root.resolve(strict=True) != root or any(_closed(p.parts) for p in (root, *root.parents) if p.name):
            refuse()
        todo = [root]
        while todo:
            folder = todo.pop()
            with os.scandir(folder) as entries:
                for entry in entries:
                    path = folder / entry.name
                    info = path.lstat()
                    if _unsafe(info) or _invalid_name(entry.name):
                        refuse()
                    if entry.name.casefold() == ".git" and stat.S_ISDIR(info.st_mode):
                        continue  # Git metadata is not a work target.
                    relative = path.relative_to(root)
                    if _closed(path.parts):
                        if closed is None:
                            refuse()
                        closed.append(relative.as_posix())
                        continue  # Neither read nor looked into.
                    if stat.S_ISDIR(info.st_mode):
                        todo.append(path)
                    elif collect:
                        label = relative.as_posix()
                        if redact(label) == label:
                            state[label] = (info.st_ino, info.st_size, info.st_mtime_ns)
    except (OSError, RuntimeError, ValueError):
        refuse()
    return state


def changes(root, before, closed=None):
    after = snapshot(root, closed=closed)
    for name in sorted(before.keys() | after.keys()):
        if before.get(name) != after.get(name):
            yield name, "deleted" if name not in after else "created" if name not in before else "edited"


def target(root, raw):
    """Return a checked local target. Missing leaf names are valid for creation."""
    from files.service import _closed, _parts, _unsafe

    if not isinstance(raw, str) or not raw.strip() or redact(raw) != raw:
        raise ValueError
    path = Path(raw.replace("\\", "/"))
    relative = path.relative_to(root) if path.anchor else path
    parts = _parts(relative.as_posix())
    current = root
    if root.resolve(strict=True) != root or (parts and _closed((*root.parts, parts[0]))):
        raise ValueError
    for part in parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        if _unsafe(info) or current.resolve(strict=True) != current:
            raise ValueError
    return root.joinpath(*parts)


def command_allowed(text):
    """Reject obvious protected targets even when a command would need approval."""
    from files.service import _closed

    if not isinstance(text, str) or not text.strip() or len(text) > 12000 or redact(text) != text:
        return False
    for token in re.split(r"""[\s"'=;|&<>(),]+""", text):
        parts = []
        for part in token.replace("\\", "/").split("/"):
            if part:
                parts.append(part)
                if _closed(parts):
                    return False
    return True


def names_closed(text, closed):
    """Whether a wildcard in a command spells out one of the protected files."""
    def same(pattern, name):
        if name.startswith(".") and not pattern.startswith("."):
            return False  # As in the shell, * leaves out names that begin with a dot.
        return fnmatch.fnmatchcase(name.casefold(), pattern.casefold())

    files = [name.split("/") for name in closed]
    for token in re.split(r"""[\s"'=;|&<>(),]+""", text):
        parts = [part for part in token.replace("\\", "/").split("/") if part not in ("", ".")]
        if any(len(parts) == len(file) and all(map(same, parts, file)) for file in files):
            return True
    return False


_NPM_SCRIPTS = {
    "build": {"tsc", "tsc -b", "vite build"},
    "test": {"node --test", "vitest run"},
    "render": {"remotion render"},
}


def local_command(root, argv):
    """Only complete local invocations. A script name alone says nothing about its effects."""
    if argv in (("python", "-m", "unittest"), ("python", "-m", "unittest", "discover"),
                ("python", "-m", "pytest")):
        return True
    if argv != ("npm", "test") and not (len(argv) == 3 and argv[:2] == ("npm", "run")):
        return False
    action = argv[-1]
    if action not in _NPM_SCRIPTS:
        return False
    try:
        manifest = target(root, "package.json")
        if manifest.stat().st_size > 1_000_000:
            return False
        scripts = json.loads(manifest.read_bytes())["scripts"]
        return (isinstance(scripts, dict) and scripts.get(action) in _NPM_SCRIPTS[action]
                and "pre" + action not in scripts and "post" + action not in scripts)
    except (AetherError, OSError, ValueError, KeyError, TypeError, RuntimeError):
        return False


class Direct(Session):
    keeps_out = False  # Whether protected files may be in the folder: every way to their contents is watched.

    def __init__(self, run, lock):
        super().__init__(run, lock, None)
        self.cwd = Path(run.info["cwd"])
        self.decisions = {}

    def confirm(self, request_id, action, detail, callback):
        if (type(request_id) not in (int, str) or request_id in self.decisions
                or len(detail) > 200_000 or redact(detail) != detail):
            raise ValueError
        self.decisions[request_id] = callback
        self.ask(request_id, action, detail)

    def reply(self, request_id, allow):
        self.decisions.pop(request_id)(allow)

    def tool(self, name, summary, **extra):
        with self.lock:
            if not self.run.stopping:
                self.run.record("tool", name=name, summary=summary, **extra)
