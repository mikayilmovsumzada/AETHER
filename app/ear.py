"""Hearing: the person's speech becomes text on this computer. The sound goes nowhere and is not kept.

faster-whisper runs in a process of its own (ear_worker.py), started when the microphone is first used and closed after
a quiet while, because its model takes memory.
"""
import io
import json
import subprocess
import sys
import threading
import wave
from pathlib import Path

from agentapi import Refused

RATE = 16000
LONGEST = 40  # seconds of one utterance
MOST = LONGEST * RATE * 2 + 1024
IDLE = 600  # seconds until the model is put away
WAIT = 60  # seconds for one answer, the first one loads the model
NAMES = ["AETHER", "IDENTITY", "NexusWeb", "NEXUS", "CORTEX", "AuditPulse", "ContextPulse", "Etherion", "Etherial", "Codex", "Claude", "karusel", "agent"]


class Ear:
    def __init__(self, names=lambda: [], command=None):
        self.lang = lambda: "az"  # the language of the conversation
        self.told = names  # the person's own projects and agents, so that they are recognised
        self.command = command or [sys.executable, "-B", str(Path(__file__).with_name("ear_worker.py"))]
        self.lock = threading.Lock()
        self.process = self.timer = None

    def open(self):
        if self.process is None or self.process.poll() is not None:
            try:
                self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                self.process = None
                raise Refused("no_ear", "Səs tanıma başlamadı.") from None
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(IDLE, self.rest)
        self.timer.daemon = True
        self.timer.start()

    def wake(self):
        """Loads the model before the first word. Says whether it still has to load, which takes some seconds."""
        if not self.lock.acquire(blocking=False):
            return {"cold": False}  # at work, perhaps still loading for its first sentence: who only asks must not wait for that
        try:
            cold = self.process is None or self.process.poll() is not None
            self.open()
        finally:
            self.lock.release()
        return {"cold": cold}

    def hear(self, raw):
        try:
            with wave.open(io.BytesIO(raw or b"")) as w:
                if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2) or not 0 < w.getnframes() <= LONGEST * RATE:
                    raise ValueError
                sound = w.readframes(w.getnframes())
        except (wave.Error, EOFError, ValueError):
            raise Refused("bad_sound", "Səs oxunmadı.") from None
        head = json.dumps({"size": len(sound), "lang": self.lang(), "names": ", ".join(dict.fromkeys(NAMES + self.told()))[:500]})
        with self.lock:
            self.open()
            process = self.process
            watch = threading.Timer(WAIT, process.kill)
            watch.daemon = True
            watch.start()
            try:
                process.stdin.write(head.encode() + b"\n" + sound)
                process.stdin.flush()
                got = json.loads(process.stdout.readline())
            except (OSError, ValueError):
                self.end()
                raise Refused("no_ear", "Səs tanıma cavab vermədi. Yenidən deyin.") from None
            finally:
                watch.cancel()
        if "error" in got:
            raise Refused("no_ear", {"missing": "Səs tanıma proqramı (faster-whisper) və ya onun modeli bu kompüterdə tapılmadı."}.get(got["error"], "Səs tanınmadı."))
        return {"text": got["text"]}

    def rest(self):
        with self.lock:
            self.end()

    def end(self):
        process, self.process = self.process, None
        if process is None:
            return
        try:
            process.kill()
            process.stdin.close()
            process.stdout.close()
            process.wait(5)
        except (OSError, subprocess.SubprocessError):
            pass

    def close(self):
        if self.timer:
            self.timer.cancel()
        self.rest()
