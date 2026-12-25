"""Folders the map leaves out (packages, caches, Git): listed one level at a time in the file list, so nothing on the disk is a secret from its owner."""
import os
from pathlib import Path

import build
from agentapi import Refused, closed

MOST = 5000  # rows of one folder


def left_out(parts):
    """The path leads into a folder that the map skips."""
    return any(build.skip(part) or Path(build.ROOT, *parts[:n]) == build.DATA for n, part in enumerate(parts, 1))


def shut(parts):
    return any(closed(parts[:n]) for n in range(1, len(parts) + 1)) or bool(build.CLOSED.search("/".join(parts)))


def real(path):
    """The place on disk, only when it is what it says: under the master folder and not a link."""
    if not isinstance(path, str) or not path or "\\" in path or ":" in path or "\0" in path:
        return None
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts) or not left_out(parts):
        return None
    place = Path(build.ROOT, *parts)
    try:
        return place if place.resolve(strict=True) == place else None
    except (OSError, RuntimeError):
        return None


def opens(path):
    """Whether a file outside the map may be read: the names that stay closed stay closed here too."""
    place = real(path)
    return bool(place and place.is_file() and not shut(path.split("/")))


def tops():
    """Every folder the map skips, not looking into it."""
    found = []
    for base, dirs, _ in os.walk(build.ROOT):
        here = Path(base)
        out = [d for d in dirs if left_out([*here.relative_to(build.ROOT).parts, d])]
        found += [(here / d).relative_to(build.ROOT).as_posix() for d in out]
        dirs[:] = [d for d in dirs if d not in out]
    return {"folders": sorted(found)}


def look(path):
    place = real(path)
    if not place or not place.is_dir():
        raise Refused("missing", "Bu qovluq tapılmadı və ya keçiddir.")
    dirs, files = [], []
    try:
        with os.scandir(place) as entries:
            for e in entries:
                try:
                    if e.is_junction() or e.is_symlink():
                        continue
                    if e.is_dir():
                        dirs.append(e.name)
                    else:
                        s = e.stat()
                        files.append({"p": f"{path}/{e.name}", "s": s.st_size, "m": int(s.st_mtime), "x": int(shut([*path.split("/"), e.name]))})
                except OSError:
                    continue
    except OSError:
        raise Refused("missing", "Bu qovluq oxunmadı.") from None
    return {"dirs": sorted(dirs)[:MOST], "files": files[:MOST], "more": max(0, len(dirs) - MOST) + max(0, len(files) - MOST)}
