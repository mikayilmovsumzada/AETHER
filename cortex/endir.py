"""Xəritədən endirmə: bir faylı olduğu kimi, bir qovluğu isə ZIP kimi verir.

izle.py bunu öz içində başladır. Yalnız bu kompüterdən (127.0.0.1) və yalnız xəritənin içindəki açarla işləyir.
Yalnız xəritədə görünən fayllar verilir, sirr faylları və bazalar heç vaxt verilmir. Heç nə dəyişdirilmir.

  /f/<fayl>?k=<açar>     faylı endirir
  /z/<qovluq>?k=<açar>   qovluğu ZIP edib endirir
  /ok.js?k=<açar>        səhifə endirmənin işlədiyini bununla bilir
"""
import hmac
import shutil
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import build

HOST = "127.0.0.1"
PACK = build.TEXT | {"svg", "csv", "log", "bat"}  # worth compressing; pictures, videos and Office files already are


def offered(folder=None):
    """Files that may leave: what the map shows, minus the closed ones. Nothing else can be asked for."""
    files = [f["p"] for f in build.scan() if not build.CLOSED.search(f["p"])]
    return files if not folder else [p for p in files if p.startswith(folder + "/")]


class Chunks:
    """Lets zipfile write straight to the browser, so a big folder needs no temporary file."""

    def __init__(self, out):
        self.out, self.held = out, bytearray()

    def write(self, data):
        self.held += data
        if len(self.held) >= 262_144:
            self.flush()
        return len(data)

    def flush(self):
        if self.held:
            self.out.write(b"%x\r\n%b\r\n" % (len(self.held), bytes(self.held)))
            self.held.clear()

    def end(self):
        self.flush()
        self.out.write(b"0\r\n\r\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *_):  # pythonw has no console to write to
        pass

    def refuse(self, code, text):
        body = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def attach(self, name, kind="application/octet-stream"):
        plain = "".join(c if 32 <= ord(c) < 127 and c not in '"\\%' else "_" for c in name)
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Disposition", f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")

    def do_GET(self):
        url = urlsplit(self.path)
        given = parse_qs(url.query).get("k", [""])[0]
        # The Host check stops other sites from reaching this address under their own name.
        if self.headers.get("Host") != f"{HOST}:{build.PORT}" or not hmac.compare_digest(given.encode(), build.local_key().encode()):
            return self.refuse(403, "Bu ünvan yalnız CORTEX səhifəsindən açılır.")
        if url.path == "/ok.js":
            body = b"window.brainFiles=1;"
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return None if self.command == "HEAD" else self.wfile.write(body)
        what, path = url.path[:3], unquote(url.path[3:]).strip("/")
        if what == "/f/" and path in offered():
            return self.send_one(path)
        if what == "/z/":
            files = offered(path)
            if files:
                return self.send_folder(path, files)
        return self.refuse(404, "Bu fayl və ya qovluq yoxdur, ya da endirməyə bağlıdır.")

    do_HEAD = do_GET

    def send_one(self, path):
        try:
            f = Path(build.ROOT, path).open("rb")
        except OSError:
            return self.refuse(404, "Fayl oxunmadı, bəlkə indicə silinib və ya başqa proqramda açıqdır.")
        with f:
            left = f.seek(0, 2)
            f.seek(0)
            self.attach(path.rsplit("/", 1)[-1])
            self.send_header("Content-Length", str(left))
            self.end_headers()
            while left and self.command != "HEAD":
                part = f.read(min(left, 1 << 20))
                if not part:  # the file became shorter: end the connection, so the browser reports it
                    self.close_connection = True
                    break
                self.wfile.write(part)
                left -= len(part)

    def send_folder(self, folder, files):
        name = folder.rsplit("/", 1)[-1] or build.ROOT.name
        self.attach(name + ".zip", "application/zip")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        if self.command == "HEAD":
            return
        out = Chunks(self.wfile)
        missed = []
        with zipfile.ZipFile(out, "w", strict_timestamps=False) as z:
            for p in files:
                inside = f"{name}/{p[len(folder) + 1:] if folder else p}"
                squeeze = zipfile.ZIP_DEFLATED if build.ext(p) in PACK else zipfile.ZIP_STORED
                try:
                    src = Path(build.ROOT, p).open("rb")
                except OSError:
                    missed.append(p)
                    continue
                with src:
                    info = zipfile.ZipInfo.from_file(Path(build.ROOT, p), inside, strict_timestamps=False)
                    info.compress_type = squeeze
                    with z.open(info, "w", force_zip64=info.file_size > 1 << 30) as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
            if missed:
                z.writestr(f"{name}/OXUNMAYAN FAYLLAR.txt", "Bu fayllar oxunmadı və ZIP-ə düşmədi:\r\n" + "\r\n".join(missed))
        out.end()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows "reuse" would let another program share the address

    def handle_error(self, *_):  # a cancelled download is not a fault
        pass


def start():
    """Runs beside the watcher; returns the server or raises OSError when the address is taken."""
    server = Server((HOST, build.PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    start()
    threading.Event().wait()
