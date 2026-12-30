"""CORTEX: seçilmiş qovluğu skan edir və index.html yaradır.

İstifadə:  python build.py          (və ya yenile.bat faylına iki dəfə klik)

Hər fayl bir ulduzdur. Əlaqələr real mənbədən çıxarılır: kod importları, mətnlərdə adı çəkilən
fayl yolları və layihələr arasındakı xidmət əlaqələri. Sirr faylları (.env*, .dev.vars*), bazalar və
.ai-context/private oxunmur: xəritədə yalnız adları olur. Heç bir layihə faylı dəyişdirilmir.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("AETHER_DATA") or HERE.parent / "data").resolve()  # AETHER's journal and memory: not shown and not watched
# The folder the map shows: the path written in root.txt beside this file, else the folder above (AETHER).
_CHOSEN = HERE / "root.txt"
ROOT = Path(_CHOSEN.read_text(encoding="utf-8-sig").strip()).resolve() if _CHOSEN.is_file() else HERE.parent

EXCLUDE = {
    "node_modules", ".git", ".next", ".vinext", ".cloudflare", ".wrangler", "dist", "build",
    ".venv", "venv", "__pycache__", ".pytest_cache", ".cache", ".hyperframes", ".thumbnails", ".waveform-cache",
    "_preview", "_preview__sample",  # slide pictures the course generator makes again
    "__MACOSX",                      # leftovers of archives made on a Mac
    HERE.name,
    "second-brain",                  # the original map beside NexusWeb: its local key and online copy stay out
}


def skip(folder):
    """Packages, build output and the short-lived folders a render writes to. Not `out`: finished videos and posts are there."""
    return folder in EXCLUDE or ".hf-transaction-" in folder or (folder.startswith(".") and folder.endswith("-bundle"))


# id, folder prefix, name on the map, colour, one-line description
GROUPS = [
    ("memory", None, "Ortaq yaddaş", "#f4f7ff", "AI agentlərin yaddaşı, qaydalar və kök sənədlər"),
    ("site", "nexusweb/", "nexusweb", "#5c9dff", "Rəsmi sayt: nexusweb.az"),
    ("ctf", "nexusweb-ctf/", "nexusweb-ctf", "#34e3a1", "CTF platforması: ctf.nexusweb.az"),
    ("cpulse", "ContextPulse-AI/", "ContextPulse-AI", "#ff5d6c", "FastAPI məhsulu və oflayn demo"),
    ("discord", "nexusweb-discord/", "nexusweb-discord", "#8f7bff", "Discord avtomatlaşdırması (cron)"),
    ("mail", "nexusweb-mail-agent/", "mail-agent", "#ffd34d", "info@ və support@ üçün AI e-poçt agenti"),
    ("hyper", "nexusweb-media/hyperframes/", "hyperframes", "#ff8a3d", "HyperFrames videoları"),
    ("media", "nexusweb-media/", "nexusweb-media", "#c65cff", "Reels və karusellər (Remotion)"),
    ("startup", "startup-video/", "startup-video", "#ff5fb0", "Compensafe promo videosu"),
    ("wrapped", "claude-wrapped-2026/", "claude-wrapped", "#3fd3ea", "İllik statistika videosu"),
    ("edu", "NexusWeb Education/", "NexusWeb Education", "#3fd3ea", "Kurs materialları: 6 və 9 aylıq proqram, slaydlar"),
    ("jet", "JET-cybersecurity/", "JET-cybersecurity", "#ff5fb0", "Kibertəhlükəsizlik tədris materialları"),
    ("cert", "Sertifikatlar/", "Sertifikatlar", "#e6f25c", "BTJA, C3SA və CWL: sertifikatlar və laboratoriya faylları"),
    ("burp", "BurPro/", "BurPro", "#c9a27e", "Burp Suite faylları"),
    ("cv", "CV/", "CV", "#a8e05f", "CV faylları və generatoru"),
    ("sponsor", "sponsorluq/", "sponsorluq", "#ffb27a", "Sponsorluq təklifi və məktublar"),
    ("pitch", "pitch-deck/", "pitch-deck", "#9fb4ff", "Təqdimat, AZ və EN"),
]

# Colours for folders that are not in the list above yet
SPARE = ["#ff7f6b", "#6be3c0", "#d59bff", "#f2a0c8", "#7fd0ff", "#b7c96a"]

# Links between running systems, checked in the code: (from, to, label)
SERVICES = [
    ("nexusweb-discord/src/index.ts", "nexusweb-ctf/src/api.ts", "GET /api/rooms: yeni otaqların elanı"),
    ("nexusweb-discord/src/index.ts", "nexusweb/src/config/site.ts", "həftəlik sayt linki"),
    ("nexusweb/src/config/site.ts", "ContextPulse-AI/static/index.html", "demo linki"),
    ("ContextPulse-AI/deploy/cloudflare/cloudflare.config.ts", "ContextPulse-AI/static/index.html", "oflayn demonun deploy-u"),
    ("nexusweb-media/hyperframes/ctf-demo-reel/data/rooms.json", "nexusweb-ctf/src/rooms/index.ts", "/api/rooms-dan alınan otaqlar"),
    ("ContextPulse-AI/simulator.py", "ContextPulse-AI/app/main.py", "POST /api/events"),
    ("ContextPulse-AI/static/app.js", "ContextPulse-AI/app/main.py", "/api/* və canlı axın"),
    ("nexusweb-ctf/web/main.ts", "nexusweb-ctf/src/api.ts", "/api/*"),
]

KINDS = {
    "kod": {"ts", "tsx", "js", "mjs", "py", "ps1", "html", "css"},
    "sənəd": {"md", "txt", "pdf", "docx", "pptx"},
    "şəkil": {"png", "jpg", "jpeg", "jfif", "webp", "gif", "avif", "bmp", "svg", "ico"},
    "video": {"mp4", "webm", "mov", "m4v", "mkv", "ogv"},
    "səs": {"wav", "mp3", "m4a", "aac", "ogg", "oga", "opus", "flac"},
    "şrift": {"woff2", "ttf"},
}
CONFIG = {
    "package.json", "package-lock.json", "tsconfig.json", "cloudflare.config.ts", "vite.config.ts", "next.config.ts",
    "eslint.config.mjs", "postcss.config.mjs", ".gitignore", "Dockerfile", ".gitlab-ci.yml", "requirements.txt",
    "config.toml", "launch.json", "hyperframes.json", "meta.json", "_headers", "config.json",
}
TEXT = {"ts", "tsx", "js", "mjs", "py", "ps1", "html", "css", "md", "txt", "json", "yml", "toml"}
NO_READ = re.compile(r"(^|/)(\.env|\.dev\.vars)|\.db|^\.ai-context/private/|^BurPro/|package-lock\.json$|/lib/three|tsbuildinfo$|^PROJECT_STRUCTURE\.md$")
# Shown by name only: never read, opened or handed out by the map
CLOSED = re.compile(r"(^|/)(\.env|\.dev\.vars)|\.(db|sqlite3?)(-\w+)?$|\.(pem|key|p12|pfx)$|^\.ai-context/private/", re.I)
PORT = 47654  # endir.py answers here, on this computer only
CODE_EXT = ["", ".ts", ".tsx", ".js", ".mjs", ".json", ".css", ".py", "/index.ts", "/index.tsx", "/__init__.py"]


def local_key():
    """The map's own key for endir.py: made once, kept beside the map, only on this computer."""
    path = HERE / "acar.txt"
    try:
        return path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        save(path, secrets.token_urlsafe(24))
        return path.read_text(encoding="ascii").strip()


