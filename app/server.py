"""AETHER: the local server. One page, the digital head in the middle and CORTEX around it.

    python app/server.py [--root FOLDER] [--port 47700] [--no-open]

AETHER.exe (app/window) starts it with --no-open and shows the page in its own window. AETHER.bat opens it in Edge instead.

Only this computer can reach it (127.0.0.1). Every start makes a new key; the page opens with it and keeps it
in a cookie. Closed files (.env, keys, databases) are never handed out, and nothing in a folder changes without the
person's yes to a plan that was shown first.
"""
import argparse
import ctypes
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

APP = Path(__file__).resolve().parent
WEB = APP / "web"
sys.dont_write_bytecode = True
sys.path[:0] = [str(APP.parent / "cortex"), str(APP.parent), str(APP)]

import agentapi  # noqa: E402
import audit as auditpulse  # noqa: E402
import build  # noqa: E402
import chat  # noqa: E402
import ear  # noqa: E402
import endir  # noqa: E402  the download part of CORTEX
import fileapi  # noqa: E402
import izle  # noqa: E402  only its cheap look at names, sizes and dates
import master  # noqa: E402
import memory  # noqa: E402
import rest  # noqa: E402
import nexus as services  # noqa: E402
import player  # noqa: E402
import feeling  # noqa: E402
import mouth  # noqa: E402
import speaker  # noqa: E402
import watch  # noqa: E402

