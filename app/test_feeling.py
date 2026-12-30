"""Sentences with a feeling, without asking ElevenLabs anything:  python -B -m unittest app.test_feeling"""
import io
import json
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path

from app import server
from app.test_chat import ChatTest

chat, feeling, Refused = server.chat, server.feeling, server.agentapi.Refused
ready = feeling.ready
KEY = "sk_" + "uydurma0" * 5


class FeelingTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.near = True
        self.home, self.asked, self.answer = Path(folder.name, "voice"), [], b"\1\0" * 100
        self.voice = feeling.Feeling(self.home, self.ask, reach=lambda: self.near)

    def ask(self, url, headers, body):
        self.asked.append((url, headers, json.loads(body)))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def refused(self, body):
        with self.assertRaises(Refused) as got:
            self.voice.say(body)
        return got.exception.code

    def main(self, state):
        return {k: v for k, v in state.items() if k != "ready"}

    def make(self):
        self.voice.do({"ready": "Etherion"})
        self.voice.making.join(20)
        return self.voice.state()["ready"]

    def test_ready_sentences_are_made_once_and_sound_without_the_internet(self):
        with self.assertRaises(Refused):
            self.voice.do({"ready": "Etherion"})  # no key yet
        self.voice.do({"key": KEY})
        with self.assertRaises(Refused):
            self.voice.do({"ready": "Etherial"})  # it has no voice there
        n = len(ready.ALL)
        self.assertEqual(self.make(), {"kept": {"Etherion": n}, "all": n, "busy": False, "why": ""})
        self.assertEqual((len(self.asked), self.voice.used), (n, 0))
        self.make()
        self.assertEqual(len(self.asked), n)
        self.answer = OSError()
        self.voice.do({"key": None})
        for mood, text in ready.ALL:  # the page may give the marks between the words another shape
            self.assertEqual(self.voice.say({"text": text.replace(",", " ,").upper() if "i" not in text else text, "mood": mood, "name": "Etherion 1.0"}), feeling.wav(b"\1\0" * 100))
        self.assertEqual(self.refused({"text": ready.ALL[0][1], "mood": "qezeb"}), "off")  # with another feeling it is another sound

    def test_what_is_made_stays_when_the_credits_end(self):
        self.voice.do({"key": KEY})
        whole, ask = self.answer, self.voice.ask
        self.voice.ask = lambda *a: ask(*a) if len(self.asked) < 5 else (_ for _ in ()).throw(self.error(402))
        got = self.make()
        self.assertEqual((got["kept"], got["busy"]), ({"Etherion": 5}, False))
        self.assertIn("kredit", got["why"])
        self.voice.ask, self.answer = ask, whole
        self.voice.until = 0
        self.assertEqual(self.make()["kept"], {"Etherion": len(ready.ALL)})

    def test_a_ready_sentence_leads_only_when_the_service_cannot(self):
        self.assertEqual(self.voice.lead("sevinc", "imtahandan kecdim"), "")  # none is kept
        self.voice.do({"key": KEY})
        self.make()
        self.assertEqual(self.voice.lead("sevinc", "imtahandan kecdim"), "")
        self.near = False
        won = ready.fits("sevinc", "imtahandan kecdim")
        self.assertEqual({self.voice.lead("sevinc", "imtahandan kecdim") for _ in won}, set(won))  # each once before any is said again
        self.assertIn("sağ olsun", ready.fits("mehriban", "babam rehmete getdi")[0])
        self.near = True
        self.voice.do({"on": False})
        self.assertTrue(self.voice.lead("qorxu", ""))

    def test_the_ready_sentences_are_sound(self):
        self.assertEqual(len({(m, ready.same(t)) for m, t in ready.ALL}), len(ready.ALL))
        self.assertEqual({m for m, _ in ready.ALL}, set(feeling.MOODS))
        for _, text in ready.ALL:
            self.assertRegex(text, r"^[A-ZÇƏĞIİÖŞÜ][^\[\]⟦⟧0-9-]{8,199}[.!?]$")

    def error(self, code):
        return urllib.error.HTTPError("u", code, "", {}, io.BytesIO(b"{}"))

    def test_without_a_key_nothing_is_sent(self):
        self.assertEqual(self.main(self.voice.do({})), {"key": False, "on": False, "own": [], "voices": ["Etherion"]})
        self.assertEqual((self.refused({"text": "Alo?", "mood": "qorxu"}), self.asked), ("off", []))

    def test_the_key_is_locked_away_and_never_given_back(self):
        self.assertEqual(self.main(self.voice.do({"key": f" {KEY} "})), {"key": True, "on": True, "own": [], "voices": ["Etherion"]})
        self.assertNotIn(KEY, (self.home / "elevenlabs.json").read_text())
        self.assertNotIn(KEY, json.dumps(self.voice.do({})))
        self.assertEqual(self.main(feeling.Feeling(self.home, self.ask).state()), {"key": True, "on": True, "own": [], "voices": ["Etherion"]})  # after a restart
        self.assertEqual(self.main(self.voice.do({"key": None})), {"key": False, "on": False, "own": [], "voices": ["Etherion"]})
        self.assertNotIn("key", (self.home / "elevenlabs.json").read_text())
        for wrong in ("", "qısa", "a b" * 20, 5, KEY + "\nX: y"):
            with self.assertRaises(Refused):
                self.voice.do({"key": wrong})

    def test_what_is_sent(self):
        self.voice.do({"key": KEY})
        self.assertEqual(self.voice.say({"text": "A.. Alo?  [laughs] Qorxuram!", "mood": "qorxu"}), feeling.wav(self.answer))
        url, headers, body = self.asked[0]
        self.assertTrue(url.startswith("https://api.elevenlabs.io/v1/text-to-dialogue?"))
        self.assertEqual(headers["xi-api-key"], KEY)
        self.assertEqual(body, {"inputs": [{"text": "[terrified] [trembling voice] A.. Alo? laughs Qorxuram!", "voice_id": feeling.VOICE}], "model_id": "eleven_v4", "language_code": "az"})

    def test_the_switch_and_bad_requests_send_nothing(self):
        self.voice.do({"key": KEY})
        for body, code in (({"text": "Alo?", "mood": "yoxdur"}, "bad_request"), ({"text": " ", "mood": "qorxu"}, "bad_request"), ({"text": "a" * 501, "mood": "qorxu"}, "too_long"),
                           ({"text": "açar sk-" + "a1B2c3D4" * 5, "mood": "qorxu"}, "secret")):
            self.assertEqual(self.refused(body), code)
        self.assertEqual(self.main(self.voice.do({"on": False})), {"key": True, "on": False, "own": [], "voices": ["Etherion"]})
        self.assertEqual((self.refused({"text": "Alo?", "mood": "qorxu"}), self.asked), ("off", []))

    def test_a_refused_key_or_empty_account_is_not_asked_again_at_once(self):
        for status, code in ((401, "bad_key"), (402, "credits")):
            self.voice.do({"key": KEY})  # a new key is tried at once
            self.asked, self.answer = [], self.error(status)
            self.assertEqual([self.refused({"text": "Alo?", "mood": "qorxu"}) for _ in range(3)], [code] * 3)
            self.assertEqual(len(self.asked), 1)

    def test_used_up_credits_are_not_called_a_wrong_key(self):
        self.voice.do({"key": KEY})
        self.answer = urllib.error.HTTPError("u", 401, "", {}, io.BytesIO(b'{"detail":{"status":"quota_exceeded","message":"You have 0 credits remaining"}}'))
        self.assertEqual(self.refused({"text": "Alo?", "mood": "qorxu"}), "credits")

    def test_other_failures_have_their_own_words(self):
        self.voice.do({"key": KEY})
        for answer, code in ((self.error(429), "busy"), (self.error(500), "eleven"), (OSError(), "offline"), (b"", "eleven")):
            self.answer = answer
            self.assertEqual(self.refused({"text": "Alo?", "mood": "qorxu"}), code)

    def test_it_gets_the_effect_of_our_own_voices_or_is_said_without_it(self):
        class Mouth:
            def finish(self, raw, metal):
                if metal:
                    return b"metal"
                raise Refused("no_mouth", "")
        self.voice.do({"key": KEY})
        self.voice.mouth = Mouth()
        self.assertEqual(self.voice.say({"text": "Alo?", "mood": "qorxu", "metal": True}), b"metal")
        self.assertEqual(self.voice.say({"text": "Alo?", "mood": "qorxu", "metal": False}), feeling.wav(self.answer))

    def test_each_voice_has_its_own_copy_there(self):
        self.voice.do({"key": KEY})
        alo = {"text": "Alo?", "mood": "qorxu"}
        self.assertEqual((self.refused({**alo, "name": "Etherial 1.0"}), self.asked), ("no_voice", []))
        for wrong in ("", "../x", 5, "a" * 50):
            with self.assertRaises(Refused):
                self.voice.do({"family": "Etherion", "voice": wrong})
        self.voice.do({"family": "Etherial", "voice": "uydurmaQadin00000001"})
        self.assertEqual(self.voice.do({"family": "Etherion", "voice": " uydurmaKisi000000001 "})["own"], ["Etherion", "Etherial"])
        for name in ("Etherion 1.0", "Etherial 1.0"):
            self.voice.say({**alo, "name": name})
        self.assertEqual([b["inputs"][0]["voice_id"] for _, _, b in self.asked], ["uydurmaKisi000000001", "uydurmaQadin00000001"])
        self.answer = self.error(404)
        self.assertEqual(self.refused({**alo, "name": "Etherion 1.0"}), "bad_voice")
        self.assertEqual(self.voice.do({"key": None})["own"], ["Etherion", "Etherial"])  # a new key does not need them again
        self.assertEqual(self.voice.do({"family": "Etherion", "voice": None})["own"], ["Etherial"])

    def test_the_sample_is_our_plain_voice_and_nothing_is_sent(self):
        said = []

        class Mouth:
            def say(self, body):
                said.append(body)
                return feeling.wav(bytes(feeling.RATE * 2))
        self.voice.mouth = Mouth()
        self.home.mkdir()
        got = self.voice.do({"sample": "Etherion 1.0"})
        self.assertEqual((Path(got["path"]).name, got["seconds"], self.asked), ("Etherion-numune.wav", 21, []))
        self.assertEqual({(b["name"], b["metal"]) for b in said}, {("Etherion 1.0", False)})

    def test_a_day_has_a_limit(self):
        self.voice.do({"key": KEY})
        for _ in range(5):
            self.voice.say({"text": "a" * 490, "mood": "sevinc"})
        self.voice.used = feeling.DAY - 10
        self.assertEqual(self.refused({"text": "Alo?", "mood": "qorxu"}), "day")
        self.voice.today = "2000-01-01"
        self.voice.say({"text": "Alo?", "mood": "qorxu"})


