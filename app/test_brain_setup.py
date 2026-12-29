"""Putting the local brain in its place, with small pretend files:  python -B -m unittest app.test_brain_setup"""
import hashlib
import io
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from app import brain_setup as setup
from app import server


def packed(**files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name.replace("__", "-") + ".exe", text)
    return out.getvalue()


class Shop(BaseHTTPRequestHandler):
    def do_GET(self):
        s, body = self.server, self.server.files[self.path]
        have = int(self.headers.get("Range", "bytes=0-")[6:-1])
        s.asked.append((self.path, have))
        self.send_response(206 if have and s.ranges else 200)
        body = body[have:] if s.ranges else body
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body[:s.cut.pop(0)] if s.cut else body)

    def log_message(self, *a):
        pass


class SetupTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name, "yeni", "brain")
        self.shop = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
        self.shop.files = {"/a.zip": packed(llama__server="engine"), "/b.zip": packed(cuda="card"), "/g.gguf": b"gemma" * 1000}
        self.shop.asked, self.shop.cut, self.shop.ranges = [], [], True
        threading.Thread(target=self.shop.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.shop.server_close)
        self.addCleanup(self.shop.shutdown)
        a, b, g = (self.item(p) for p in self.shop.files)
        for name, value in {"CUDA": [a, b], "CPU": [a], "GEMMA": g, "PAUSE": 0, "TRIES": 2, "card": lambda: ("RTX", 600), "works": lambda e: True}.items():
            patch = mock.patch.object(setup, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def item(self, path):
        body = self.shop.files[path]
        return f"http://127.0.0.1:{self.shop.server_port}{path}", len(body), hashlib.sha256(body).hexdigest()

    def run_it(self, **more):
        said = []
        setup.run(self.home, **{"yes": True, **more}, say=lambda *a, **k: said.append(" ".join(a)))
        return "\n".join(said)

    def test_same_places_as_the_app(self):
        local = server.chat.local
        self.assertEqual((setup.HOME, setup.MODEL), (local.HOME, local.MODELS["gemma"][1]))

    def test_everything_from_nothing(self):
        self.assertIn("Hazırdır", self.run_it())
        self.assertEqual(server.chat.local.there(self.home), ["gemma"])
        self.assertTrue((self.home / "engine" / "cuda.exe").is_file())
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["engine", "models"])
        self.shop.asked.clear()
        self.run_it()
        self.assertEqual(self.shop.asked, [])  # nothing is downloaded twice

    def test_processor_only(self):
        for gpu in (None, ("GTX", setup.DRIVER - 1)):
            with mock.patch.object(setup, "card", lambda: gpu):
                self.assertEqual(setup.need(self.home, gpu)[0], setup.CPU)
        with mock.patch.object(setup, "card", lambda: None):
            self.assertIn("yavaş", self.run_it())
        self.assertFalse((self.home / "engine" / "cuda.exe").exists())

    def test_goes_on_after_a_cut(self):
        for ranges in (True, False):
            with self.subTest(ranges=ranges):
                self.shop.ranges, self.shop.cut = ranges, [1200]
                self.shop.asked.clear()
                target = self.home / f"g{ranges}"
                self.home.mkdir(parents=True, exist_ok=True)
                setup.fetch(*setup.GEMMA, target, lambda *a, **k: None)
                self.assertEqual(target.read_bytes(), self.shop.files["/g.gguf"])
                self.assertEqual([have for _, have in self.shop.asked], [0, 1200])

    def test_gives_up_without_internet_and_keeps_the_part(self):
        self.home.mkdir(parents=True)
        part = self.home / "g.part"
        part.write_bytes(b"gemma")
        with self.assertRaisesRegex(setup.Stop, "davam edəcək"):
            setup.fetch("http://127.0.0.1:1/g", *setup.GEMMA[1:], self.home / "g", lambda *a, **k: None)
        self.assertEqual(part.read_bytes(), b"gemma")

    def test_a_changed_file_is_not_used(self):
        self.shop.files["/a.zip"] = b"x" * len(self.shop.files["/a.zip"])
        with self.assertRaisesRegex(setup.Stop, "gözlənilən"):
            self.run_it()
        self.assertEqual(server.chat.local.there(self.home), [])
        self.assertFalse((self.home / "engine").exists())

    def test_what_is_there_is_not_touched(self):
        (self.home / "engine").mkdir(parents=True)
        mine = self.home / "engine" / "mine.txt"
        mine.write_text("x")
        with self.assertRaisesRegex(setup.Stop, "boş deyil"):
            self.run_it()
        mine.rename(self.home / "mine.txt")
        (self.home / "models").mkdir()
        other = self.home / "models" / setup.MODEL
        other.write_text("other")
        with self.assertRaisesRegex(setup.Stop, "ölçüsü"):
            self.run_it()
        self.assertEqual((other.read_text(), self.shop.asked), ("other", []))

    def test_asks_first_and_checks_the_room(self):
        with self.assertRaisesRegex(setup.Stop, "Heç nə"):
            self.run_it(yes=False, ask=lambda q: "yox")
        with mock.patch.object(setup.shutil, "disk_usage", return_value=mock.Mock(free=1000)), self.assertRaisesRegex(setup.Stop, "yer çatmır"):
            self.run_it()
        self.assertEqual((self.shop.asked, self.home.exists()), ([], False))

    def test_says_when_the_engine_does_not_start(self):
        with mock.patch.object(setup, "works", lambda e: False), self.assertRaisesRegex(setup.Stop, "Visual C"):
            self.run_it()


if __name__ == "__main__":
    unittest.main()