def ext(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name.lstrip(".") else ""


def kind(name):
    if name.startswith((".env", ".dev.vars")):
        return "sirr"
    if name in CONFIG:
        return "konfiq"
    e = ext(name)
    return next((k for k, s in KINDS.items() if e in s), "sənəd" if name == "LICENSE" else "məlumat")


def scan():
    files = []
    for base, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if not skip(d) and Path(base, d) != DATA)
        for n in sorted(names):
            p = Path(base, n)
            try:
                st = p.stat()
            except OSError:  # deleted while we were looking
                continue
            born = getattr(st, "st_birthtime", st.st_ctime)
            # Assets unpacked from packages carry a meaningless old date: use the day they arrived here.
            first = born if st.st_mtime < datetime(2026, 11, 1).timestamp() else min(born, st.st_mtime)
            files.append({"p": p.relative_to(ROOT).as_posix(), "s": st.st_size, "t": int(first), "m": int(st.st_mtime)})
    return files


def active_groups(files):
    """Projects that exist on disk now: deleted ones drop out, new top-level folders are added by themselves."""
    tops = sorted({f["p"].split("/")[0] for f in files if "/" in f["p"] and not f["p"].startswith(".")})
    known = {g[1].split("/")[0] for g in GROUPS if g[1]}
    new = [t for t in tops if t not in known]
    groups = GROUPS + [("x-" + t, t + "/", t, SPARE[i % len(SPARE)], "Yeni qovluq") for i, t in enumerate(new)]
    return [g for g in groups if g[1] is None or any(f["p"].startswith(g[1]) for f in files)]


