"""The voices of this computer, with a pretend model:  python -B -m unittest app.test_mouth"""
import io
import json
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path

import numpy as np

from app import server

mouth, numerals = server.mouth, server.mouth.numerals
import mouth_worker  # noqa: E402

PRETEND = ("import sys,json\n"
           "for line in sys.stdin.buffer:\n"
           "    o=json.loads(line); b=json.dumps(o).encode()\n"
           "    if o.get('text','pis')=='pis': sys.stdout.buffer.write(b'{\"error\": \"failed\"}\\n')\n"
           "    elif o['text']=='sus': sys.exit()\n"
           "    else: sys.stdout.buffer.write(json.dumps({'size':len(b)}).encode()+b'\\n'+b)\n"
           "    sys.stdout.buffer.flush()\n")


class NumeralsTest(unittest.TestCase):
    def test_numbers_become_words(self):
        for text, said in (
            ("Saat 14:30-da 3 fayl", "Saat on dörd otuzda üç fayl"), ("saat 09:05, 20:00", "saat doqquz sıfır beş, iyirmi sıfır sıfır"),
            ("28.12.2026", "iyirmi səkkiz dekabr iki min iyirmi altı"), ("1995-ci ildə, 3-cü, 4-ü", "min doqquz yüz doxsan beşinci ildə, üçüncü, dördü"),
            ("6-cı 9-cu 10-cu 40-cı 1000-ci", "altıncı doqquzuncu onuncu qırxıncı mininci"), ("25%-i, 70%-dən", "iyirmi beş faizi, yetmiş faizdən"),
            ("8 GB, 4,3 GB, 3.13", "səkkiz giqabayt, dörd tam onda üç giqabayt, üç nöqtə on üç"), ("1 000 000 manat, $20, 12 AZN-ə", "bir milyon manat, iyirmi dollar, on iki manata"),
            ("M6, GPT-5, 3d", "M altı, GPT beş, üç d"), ("10-15 dəqiqə, -5", "on on beş dəqiqə, mənfi beş"), ("XXI əsr, XIX əsrdə", "iyirmi birinci əsr, on doqquzuncu əsrdə"),
            ("007, 0, 100, 1101", "sıfır sıfır yeddi, sıfır, yüz, min yüz bir"), ("Etherion 1.0", "Etherion bir nöqtə sıfır"), ("Sizin üçün hazırdır.", "Sizin üçün hazırdır."),
        ):
            self.assertEqual(numerals.spoken(text), said)

    def test_no_digit_is_left(self):
        for text in ("12345678901234567890", "1.2.3.4:5", "99:99", "45.13.2026", "3,1415926", "a1b2c3", "٣ 5", "²", "7/8", "1e9", "%50"):
            self.assertNotRegex(numerals.spoken(text), "[0-9]")


class MouthTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.home = Path(self.dir.name)
        (self.home / "voices").mkdir()
        for name in ("Etherial 1.0", "Etherion 1.0", "Etherion 1.10", "Etherion 1.9", "Başqa"):
            (self.home / "voices" / f"{name}.pt").write_bytes(b"x")
        self.mouth = self.make(PRETEND)

    def make(self, code):
        made = mouth.Mouth(self.home, [sys.executable, "-c", code])
        self.addCleanup(made.close)
        return made

    def say(self, text, **more):
        return self.mouth.say({"text": text, "name": "Etherion 1.0", "metal": True, **more})

    def test_asking_whether_it_is_ready_does_not_wait_for_a_sentence(self):
        self.mouth = self.make("import time\ntime.sleep(3)\n" + PRETEND)  # its model is loading
        saying = threading.Thread(target=self.say, args=("salam",))
        saying.start()
        while not self.mouth.lock.locked():
            time.sleep(0.01)
        began = time.monotonic()
        got = self.mouth.wake()
        self.assertLess(time.monotonic() - began, 1)
        self.assertEqual((got["cold"], bool(got["voices"]), saying.is_alive()), (False, True, True))
        saying.join()

    def test_it_tells_when_the_voice_is_loaded(self):
        self.mouth = self.make("import time\ntime.sleep(1)\n" + PRETEND)
        self.assertTrue(self.mouth.wake()["loading"])
        end = time.monotonic() + 8
        while self.mouth.look()["loading"] and time.monotonic() < end:
            time.sleep(0.05)
        self.assertFalse(self.mouth.wake()["loading"])
        self.assertTrue(self.say("Salam"))

    def test_newest_version_comes_first(self):
        self.assertEqual(self.mouth.names(), ["Etherion 1.10", "Etherion 1.9", "Etherion 1.0", "Etherial 1.0", "Başqa"])
        self.assertEqual(mouth.Mouth(self.home).names(), [])  # voices without the model cannot speak

    def test_a_sentence_goes_out_in_words_and_comes_back_as_sound(self):
        self.assertEqual(json.loads(self.say(" 3  fayl\n")), {"text": "üç fayl", "voice": "Etherion 1.0", "metal": True})
        self.assertEqual(json.loads(self.say("Ə" * 5000))["text"], "Ə" * mouth.LONGEST)

    def test_wrong_requests_are_refused(self):
        for more in ({"text": ""}, {"text": None}, {"text": 5}, {"name": "../../x"}, {"name": None}, {"name": ["Etherion 1.0"]}, {"metal": 1}):
            with self.assertRaises(mouth.Refused):
                self.say(**{"text": "Salam", **more})
        self.assertIsNone(self.mouth.process)

    def test_one_bad_sentence_or_a_dead_helper_does_not_end_the_voice(self):
        for text in ("pis", "sus"):
            with self.assertRaises(mouth.Refused):
                self.say(text)
            self.assertTrue(self.say("Salam"))

    def test_without_the_model_edge_speaks_for_a_while(self):
        self.mouth = self.make("import sys; sys.stdin.buffer.readline(); print('{\"error\": \"missing\"}', flush=True)")
        with self.assertRaises(mouth.Refused):
            self.say("Salam")
        self.assertEqual(self.mouth.wake(), {"voices": [], "cold": False, "loading": False})
        self.mouth.failed = time.monotonic() - mouth.AGAIN
        self.assertTrue(self.mouth.names())

    def test_a_sound_from_elsewhere_gets_the_same_effect(self):
        t = np.arange(mouth_worker.RATE) / mouth_worker.RATE
        raw = (np.sin(2 * np.pi * 200 * t) * 3000).astype("<i2").tobytes()
        with wave.open(io.BytesIO(mouth_worker.finish(raw + b"x", False))) as w:
            self.assertEqual((w.getframerate(), w.getnframes()), (24000, 24000))
        self.mouth = self.make("import sys, json\nwhat = json.loads(sys.stdin.buffer.readline())\nraw = sys.stdin.buffer.read(what['pcm'])\nsys.stdout.buffer.write(json.dumps({'size': len(raw)}).encode() + b'\\n' + raw[::-1])\nsys.stdout.flush()")
        self.assertEqual(self.mouth.finish(b"ab\ncd", True), b"dc\nba")

    def test_sound_has_one_loudness_and_is_a_plain_wav(self):
        t = np.arange(mouth_worker.RATE) / mouth_worker.RATE
        for loud in (0.001, 0.2, 3):
            made = mouth_worker.level(np.sin(2 * np.pi * 200 * t) * loud)
            self.assertAlmostEqual(float(np.sqrt(np.mean(made ** 2))), mouth_worker.LOUD, delta=0.02)
        with wave.open(io.BytesIO(mouth_worker.wav(mouth_worker.level(np.zeros(2400))))) as w:
            self.assertEqual((w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()), (24000, 1, 2, 2400))


if __name__ == "__main__":
    unittest.main()
