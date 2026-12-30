"""The page that shows a picture, a video or a sound of the master folder: `/o/<path>` opened as a window of its own.

The browser's own viewer cannot do it here: files are sent with a sandbox so that none of them runs as a page, and inside a sandbox the
viewer has no origin, so its own request for the video is blocked. This page is AETHER's, the file in it is only a picture or a sound.
"""
import base64
import json
import re
import secrets
from pathlib import Path

import build
import rest

KINDS = {
    "image": {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "jfif": "image/jpeg", "webp": "image/webp", "gif": "image/gif", "avif": "image/avif",
              "bmp": "image/bmp", "ico": "image/x-icon", "svg": "image/svg+xml"},
    "video": {"mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/mp4", "webm": "video/webm", "mkv": "video/x-matroska", "ogv": "video/ogg"},
    "audio": {"mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4", "aac": "audio/aac", "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg", "flac": "audio/flac"},
}
TYPES = {ext: kind for kinds in KINDS.values() for ext, kind in kinds.items()}
MOST = 3000  # files of one folder that can be gone through
PAGE = Path(__file__).with_name("web") / "player.html"
RANGES = {"latin-ext": "U+0100-02BA,U+1E00-1E9F,U+20A0-20C0", "latin": "U+0000-00FF,U+0131,U+02BB-02DC,U+2000-206F,U+2190-2193,U+2212"}


def kind(path):
    e = build.ext(path)
    return next((name for name, kinds in KINDS.items() if e in kinds), "")


def natural(path):
    """`2.png` before `10.png`."""
    return [(0, int(part), "") if part.isdecimal() else (1, 0, part) for part in re.split(r"(\d+)", path.lower()) if part]


def beside(path, listed):
    """Pictures, videos and sounds of the same folder, as {path: bytes}. `listed`: the files of the map."""
    folder = path.rpartition("/")[0]
    if rest.real(path):  # a folder the map leaves out
        found = {f["p"]: f["s"] for f in rest.look(folder)["files"] if not f["x"]}
    else:
        found = {f["p"]: f.get("s", 0) for f in listed if f["p"].rpartition("/")[0] == folder}
    names = sorted((p for p in found if kind(p)), key=natural)
    if path in names and len(names) > MOST:
        at = max(0, names.index(path) - MOST // 2)
        names = names[at:at + MOST]
    return [{"p": p, "k": kind(p), "s": found[p]} for p in names] if path in names else [{"p": path, "k": kind(path), "s": found.get(path, 0)}]


def fonts():
    out = ""
    for part, letters in RANGES.items():
        file = build.HERE / "src" / "fonts" / f"jetbrains-mono-{part}-wght-normal.woff2"
        if file.is_file():
            out += f"@font-face{{font-family:'JetBrains Mono';font-weight:100 800;src:url(data:font/woff2;base64,{base64.b64encode(file.read_bytes()).decode()}) format('woff2');unicode-range:{letters}}}\n"
    return out


def page(path, listed):
    """The page and its policy: only its own script runs, and it can ask only this server."""
    nonce = secrets.token_urlsafe(16)
    data = json.dumps({"at": path, "files": beside(path, listed)}, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    text = PAGE.read_text(encoding="utf-8").replace("/*FONTS*/", fonts()).replace("NONCE", nonce).replace("/*DATA*/null", data)
    return text, (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; font-src data:; img-src 'self'; media-src 'self'; "
                  "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def part(header, size):
    """`Range: bytes=…` as (first, last), None for the whole file, False when it is outside the file."""
    found = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", (header or "").strip())
    if not found or not (found[1] or found[2]):
        return None  # several parts at once or something else: the whole file is a right answer too
    if not found[1]:
        first, last = max(0, size - int(found[2])), size - 1
        return (first, last) if int(found[2]) and size else False
    first, last = int(found[1]), min(int(found[2]) if found[2] else size - 1, size - 1)
    if found[2] and int(found[2]) < first:
        return None
    return (first, last) if first < size else False
