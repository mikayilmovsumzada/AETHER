"""Sentences with a feeling: ElevenLabs says them, everything else stays with the voices of this computer (app/mouth.py).

The brain marks such a passage `⟦qorxu⟧ ... ⟦/⟧` (app/chat.py). Only the marked text leaves this computer, and only when the person
has put in an API key of their own and left the switch on. The key is kept in ~/.aether/voice, locked by Windows to this user; it is
never given back to the page. Whatever goes wrong here, the page lets the local voice say the sentence.
"""
import base64
import ctypes
import io
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

import ready
from tongue import LANGS
from agentapi import SECRET, Refused

HOME = Path.home() / ".aether" / "voice"
URL = "https://api.elevenlabs.io/v1/text-to-dialogue?output_format=pcm_24000"  # Eleven v4 speaks only through this one
RATE = 24000  # the same as the voices of this computer, so that their effect fits
MODEL, VOICE = "eleven_v4", "IVMbfLv3KqUc4qDj6Yif"  # Abbas, from ElevenLabs' voice library: speaks for Etherion until Etherion has a voice there
FAMILY = ("Etherion", "Etherial")
LONGEST = 500  # characters of one passage
PAUSE = 5  # seconds before a busy ElevenLabs is asked again
DAY = 3000  # characters in a day: a brain that marks everything must not empty the account
WAIT, MOST = 40, 16 << 20  # seconds, bytes of one sound
NEAR = 1.5  # seconds to find out whether ElevenLabs can be reached
AGAIN = 300  # seconds without asking after the key or the credits were refused
# What the brain writes and what the voice is told. The names are single words in plain letters.
MOODS = {
    "qorxu": "[terrified] [trembling voice]", "stress": "[nervous] [breathless]", "heyecan": "[excited]", "sevinc": "[happy]", "keder": "[sad]", "aglamaq": "[crying]",
    "qezeb": "[angry]", "teeccub": "[surprised]", "yorgun": "[tired]", "mehriban": "[warmly]", "gulus": "[laughs]", "picilti": "[whispers]", "qisqiriq": "[shouting]",
}
KEY, VOICE_ID = re.compile(r"[A-Za-z0-9_-]{20,200}"), re.compile(r"[A-Za-z0-9]{15,40}")
# Said by our own voice for its copy at ElevenLabs, which wants one to two minutes in one even tone.
SAMPLE = """Salam, mən sizin köməkçinizəm. Bu gün fayllarınıza baxdım, hər şey qaydasındadır.
Səhər hava sərin idi, günorta isə günəş çıxdı və küçələr yavaş-yavaş isindi.
Dağların ətəyində kiçik bir kənd var, orada insanlar bir-birini yaxşı tanıyır.
Çay süfrəsində oturub uzun-uzadı söhbət etmək burada köhnə adətdir.
İstəsəniz, əvvəlcə planı birlikdə nəzərdən keçirək, sonra işə başlayaq.
Dünən axşam kitabxanadan maraqlı bir kitab götürdüm və gecəyə qədər oxudum.
Dənizin səsi uzaqdan eşidilir, külək isə ağacların yarpaqlarını tərpədir.
Hər yeni gün öyrənmək üçün bir fürsətdir, tələsməyə ehtiyac yoxdur.
Bağdakı alma ağacları bu il çox bar verib, qonşular da kömək etməyə gəldi.
Yol uzun olsa da, yoldaşlarla birgə getmək həmişə daha asan görünür.
Bu məsələni sakit başla düşünək, çünki düzgün qərar vaxt tələb edir.
Köhnə saat divarda asılıb və hər saatın başında yavaşca zəng çalır.
Şəhərin mərkəzində geniş bir meydan var, axşamlar orada musiqi səslənir.
Sizə lazım olan hər şeyi hazırladım, qalanını sabah davam etdirərik.""".split("\n")


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def windows(raw, name):
    """CryptProtectData or CryptUnprotectData: only this Windows user can open what it locks."""
    crypt, kernel = ctypes.WinDLL("crypt32"), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    held, out = ctypes.create_string_buffer(raw, len(raw)), Blob()
    work = getattr(crypt, name)
    work.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Blob)]
    if not work(ctypes.byref(Blob(len(raw), ctypes.addressof(held))), None, None, None, None, 1, ctypes.byref(out)):  # 1: without a window
        raise OSError(name)
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