HOST = "127.0.0.1"
PORT = 47700
# Shown in the browser as they are. Everything textual is sent as plain text, so no file can run as a page here.
SHOWN = {**player.TYPES, "pdf": "application/pdf"}
PLAIN = build.TEXT | {"svg", "csv", "log", "bat", "jsonc", "cjs", "jsx", "sh", "yaml", "xml", "ini", "cfg", "srt", "vtt", "sql", "gitignore"}
# The page carries its scripts inside itself; it may talk to this server and nowhere else.
PAGE_POLICY = (
    "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; "
    "img-src 'self' data: blob:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
FILE_POLICY = "sandbox; default-src 'none'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'"


AGAIN = 75  # the exit code that asks for a new start with the new code


def code():
    """Dates of AETHER's own Python files that this process has loaded."""
    home, found = str(build.HERE.parent), {}
    for module in list(sys.modules.values()):
        path = getattr(module, "__file__", None)
        if path and path.startswith(home):
            try:
                found[path] = os.stat(path).st_mtime_ns
            except OSError:
                found[path] = 0
    return found


class Map:
    """The CORTEX page for the folder, built again only when something in it has changed."""

    def __init__(self):
        self.lock = threading.Lock()
        self.seen = None
        self.page, self.version, self.files = "", "", frozenset()
        self.listed, self.groups = [], []

    def current(self):
        with self.lock:
            web = sorted((p.name, p.stat().st_mtime_ns) for p in (*WEB.iterdir(), chat.SAYINGS) if p.is_file())
            seen = (build.ROOT, izle.look(), web)
            if seen != self.seen:
                files = build.scan()
                page, data = build.compose(files, extra={
                    "local": "", "key": "", "open": "/o/", "core": 1, "rootName": build.ROOT.name,
                })
                head, _, tail = page.rpartition("</body>")
                scripts = "".join(f"<script>{read(name)}</script>\n" for name in ("commands.js", "head.js", "root.js", "control.js", "agents.js", "files.js", "nexus.js", "audit.js", "voice.js", "chat.js", "memory.js"))
                page = head + f"<script>window.aetherSayings={sayings()};</script>\n" + scripts + "</body>" + tail
                self.page = page.replace("</head>", f"<style>{read('app.css')}</style>\n</head>", 1).replace("<title>CORTEX</title>", "<title>AETHER</title>", 1) \
                    .replace("<header><h1>CORTEX</h1>", "<header><h1>AETHER</h1>", 1)
                self.version = data["v"]
                self.files = frozenset(f["p"] for f in files if not build.CLOSED.search(f["p"]))
                self.listed = [f for f in files if f["p"] in self.files]
                self.groups = data["groups"]
                self.seen = seen
            return self


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def sayings():
    """The person's list of foreign words and their sound, as JSON that is safe inside a script."""
    return json.dumps(chat.sayings(), ensure_ascii=False).replace("<", "\\u003c")


def extension(path):
    """The same rule as `extOf` on the page: empty for names like `LICENSE` and `.gitignore`."""
    name = path.rsplit("/", 1)[-1]
    k = name.rfind(".")
    return name[k + 1:].lower() if 0 < k < len(name) - 1 else ""


def refuse(error):
    raise error


def inside(path):
    """A listed file may still be a link that leads out of the folder."""
    try:
        return Path(build.ROOT, path).resolve().is_relative_to(build.ROOT)
    except OSError:
        return False


class Handler(endir.Handler):
    def cookie(self):
        return f"aether{self.server.server_port}"

    def known(self):
        try:
            got = SimpleCookie(self.headers.get("Cookie", "")).get(self.cookie())
        except CookieError:
            return False
        return bool(got) and hmac.compare_digest(got.value.encode(), self.server.token.encode())

    def send(self, body, kind, policy=None):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if policy:
            self.send_header("Content-Security-Policy", policy)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        # The Host check stops other sites from reaching this address under their own name.
        if self.headers.get("Host") != f"{HOST}:{self.server.server_port}":
            return self.refuse(403, "Bu ünvan yalnız bu kompüterdən açılır.")
        query = parse_qs(url.query, keep_blank_values=True)
        given = query.get("t", [""])[0]
        if url.path == "/" and given:
            if not hmac.compare_digest(given.encode(), self.server.token.encode()):
                return self.refuse(403, "Açar köhnəlib. AETHER-i bağlayıb yenidən açın.")
            self.send_response(303)
            self.send_header("Set-Cookie", f"{self.cookie()}={self.server.token}; HttpOnly; SameSite=Strict; Path=/")
            self.send_header("Location", "/speaker" if "speaker" in query else "/")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if not self.known():
            return self.refuse(403, "AETHER-i öz proqramı ilə açın.")
        if url.path == "/":
            return self.send(self.server.map.current().page.encode(), "text/html; charset=utf-8", PAGE_POLICY)
        if url.path == "/speaker":
            return self.send(speaker.PAGE.encode(), "text/html; charset=utf-8", PAGE_POLICY)
        if url.path == "/versiya.js":
            return self.send(f'window.brainVersion="{self.server.map.current().version}";\n'.encode(), "text/javascript")
        if url.path == "/ok.js":
            return self.send(b"window.brainFiles=1;", "text/javascript")
        if url.path.startswith("/api/"):
            return self.api(url.path[5:], parse_qs(url.query))
        what, path = url.path[:3], unquote(url.path[3:]).strip("/")
        if what in ("/o/", "/f/") and (path in self.server.map.current().files and inside(path) or rest.opens(path)):
            return self.send_one(path) if what == "/f/" else self.show(path)
        if what == "/z/":
            only = parse_qs(url.query, keep_blank_values=True).get("e")  # the extensions chosen in the filter
            files = [p for p in self.server.map.current().files if (not path or p.startswith(path + "/")) and (not only or extension(p) in only) and inside(p)]
            if files:
                return self.send_folder(path, sorted(files))
        return self.refuse(404, "Bu fayl və ya qovluq yoxdur, ya da bağlıdır.")

    do_HEAD = do_GET

    def do_POST(self):
        """Agents and changes to files. Only this app's own page may ask."""
        port = self.server.server_port
        self.close_connection = True  # a refused body must not be read as the next request
        size = self.headers.get("Content-Length", "")
        size = int(size) if size.isascii() and size.isdigit() and len(size) < 9 else 0
        # Read even when it will be refused: closing on unread data makes Windows drop the answer.
        most = 1 << 20 if self.path == "/api/propose" else 1 << 16  # an edited text comes whole
        sound = self.path == "/api/hear"
        most = ear.MOST if sound else most
        raw = self.rfile.read(size) if 0 < size <= most else None
        if self.headers.get("Host") != f"{HOST}:{port}" or not self.known():
            return self.refuse(403, "AETHER-i öz proqramı ilə açın.")
        # Another local page shares the cookie (cookies ignore ports), so the sender's address is checked too.
        if self.headers.get("Origin") != f"http://{HOST}:{port}" or not self.headers.get("Content-Type", "").startswith("audio/wav" if sound else "application/json"):
            return self.refuse(403, "Bu sorğu AETHER səhifəsindən gəlməyib.")
        if sound:
            return self.answer(lambda: self.server.ear.hear(raw))
        try:
            if raw is None:
                raise ValueError
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.refuse(400, "Sorğu oxunmadı və ya çox böyükdür.")
        path = urlsplit(self.path).path
        if path == "/api/chat":
            return self.answer(lambda: self.server.chat.decide(body) if "task" in body else self.server.chat.say(body))
        if path == "/api/memory":
            return self.answer(lambda: self.server.chat.recall(body))
        if path == "/api/warm":
            return self.answer(self.server.chat.warm)
        if path == "/api/hush":
            return self.answer(self.server.chat.stop)
        if path == "/api/ear":
            return self.answer(self.server.ear.wake)
        if path == "/api/mouth":
            return self.sound(self.server.mouth, body, "audio/wav") if "text" in body else self.answer(self.server.mouth.wake if body.get("wake") is True else self.server.mouth.look)
        if path == "/api/feeling":
            return self.sound(self.server.feeling, body, "audio/wav") if "text" in body else self.answer(lambda: self.server.feeling.do(body))
        if path == "/api/speaker":
            voice = self.server.speaker
            return self.answer(lambda: voice.tell(body["tell"]) if "tell" in body else voice.say(body) if "text" in body else voice.hush() if "hush" in body else voice.wake())
        if path == "/api/edge":
            return self.answer(self.server.edge)
        if path == "/api/pulse" and body.get("clear") is True:
            return self.answer(self.server.audit.wipe)
        if path == "/api/start":
            return self.answer(lambda: self.server.agents.start(body))
        if path == "/api/card":
            return self.answer(lambda: self.server.agents.card(body))
        if path == "/api/approve":
            return self.answer(lambda: self.server.agents.approve(body))
        if path == "/api/root":
            return self.answer(lambda: self.server.master.pick() if body.get("pick") is True else self.server.master.change(body.get("path")))
        if path == "/api/restart":
            return self.answer(self.server.restart)
        if path == "/api/undo":
            return self.answer(lambda: self.server.agents.undo(body.get("run_id"), do=True))
        if path == "/api/propose":
            return self.answer(lambda: self.server.files.propose(body))
        if path == "/api/restore":
            return self.answer(lambda: self.server.files.restore(body))
        if path == "/api/apply":
            return self.answer(lambda: self.server.files.apply(body))
        if path == "/api/stop":
            return self.answer(lambda: self.server.agents.stop(body.get("run_id")))
        return self.refuse(404, "Belə əməliyyat yoxdur.")

    def api(self, what, query):
        agents = self.server.agents
        if what == "agents":
            return self.answer(agents.info)
        if what == "chat":
            after = query.get("after", ["0"])[0]
            if after.isascii() and after.isdigit() and len(after) < 9:
                return self.answer(lambda: self.server.chat.since(int(after), "here" in query))
        if what == "memory":
            return self.answer(self.server.chat.view)
        if what == "speaker":
            for key, ask in (("next", self.server.speaker.next), ("after", self.server.speaker.since)):
                number = query.get(key, [""])[0]
                if number.isascii() and number.isdigit() and len(number) < 12:
                    return self.answer(lambda: ask(int(number)))
        if what == "runs":
            return self.answer(agents.runs)
        if what == "roots":
            return self.answer(self.server.master.info)
        if what == "fresh":
            return self.answer(self.server.fresh)
        if what == "rest":
            return self.answer(lambda: rest.look(query["path"][0]) if "path" in query else rest.tops())
        if what == "files":
            return self.answer(lambda: self.server.files.look(query.get("root", [""])[0], query.get("path", [""])[0]))
        if what == "text":
            return self.answer(lambda: self.server.files.text(query.get("root", [""])[0], query.get("path", [""])[0]))
        if what == "trash":
            return self.answer(lambda: self.server.files.trash(query.get("root", [""])[0]))
        if what == "nexus":
            return self.answer(lambda: self.server.nexus.now(again="now" in query))
        if what.startswith("pulse/"):
            return self.answer(lambda: self.server.audit.look(what[6:], {k: v[0] for k, v in query.items()}))
        if what == "undo":
            return self.answer(lambda: agents.undo(query.get("run", [""])[0]))
        days = query.get("days", ["7"])[0]
        if what == "journal" and days in ("0", "1", "7", "30"):
            return self.answer(lambda: agents.past(int(days)))
        if what == "audit" and days in ("0", "1", "7", "30"):
            return self.answer(lambda: self.server.audit.past(int(days)))
        if what == "events":
            after = query.get("after", ["0"])[0]
            if after.isdigit() and len(after) < 9:
                return self.answer(lambda: agents.events(query.get("run", [""])[0], int(after)))
        return self.refuse(404, "Belə əməliyyat yoxdur.")

    def answer(self, work):
        try:
            status, data = 200, work()
        except agentapi.Refused as e:
            status, data = 400, {"code": e.code, "message": e.message}
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def sound(self, voice, body, kind):
        try:
            made = voice.say(body)
        except agentapi.Refused as e:
            return self.answer(lambda e=e: refuse(e))
        self.send(made, kind)

    def show(self, path):
        e = build.ext(path)
        kind = SHOWN.get(e) or ("text/plain; charset=utf-8" if e in PLAIN else None)
        if not kind:
            return self.send_one(path)
        if player.kind(path) and self.headers.get("Sec-Fetch-Dest") == "document":  # opened as a window: the page around it (player.py)
            text, policy = player.page(path, self.server.map.current().listed)
            return self.send(text.encode(), "text/html; charset=utf-8", policy)
        try:
            f = Path(build.ROOT, path).open("rb")
        except OSError:
            return self.refuse(404, "Fayl oxunmadı.")
        with f:
            size = f.seek(0, 2)
            some = player.part(self.headers.get("Range"), size)  # a film is asked for in parts, or one could not jump in it
            if some is False:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            first, last = some or (0, size - 1)
            left = last - first + 1
            f.seek(first)
            self.send_response(206 if some else 200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(left))
            self.send_header("Accept-Ranges", "bytes")
            if some:
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if e != "pdf":  # the browser's PDF reader does not work inside a sandbox
                self.send_header("Content-Security-Policy", FILE_POLICY)
            self.end_headers()
            while left and self.command != "HEAD":
                part = f.read(min(left, 1 << 20))
                if not part:
                    self.close_connection = True
                    break
                self.wfile.write(part)
                left -= len(part)


class Server(endir.Server):
    again = False

    def fresh(self):
        """Pages are read anew each time, Python code only at the start: says when the two have drifted apart."""
        now = code()
        for path, date in now.items():  # agents and files are loaded only when first needed
            self.code.setdefault(path, date)
        return {"old": any(now.get(path) != date for path, date in self.code.items()), "can": bool(os.environ.get("AETHER_KEEPER"))}

    def restart(self):
        if not os.environ.get("AETHER_KEEPER"):
            raise agentapi.Refused("alone", "AETHER-i bağlayıb yenidən açın.")
        with self.agents.still():  # refused while an agent works or waits
            self.again = True
        threading.Timer(0.3, self.shutdown).start()  # the answer goes out first
        return {"ok": True}

    def edge(self):
        """The Azerbaijani voices are only in Edge: opens this same AETHER there."""
        if not open_in(EDGE, f"--app={self.address()}"):
            raise agentapi.Refused("no_edge", "Edge tapılmadı.")
        return {"ok": True}

    def address(self):
        return f"http://{HOST}:{self.server_port}/?t={self.token}"


def make(port=PORT, journal=None, agents=None, nexus=None, files=None, audit=None, brain=None):
    server = Server((HOST, port), Handler)
    server.token = secrets.token_urlsafe(24)
    server.map = Map()
    server.agents = agentapi.Agents(journal or build.DATA / "journal.jsonl", agents)
    server.master = master.Master(server.agents)
    server.files = fileapi.Files(server.agents.write, files)
    server.nexus = nexus or services.Nexus()
    server.audit = audit or auditpulse.Audit()
    server.chat = chat.Chat(chat.Tools(server, PLAIN, inside), brain, memory.Memory((Path(journal).parent if journal else build.DATA) / "memory.json"))
    server.chat.watch = watch.Watch(server.chat, server)
    server.ear = ear.Ear(lambda: [c["name"] for c in server.agents.mine()] + [g["name"] for g in server.map.groups])
    server.ear.lang = lambda: server.chat.lang
    server.mouth = mouth.Mouth()
    server.feeling = feeling.Feeling(mouth=server.mouth)
    server.speaker = speaker.Speaker(lambda: open_in(EDGE, *speaker.arguments(server.address() + "&speaker", server.server_port)))
    server.code = code()
    return server


EDGE, CHROME = r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"


def open_in(browser, *arguments):
    """Starts this browser, or gives None when it is not here."""
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        found = Path(os.environ.get(base, "?"), browser)
        if found.is_file():
            return subprocess.Popen([str(found), *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return None


def open_window(url):
    """Edge first, because only it can speak Azerbaijani; then Chrome, then the default browser."""
    return open_in(EDGE, f"--app={url}") or open_in(CHROME, f"--app={url}") or webbrowser.open(url)


def follow(window, server):
    """Closes AETHER together with its own window, also when the window crashed. `window` is that program's process number."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype, kernel.OpenProcess.argtypes = ctypes.c_void_p, (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
    kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    handle = kernel.OpenProcess(0x00100000, False, window)  # SYNCHRONIZE: only to wait for its end
    if handle:
        kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
    server.shutdown()


def main():
    args = argparse.ArgumentParser(description="AETHER")
    args.add_argument("--root", help="folder the map shows (default: cortex/root.txt, else AETHER itself)")
    args.add_argument("--port", type=int, default=PORT)
    args.add_argument("--no-open", action="store_true", help="only print the address")
    window = os.environ.pop("AETHER_WINDOW", "")  # the process number of AETHER.exe
    for stream in (sys.stdout, sys.stderr):
        if stream:  # a redirected old-code-page console must not crash on "ə"
            stream.reconfigure(errors="replace", encoding="utf-8" if window else None)  # AETHER.exe reads UTF-8
    a = args.parse_args()
    if a.root:
        build.ROOT = Path(a.root).resolve()
    if not build.ROOT.is_dir():
        sys.exit(f"Qovluq tapılmadı: {build.ROOT}")
    token, again = os.environ.pop("AETHER_TOKEN", ""), os.environ.pop("AETHER_AGAIN", "")  # not for the agents started from here
    for left in range(20 if again else 10 if window else 1, 0, -1):  # after a restart, or a window just closed, the port may need a moment
        try:
            server = make(a.port)
            break
        except OSError:
            if left == 1:
                sys.exit(f"{a.port} portu məşğuldur: AETHER artıq işləyir. Əvvəl açıq olanı bağlayın.")
            time.sleep(0.25)
    server.token = token or server.token
    server.map.current()
    server.chat.watch.start()
    url = server.address()
    print(f"AETHER işləyir. Xəritədəki qovluq: {build.ROOT}\n{url}\nBağlamaq üçün bu pəncərəni bağlayın.", flush=True)
    if not a.no_open and not again:
        open_window(url)
    if window.isdigit():
        threading.Thread(target=follow, args=(int(window), server), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.agents.stop_all()
        server.chat.close()
        server.ear.close()
        server.mouth.close()
        server.speaker.close()
    if server.again:
        sys.exit(AGAIN)


def keep():
    """Starts AETHER as a child, and starts it again under the same key when it asks for that."""
    env = {**os.environ, "AETHER_KEEPER": "1", "AETHER_TOKEN": os.environ.get("AETHER_TOKEN") or secrets.token_urlsafe(24)}
    while True:
        child = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), *sys.argv[1:]], env=env)
        while True:
            try:
                done = child.wait()
                break
            except KeyboardInterrupt:  # Ctrl+C reaches the child too: it closes by itself
                continue
        if done != AGAIN:
            sys.exit(done)
        env["AETHER_AGAIN"] = "1"


if __name__ == "__main__":
    main() if os.environ.get("AETHER_KEEPER") else keep()