def group_of(path, groups):
    for i, (_, prefix, *_rest) in enumerate(groups):
        if prefix and path.startswith(prefix):
            return i
    return 0


def headline(path, text):
    """First heading, docstring line or leading comment: what the file says about itself."""
    e = ext(path)
    if e == "md":
        m = re.search(r"^#\s+(.+)$", text, re.M)
    elif e == "py":
        m = re.match(r'(?:#!.*\n)?(?:#.*\n)*\s*(?:"""|\'\'\')\s*(.+)', text)
    elif e in {"ts", "tsx", "js", "mjs"}:
        m = re.match(r"(?:#!.*\n)?\s*(?://\s*(.+)|/\*\*?\s*\n?\s*\*?\s*(.+))", text)
    elif e == "html":
        m = re.search(r"<title>([^<]+)</title>", text)
    else:
        m = None
    if not m:
        return ""
    line = next(g for g in m.groups() if g).strip().rstrip("*/").strip().strip('"').strip()
    line = re.sub(r"[`*]", "", line)
    return line if len(line) <= 150 else line[:147].rsplit(" ", 1)[0] + "…"


def links(files):
    index = {f["p"]: i for i, f in enumerate(files)}
    by_name = {}
    for f in files:
        by_name.setdefault(f["p"].rsplit("/", 1)[-1], []).append(f["p"])
    found = {}

    def add(a, b, typ, label=""):
        i, j = index.get(a), index.get(b)
        if i is None or j is None or i == j or (j, i) in found:
            return
        old = found.get((i, j))
        if old is None or typ > old[0]:
            found[(i, j)] = (typ, label)

    def norm(base, target):
        q = os.path.normpath(os.path.join(base, target)).replace("\\", "/")
        return None if q.startswith("..") else q

    def resolve(src, token):
        folder, top = os.path.dirname(src), src.split("/")[0]
        bases = [folder, top, f"{top}/public", "", "nexusweb-media/hyperframes" if "hyperframes" in src else top]
        for b in bases:
            q = norm(b, token.lstrip("/"))
            if q in index:
                return q
        if ext(src) not in {"md", "txt"}:
            return None
        name = token.rsplit("/", 1)[-1]
        same = by_name.get(name, [])
        if "/" in token:
            same = [p for p in same if p.endswith("/" + token.lstrip("./"))]
        return same[0] if len(same) == 1 and len(name) >= 7 else None

    token_re = re.compile(r"[\w@\[\]./-]*[\w\]-]+\.(?:tsx?|mjs|js|py|ps1|html|css|md|txt|json|pdf|docx|pptx|png|jpe?g|webp|svg|ico|mp4|webm|wav|mp3|woff2|ttf|bat|pcap|bin)\b")
    import_re = re.compile(r"""(?:from|import)\s*\(?\s*["']([.@][^"']+)["']""")
    py_re = re.compile(r"^\s*from\s+(\.?[\w.]*)\s+import\s+(.+)$", re.M)

    for f in files:
        src = f["p"]
        if NO_READ.search(src) or ext(src) not in TEXT or f["s"] > 600_000:
            continue
        try:
            text = Path(ROOT, src).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if not src.startswith("CV/"):
            f["h"] = headline(src, text)
        folder, top = os.path.dirname(src), src.split("/")[0]
        if ext(src) in {"ts", "tsx", "js", "mjs"}:
            for t in import_re.findall(text):
                base, target = (f"{top}/src", t[2:]) if t.startswith("@/") else (folder, t)
                q = norm(base, target)
                hit = next((q + e for e in CODE_EXT if q and q + e in index), None)
                if hit:
                    add(src, hit, 2)
        if ext(src) == "py":
            for mod, names in py_re.findall(text):
                base = folder if mod.startswith(".") else (top if mod.startswith("app") else folder)
                stem = mod.lstrip(".").replace(".", "/")
                for n in [""] + [x.strip().split(" ")[0] for x in names.split(",")]:
                    q = norm(base, "/".join(x for x in (stem, n) if x) or ".")
                    if q and q + ".py" in index:
                        add(src, q + ".py", 2)
        for t in set(token_re.findall(text)):
            hit = resolve(src, t)
            if hit:
                add(src, hit, 1)
    for a, b, label in SERVICES:
        if (a in index) != (b in index):
            print("  xidmət əlaqəsi tapılmadı:", a, "->", b)
        found.pop((index.get(b), index.get(a)), None)
        add(a, b, 3, label)
    return [[i, j, t] + ([label] if label else []) for (i, j), (t, label) in found.items()]