class Still(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None  # the key goes to this one address and nowhere else


def post(url, headers, body):
    with urllib.request.build_opener(Still).open(urllib.request.Request(url, body, headers), timeout=WAIT) as r:
        return r.read(MOST + 1)


def reach():
    """Whether ElevenLabs can be reached now. Looking a name up has no time limit of its own, so it is done aside."""
    met = threading.Event()

    def knock():
        try:
            socket.create_connection(("api.elevenlabs.io", 443), NEAR).close()
            met.set()
        except OSError:
            pass
    work = threading.Thread(target=knock, daemon=True)
    work.start()
    work.join(NEAR)
    return met.is_set()


def wav(raw):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(raw[:len(raw) // 2 * 2])
    return out.getvalue()


class Feeling:
    def __init__(self, home=HOME, ask=post, mouth=None, reach=reach):
        self.mouth = mouth  # the voices of this computer: they give the effect and the sample
        self.file, self.ask, self.lock = Path(home) / "elevenlabs.json", ask, threading.Lock()
        self.until, self.why = 0, None  # not asked before then, and the reason
        self.today, self.used = "", 0
        self.reach, self.ready = reach, ready.Ready(home)
        self.making, self.trouble = None, ""  # the thread that makes the ready sentences, and why it stopped

    def load(self):
        try:
            got = json.loads(self.file.read_text(encoding="utf-8"))
            return got if isinstance(got, dict) else {}
        except (OSError, ValueError):
            return {}

    def keep(self, data):
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            new = self.file.with_suffix(".tmp")
            new.write_text(json.dumps(data), encoding="utf-8")
            new.replace(self.file)
        except OSError:
            raise Refused("not_saved", "Ayar yazılmadı.") from None

    def key(self, data):
        try:
            return windows(base64.b64decode(data["key"]), "CryptUnprotectData").decode("ascii")
        except (KeyError, TypeError, ValueError, OSError):
            return ""

    def state(self):
        data = self.load()
        key = bool(self.key(data))
        own = [f for f in FAMILY if f in self.own(data)]
        kept = {f: len(ready.ALL) - len(self.ready.missing(v)) for f in FAMILY if (v := self.voice(data, f))}
        return {"key": key, "on": key and data.get("on") is True, "own": own, "voices": [f for f in FAMILY if f in own or f == "Etherion"],
                "ready": {"kept": kept, "all": len(ready.ALL), "busy": self.busy(), "why": self.trouble}}

    def busy(self):
        return self.making is not None and self.making.is_alive()

    def voice(self, data, family):
        """The id at ElevenLabs that speaks for this voice, or nothing."""
        return self.own(data).get(family) or (VOICE if family == "Etherion" else "")

    def own(self, data):
        """The voices the person made at ElevenLabs: {"Etherion": id}."""
        got = data.get("voices")
        return {f: v for f, v in got.items() if f in FAMILY and isinstance(v, str) and VOICE_ID.fullmatch(v)} if isinstance(got, dict) else {}

    def change(self, body):
        """The person's key in or out (null), the switch, or the id of a voice made there (null: none)."""
        with self.lock:
            data = self.load()
            if "key" in body:
                if body["key"] is None:
                    data = {"voices": self.own(data)} if self.own(data) else {}
                else:
                    key = body["key"].strip() if isinstance(body["key"], str) else ""
                    if not KEY.fullmatch(key):
                        raise Refused("bad_key", "Bu, ElevenLabs açarına oxşamır.")
                    try:
                        data = {**data, "key": base64.b64encode(windows(key.encode(), "CryptProtectData")).decode(), "on": True}
                    except OSError:
                        raise Refused("not_saved", "Windows açarı qoruya bilmədi, ona görə yazılmadı.") from None
                self.until = 0
            elif body.get("family") in FAMILY and "voice" in body:
                voice = body["voice"].strip() if isinstance(body["voice"], str) else body["voice"]
                if voice is not None and not (isinstance(voice, str) and VOICE_ID.fullmatch(voice)):
                    raise Refused("bad_voice", "Bu, ElevenLabs səs ID-sinə oxşamır.")
                data["voices"] = {f: v for f, v in {**self.own(data), body["family"]: voice}.items() if v}
            elif type(body.get("on")) is bool:
                data["on"] = body["on"]
            else:
                raise Refused("bad_request", "Sorğu oxunmadı.")
            self.keep(data)
        return self.state()

    def sample(self, name):
        """The voice of this computer, plain and without the effect, as a file the person can make its copy from at ElevenLabs."""
        parts = []
        for line in SAMPLE:
            with wave.open(io.BytesIO(self.mouth.say({"text": line, "name": name, "metal": False}))) as w:
                parts += [w.readframes(w.getnframes()), bytes(RATE)]  # half a second of silence between them
        path = self.file.with_name(f"{name.split()[0]}-numune.wav")
        try:
            path.write_bytes(wav(b"".join(parts)))
        except OSError:
            raise Refused("not_saved", "Fayl yazılmadı.") from None
        return {"path": str(path), "seconds": round(sum(map(len, parts)) / 2 / RATE)}

    def live(self):
        """Whether ElevenLabs would say a sentence now."""
        data = self.load()
        full = self.today == time.strftime("%Y-%m-%d") and self.used > DAY - 100
        return data.get("on") is True and bool(self.key(data)) and time.monotonic() >= self.until and not full and self.reach()

    def lead(self, mood, said):
        """A ready sentence to begin an answer with, when ElevenLabs cannot say one (`said`: the person's words in plain letters)."""
        got = self.ready.pick(self.voice(self.load(), "Etherion"), mood, said)
        return got if got and not self.live() else ""

    def prepare(self, family):
        """Makes the ready sentences that are not kept yet. The person asks for it, so the limit of the day does not count."""
        data = self.load()
        key, voice = self.key(data), self.voice(data, family) if family in FAMILY else ""
        if not key:
            raise Refused("off", "Əvvəlcə ElevenLabs açarını yazın.")
        if not voice:
            raise Refused("no_voice", "Bu səs üçün ElevenLabs səsi qoşulmayıb.")
        with self.lock:
            if not self.busy():
                self.trouble = ""
                self.making = threading.Thread(target=self.make, args=(key, voice, family), daemon=True)
                self.making.start()
        return self.state()

    def make(self, key, voice, family):
        failed = 0
        for mood, text in self.ready.missing(voice):
            for turn in range(3):
                try:
                    self.ready.put(voice, mood, text, self.fetch(key, voice, f"{MOODS[mood]} {text}", family))
                    failed = 0
                    break
                except OSError:
                    self.trouble = "Səs yazılmadı, diskə baxın."
                    return
                except Refused as e:
                    if e.code == "busy" and turn < 2:
                        time.sleep(PAUSE)
                        continue
                    self.trouble, failed = e.message, failed + 1
                    if e.code in ("bad_key", "credits", "bad_voice", "offline") or failed > 2:
                        return  # the next ones would fail too; what is made stays
                    break

    def do(self, body):
        if "sample" in body:
            return self.sample(body["sample"])
        if "ready" in body:
            return self.prepare(body["ready"])
        return self.change(body) if body else self.state()

    def say(self, body):
        """One passage as a WAV file."""
        text, mood, metal, name = body.get("text"), body.get("mood"), body.get("metal") is True, body.get("name")
        family = name.split()[0] if isinstance(name, str) and name.strip() else "Etherion"
        if not isinstance(text, str) or not text.strip() or mood not in MOODS:
            raise Refused("bad_request", "Oxunacaq mətn yoxdur.")
        lang = body.get("lang", "az") if body.get("lang", "az") in LANGS else "az"
        text = " ".join(re.sub(r"[\[\]]", " ", text).split())  # brackets are orders to this voice
        if len(text) > LONGEST:
            raise Refused("too_long", "Emosiyalı mətn çox uzundur.")
        if SECRET.search(text):
            raise Refused("secret", "Açara oxşayan mətn internetə göndərilmir.")
        data = self.load()
        voice = self.voice(data, family)
        if voice and (kept := self.ready.get(voice, mood, text)):  # nothing is sent, the switch and the key are not needed
            return self.dress(kept, metal)
        key = self.key(data) if data.get("on") is True else ""
        if not key:
            raise Refused("off", "Emosiyalı səs qoşulmayıb.")
        if not voice:
            raise Refused("no_voice", f"{family} üçün ElevenLabs səsi qoşulmayıb.")
        said = f"{MOODS[mood]} {text}"
        with self.lock:
            if time.monotonic() < self.until:
                raise Refused(*self.why)
            today = time.strftime("%Y-%m-%d")
            if today != self.today:
                self.today, self.used = today, 0
            if self.used + len(said) > DAY:
                raise Refused("day", "Emosiyalı səsin bugünkü həddi doldu, qalanını lokal səs deyir.")
            self.used += len(said)
        return self.dress(self.fetch(key, voice, said, family, lang), metal)

    def fetch(self, key, voice, said, family, lang="az"):
        """The sound of one passage from ElevenLabs."""
        try:
            made = self.ask(URL, {"xi-api-key": key, "Content-Type": "application/json", "Accept": "*/*"},
                            json.dumps({"inputs": [{"text": said, "voice_id": voice}], "model_id": MODEL, "language_code": lang}).encode())
        except urllib.error.HTTPError as e:
            try:
                empty = b"quota_exceeded" in e.read(5000)  # used up credits come as 401, like a wrong key
            except (OSError, ValueError, AttributeError):
                empty = False
            e.close()
            if e.code in (401, 402, 403) or empty:
                self.why = ("bad_key", "ElevenLabs açarı qəbul etmədi: açarı və onun icazələrini yoxlayın.") if e.code != 402 and not empty else ("credits", "ElevenLabs krediti bitib: kredit yenilənəndə və ya artırılanda davam edin.")
                self.until = time.monotonic() + AGAIN
                raise Refused(*self.why) from None
            if e.code in (400, 404, 422) and voice != VOICE:
                raise Refused("bad_voice", f"ElevenLabs bu səsi oxutmadı ({e.code}): səs ID-sini yoxlayın.") from None
            raise Refused("busy" if e.code == 429 else "eleven", "ElevenLabs hazırda məşğuldur." if e.code == 429 else f"ElevenLabs bu cümləni oxumadı ({e.code}).") from None
        except (OSError, ValueError):
            raise Refused("offline", "ElevenLabs cavab vermədi, internetə baxın.") from None
        if not made or len(made) > MOST:
            raise Refused("eleven", "ElevenLabs səs göndərmədi.")
        return made

    def dress(self, made, metal):
        try:
            return self.mouth.finish(made, metal) if self.mouth else wav(made)
        except Refused:
            return wav(made)  # without the effect, but said
