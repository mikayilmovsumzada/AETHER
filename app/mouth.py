"""Speaking on this computer: a sentence becomes sound here, the text goes nowhere.

The voices (Etherion, Etherial) are made by OmniVoice taught Azerbaijani (LocalDoc/omnivoice-azerbaijani, CC BY-NC 4.0). The
model, its own Python and the voices are outside this folder, in ~/.aether/voice (app/README.md says how to put them there).
Where they are missing, or the graphics card cannot take them, the page falls back on Edge's voices.
"""
import json
import re
import threading
import time
from pathlib import Path

import ear
import numerals
import tongue
from agentapi import Refused

HOME = Path.home() / ".aether" / "voice"
LONGEST = 1000  # characters said at once, the page sends sentence by sentence
MOST = 64 << 20  # bytes of one sound
AGAIN = 600  # seconds until a model that did not load is tried again
LOAD = 180  # seconds for the first answer: at the start of AETHER three models load at once
FAMILY = ("Etherion", "Etherial")


def version(name):
    return [int(n) for n in re.findall(r"\d+", name)]


class Mouth(ear.Ear):
    """The same kind of helper process as the ear: opened when needed, closed after a quiet while."""

    def __init__(self, home=HOME, command=None):
        self.home, self.failed, self.warm = Path(home), -AGAIN, None  # warm: the process that has loaded its model
        super().__init__(command=command or [str(self.home / "env" / "Scripts" / "python.exe"), "-B", str(Path(__file__).with_name("mouth_worker.py")), str(self.home)])
        self.whole = command is not None  # a pretend one needs no model

    def names(self):
        """The voices that can speak now, the newest version of each first."""
        if time.monotonic() - self.failed < AGAIN or not (self.whole or (self.home / "model" / "model.safetensors").is_file() and Path(self.command[0]).is_file()):
            return []
        try:
            found = [p.stem for p in (self.home / "voices").glob("*.pt")]
        except OSError:
            return []
        return sorted(found, key=lambda n: (FAMILY.index(n.split()[0]) if n.split()[0] in FAMILY else 9, [-v for v in version(n)], n))

    def wake(self):
        voices = self.names()
        cold = super().wake()["cold"] if voices else False
        if cold:  # an empty order is answered as soon as the model is there
            threading.Thread(target=self.load, daemon=True).start()
        return {"voices": voices, "cold": cold, "loading": self.loading()}

    def load(self):
        try:
            self.order({})
        except Refused:
            pass

    def loading(self):
        return self.process is not None and self.process.poll() is None and self.process is not self.warm

    def look(self):
        return {"voices": self.names(), "loading": self.loading()}

    def say(self, body):
        """One sentence as a WAV file."""
        text, name, metal = body.get("text"), body.get("name"), body.get("metal", False)
        if not isinstance(text, str) or not text.strip() or type(metal) is not bool:
            raise Refused("bad_request", "Oxunacaq mətn yoxdur.")
        if not isinstance(name, str) or name not in self.names():
            raise Refused("no_voice", "Belə səs yoxdur.")
        lang = body.get("lang", "az")
        if lang not in tongue.LANGS:
            raise Refused("bad_request", "Belə dil yoxdur.")
        # Azerbaijani numbers become words here; the phonemes in brackets keep their digits.
        words = lambda t, code: "".join(p if p.startswith("[") and tongue.phones(p) else re.sub(r"^(\s*)(.*?)(\s*)$", lambda m: m[1] + numerals.spoken(m[2]) + m[3], p, flags=re.S) for p in re.split(r"(\[[A-Z0-2 ]+\])", t)) if code == "az" else numerals.turkish(t) if code == "tr" else t  # the voice reads the numbers of the other languages itself
        said = [(words(t, code), code) for t, code in tongue.parts(" ".join(text[:LONGEST].split()), lang)]
        if not said:
            raise Refused("bad_request", "Oxunacaq mətn yoxdur.")
        what = {"text": said[0][0], **({"lang": said[0][1]} if said[0][1] != "az" else {})} if len(said) == 1 else {"parts": said}
        return self.order({**what, "voice": name, "metal": metal})

    def finish(self, raw, metal):
        """A sound made elsewhere (16 bit, 24000 a second) as a WAV file like our own: the same loudness and robotic effect."""
        return self.order({"pcm": len(raw), "metal": metal}, raw)

    def order(self, what, raw=b""):
        line = json.dumps(what).encode() + b"\n" + raw
        with self.lock:
            self.open()
            process = self.process
            watch = threading.Timer(LOAD if process is not self.warm else ear.WAIT, process.kill)
            watch.daemon = True
            watch.start()
            try:
                process.stdin.write(line)
                process.stdin.flush()
                got = json.loads(process.stdout.readline())
                self.warm = process
                size = got.get("size", 0)
                sound = process.stdout.read(size) if 0 < size <= MOST else b""
                if "error" not in got and (not size or len(sound) != size):
                    raise ValueError
            except (OSError, ValueError):
                self.end()
                raise Refused("no_mouth", "Lokal səs cavab vermədi.") from None
            finally:
                watch.cancel()
            if got.get("error") == "missing":  # without the model the process is of no use
                self.failed = time.monotonic()
                self.end()
        if "error" in got:
            raise Refused("no_mouth", "Lokal səs açılmadı." if got["error"] == "missing" else "Bu cümlə oxunmadı.")
        return sound