def compose(files, online=False, extra=None):
    """The page and its data. The online page carries no key and links to the Worker instead of this computer."""
    groups = active_groups(files)
    for f in files:
        f["g"], f["k"] = group_of(f["p"], groups), kind(f["p"].rsplit("/", 1)[-1])
        if CLOSED.search(f["p"]):
            f["x"] = 1
    edges = links(files)
    data = {
        "made": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "groups": [{"id": g[0], "name": g[2], "color": g[3], "about": g[4], "dir": (g[1] or "").rstrip("/")} for g in groups],
        **({"online": 1} if online else {"local": f"http://127.0.0.1:{PORT}", "key": local_key()}),
        "files": files,
        "links": edges,
    }
    page = (HERE / "src" / "page.html").read_text(encoding="utf-8")
    app = (HERE / "src" / "app.js").read_text(encoding="utf-8")
    data.update(extra or {})  # the AETHER app serves the page itself and says so here
    # What an open page compares: changes with the files, links or the map's own code, not with sizes and dates.
    shape = [[(f["p"], f.get("h", "")) for f in files], edges, data["groups"], page, app]
    data["v"] = hashlib.sha1(json.dumps(shape, ensure_ascii=False).encode()).hexdigest()[:12]
    fonts = ""
    for family, weight, file in [
        ("JetBrains Mono", "100 800", "jetbrains-mono-latin-wght-normal"), ("JetBrains Mono", "100 800", "jetbrains-mono-latin-ext-wght-normal"),
    ]:
        raw = base64.b64encode((HERE / "src" / "fonts" / f"{file}.woff2").read_bytes()).decode()
        rng = "U+0100-0130,U+0132-0151,U+0154-02BA,U+1E00-1E9F,U+20A0-20AB,U+20AD-20C0" if "-ext-" in file else "U+0000-00FF,U+0131,U+0152-0153,U+2000-206F,U+20AC,U+2190-21BB"
        fonts += f"@font-face{{font-family:'{family}';font-weight:{weight};font-display:block;src:url(data:font/woff2;base64,{raw}) format('woff2');unicode-range:{rng}}}\n"
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    if online:
        app = (HERE / "src" / "online.js").read_text(encoding="utf-8") + app
    for key, value in {
        "/*FONTS*/": fonts,
        "/*THREE*/": (HERE / "src" / "three.bundle.js").read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "/*DATA*/": blob,
        "/*APP*/": app,
    }.items():
        assert page.count(key) == 1, key
        page = page.replace(key, value)
    return page, data


def main():
    if sys.stdout:  # a redirected old-code-page console must not crash on "ə"
        sys.stdout.reconfigure(errors="replace")
    page, data = compose(scan())
    if "--stats" in sys.argv:
        stats(data)
    out = HERE / "index.html"
    save(out, page)
    save(HERE / "versiya.js", f'window.brainVersion="{data["v"]}";\n')
    print(f"index.html hazırdır: {len(data["files"])} fayl, {len(data["links"])} əlaqə, {out.stat().st_size / 1e6:.1f} MB")


def save(path, text):
    """Write aside and swap, so a browser never reads half a file."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    for attempt in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # the browser is reading it right now
            time.sleep(0.15)
    tmp.unlink(missing_ok=True)
    raise PermissionError(f"{path.name} yazıla bilmədi")


def stats(data):
    from collections import Counter
    f, g = data["files"], data["groups"]
    print("tip:", Counter(e[2] for e in data["links"]))
    print("qrup:", {g[k]["name"]: v for k, v in Counter(x["g"] for x in f).items()})
    cross = Counter(tuple(sorted((g[f[a]["g"]]["name"], g[f[b]["g"]]["name"]))) for a, b, *_ in data["links"] if f[a]["g"] != f[b]["g"])
    print("layihələrarası:", cross.most_common(20))
    deg = Counter(i for e in data["links"] for i in e[:2])
    print("ən bağlı:", [(f[i]["p"], n) for i, n in deg.most_common(14)])
    print("əlaqəsiz:", sum(1 for i in range(len(f)) if i not in deg))
    days = Counter(datetime.fromtimestamp(x["t"]).strftime("%m-%d") for x in f)
    print("günlər:", sorted(days.items()))
    print("başlıq nümunələri:", [(x["p"], x["h"]) for x in f if x.get("h")][::25])


if __name__ == "__main__":
    main()
