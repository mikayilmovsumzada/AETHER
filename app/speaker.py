"""The spoken Azerbaijani for a window that has none of its own.

Only Edge has the Azerbaijani voices, and AETHER's own window (WebView2) is not given them. So an Edge without a window sits
behind it: it opens /speaker, takes what to say from here (`next`) and reports every word (`tell`), and the page moves the lips
by that (`since`). It starts when first needed and closes after some quiet minutes.
"""
import os
import subprocess
import threading
import time
from pathlib import Path

from agentapi import Refused
from tongue import LANGS

IDLE = 300  # seconds of silence after which Edge is closed
START = 12  # seconds to wait for Edge and its list of voices
HOLD = 20  # seconds a waiting question is kept open
LONGEST = 2000  # letters in one piece
KEPT = 400
TOLD = {"start", "word", "end", "error"}
HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home(), "AETHER")  # not in AETHER's own folder: AuditPulse watches that

PAGE = """<!doctype html><html lang="az"><meta charset="utf-8"><title>AETHER</title><script>
const api = async (path, body) => { const r = await fetch("/api/" + path, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); if (!r.ok) throw 0; return r.json(); };
const tell = (o) => { sent = sent.then(() => api("speaker", { tell: o })).catch(() => {}); };
const plain = (s) => s.toLowerCase().replace(/\\u0259/g, "e"); let sent = Promise.resolve(), line = [], now = null;
const voices = (lang = "az") => speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith(lang));
// One after another. The voice comes from the internet, so an utterance that failed before its first word is tried again.
const next = () => {
  if (now || !line.length) return; const j = now = line.shift(); let begun = false, u = null, watch = 0;
  const over = (ev, why = "") => { clearTimeout(watch); if (now !== j) return; now = null; if (ev === "error" && !begun && (j.tries = (j.tries || 0) + 1) < 3) { line.unshift(j); setTimeout(next, 250); return; } tell({ id: j.id, ev, why }); next(); };
  const all = voices(j.lang), v = all.find((x) => plain(x.name).includes(plain(j.name))) || all[0]; if (!v) return over("error", "no voice");
  u = j.u = new SpeechSynthesisUtterance(j.text); u.voice = v; u.lang = v.lang; u.rate = 1.05;
  u.onstart = () => { clearTimeout(watch); if (now === j && !j.told) { j.told = true; tell({ id: j.id, ev: "start" }); } };
  u.onboundary = (e) => { if (now !== j || e.name && e.name !== "word") return; begun = true; tell({ id: j.id, ev: "word", at: e.charIndex }); };
  u.onend = () => over("end"); u.onerror = (e) => over(["interrupted", "canceled"].includes(e.error) && !j.late ? "end" : "error", j.late ? "late" : e.error);
  watch = setTimeout(() => { j.late = true; speechSynthesis.cancel(); setTimeout(() => over("error", "late"), 500); }, 8000);
  speechSynthesis.speak(u);
};
const hush = () => { line = []; const j = now; now = null; speechSynthesis.cancel(); if (j) tell({ id: j.id, ev: "end" }); };
(async () => {
  for (let k = 0; k < 60 && !voices().length; k++) await new Promise((r) => setTimeout(r, 150));
  tell({ ready: voices().length });
  for (let after = 0, lost = 0; lost < 5;) {
    try { const got = await api("speaker?next=" + after); lost = 0; after = got.at; for (const j of got.todo) j.hush ? hush() : line.push(j); next(); }
    catch { lost++; await new Promise((r) => setTimeout(r, 400)); }
  }
  close();
})();
</script></html>"""