class MarkTest(ChatTest):
    """What reaches the page: the person never sees a mark, the voice gets it."""

    def heard(self, *answers):
        got = [e for e in self.say("qorxu ilə de", *answers) if e["type"] == "text"]
        return "".join(e["text"] for e in got), "".join(e.get("say", e["text"]) for e in got)

    def test_marks_go_to_the_voice_only(self):
        self.assertEqual(self.heard("Oldu. ⟦qorxu⟧ Alo? Qorxuram! ⟦/⟧ Bu qədər."), ("Oldu.  Alo? Qorxuram!  Bu qədər.", "Oldu. ⟦qorxu⟧ Alo? Qorxuram! ⟦/⟧ Bu qədər."))
        self.assertEqual(self.heard("⟦Həyəcan⟧Zorblax⟨zorblaks⟩ gəldi!⟦/⟧"), ("Zorblax gəldi!", "⟦heyecan⟧zorblaks gəldi!⟦/⟧"))
        self.assertEqual(self.heard("⟦uydurma⟧Alo?"), ("Alo?", "Alo?"))
        self.assertNotIn("⟦", " ".join(self.chat.said))

    def test_claude_is_told_only_feelings_the_voice_knows(self):
        told = chat.GUIDE.partition("Hisslər: ")[2].partition(". ")[0]
        self.assertEqual({chat.fold(name) for name in told.split(", ")}, set(feeling.MOODS))


for name in [n for n in dir(ChatTest) if n.startswith("test_")]:  # its own tests run in app.test_chat
    setattr(MarkTest, name, None)
del ChatTest