class Speaker:
    def __init__(self, start):
        self.start = start  # opens the page in an Edge without a window; None when Edge is not here
        self.news = threading.Condition()
        self.process = self.timer = None
        self.closed = False
        self.todo, self.said, self.asked, self.at, self.ready = [], [], 0, 0, None

    def alive(self):
        return self.process is not None and self.process.poll() is None

    def wake(self):
        """Starts Edge when it is not there, waits for its voices and says from where to follow the news."""
        with self.news:
            if self.closed:
                raise Refused("closed", "AETHER bağlanır.")
            if not self.alive():
                self.todo, self.asked, self.ready = [], 0, None
                try:
                    self.process = self.start()
                except OSError:
                    self.process = None
            if self.process:
                self.news.wait_for(lambda: self.ready is not None or self.closed or not self.alive(), START)
            if not self.ready or not self.alive():
                self.end()
                raise Refused("no_voice", "Azərbaycan səsi açılmadı: Microsoft Edge və internet lazımdır.")
            self.rest_later()
            return {"at": self.at}

    def say(self, body):
        number, text, name = body.get("id"), body.get("text"), body.get("name")
        if type(number) is not int or not 0 < number < 10**15 or not isinstance(text, str) or not 0 < len(text) <= LONGEST or not isinstance(name, str) or len(name) > 40:
            raise Refused("bad_text", "Bu mətni oxumaq olmur.")
        with self.news:
            if not self.ready or not self.alive():
                raise Refused("no_voice", "Azərbaycan səsi bağlıdır.")
            self.put({"id": number, "text": text, "name": name, **({"lang": body["lang"]} if body.get("lang") in LANGS else {})})
        return {"ok": True}

    def hush(self):
        with self.news:
            if self.ready and self.alive():
                self.put({"hush": True})
        return {"ok": True}

    def put(self, job):
        self.asked += 1
        self.todo = [*self.todo, (self.asked, job)][-KEPT:]
        self.rest_later()
        self.news.notify_all()

    def next(self, after):
        """For Edge: what is to be said after number `after`. Waits when there is nothing."""
        with self.news:
            self.news.wait_for(lambda: self.asked > after or self.closed, HOLD)
            if self.closed:
                raise Refused("closed", "AETHER bağlanır.")
            jobs = [job for n, job in self.todo if n > after]
            if any("hush" in job for job in jobs):  # nothing before the last silence is said any more
                jobs = jobs[max(k for k, job in enumerate(jobs) if "hush" in job):]
            return {"at": self.asked, "todo": jobs}

    def tell(self, told):
        """From Edge: its voices are there, or how far an utterance is."""
        if not isinstance(told, dict):
            raise Refused("bad", "Sorğu oxunmadı.")
        with self.news:
            if type(told.get("ready")) is int:
                self.ready = told["ready"] > 0
            elif told.get("ev") in TOLD and type(told.get("id")) is int:
                self.at += 1
                at = told.get("at")
                self.said = [*self.said, (self.at, {"id": told["id"], "ev": told["ev"], "at": at if type(at) is int else 0})][-KEPT:]
                self.rest_later()
            self.news.notify_all()
        return {"ok": True}

    def since(self, after):
        """For the page: what was heard from Edge after number `after`. Waits when there is nothing."""
        with self.news:
            end = time.monotonic() + HOLD
            while self.at <= after and self.alive() and not self.closed and time.monotonic() < end:
                self.news.wait(1)  # looks once a second whether Edge is still there
            return {"at": self.at, "said": [e for n, e in self.said if n > after], "alive": self.alive() and not self.closed}

    def rest_later(self):
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(IDLE, self.rest)
        self.timer.daemon = True
        self.timer.start()

    def rest(self):
        with self.news:
            self.end()
            self.news.notify_all()

    def end(self):
        process, self.process, self.ready = self.process, None, None
        if process is None or process.poll() is not None:
            return
        try:  # Edge is several processes; these are the ones started here, under its own profile
            subprocess.run([str(Path(os.environ["SystemRoot"], "System32", "taskkill.exe")), "/PID", str(process.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=5)
        except (KeyError, OSError, subprocess.SubprocessError):
            process.kill()

    def close(self):
        if self.timer:
            self.timer.cancel()
        with self.news:
            self.closed = True
            self.end()
            self.news.notify_all()


def arguments(url, port):
    # A profile for each AETHER: a second Edge with the same one would only hand the page over and end.
    return [f"--user-data-dir={HOME / f'speaker-{port}'}", "--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync",
            "--autoplay-policy=no-user-gesture-required", url]
