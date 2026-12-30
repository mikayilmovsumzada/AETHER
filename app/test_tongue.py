"""Languages, with pretend engines:  python -B -m unittest app.test_tongue"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from app import server
from app.test_chat import ChatTest
from app.test_local import LocalTest
from app.test_mouth import MouthTest

import ear_worker  # noqa: E402
import mouth_worker  # noqa: E402

chat = server.chat
tongue, warm = chat.tongue, chat.local.warm
APP = Path(chat.__file__).parent


class TongueTest(unittest.TestCase):
    def test_a_language_is_asked_for(self):
        for code, texts in {"en": ("ingiliscə danış", "Bundan sonra ingilis dilində danış", "speak English please", "Switch to English", "indi ingilis dilinə keç", "dili ingiliscə et"),
                            "tr": ("Türkçe konuş", "türk dilinə keç", "türkcə danışaq"), "ru": ("говори по-русски", "rus dilində cavab ver", "rusca danış", "отвечай по-русски, пожалуйста"),
                            "de": ("sprich deutsch", "almanca danış"), "fr": ("parle français", "fransızca danış"), "es": ("habla español", "ispanca danış"), "az": ("azərbaycanca danış", "speak Azerbaijani", "yenə Azərbaycan dilində danış")}.items():
            for text in texts:
                self.assertEqual(tongue.wished(text), code, text)
        for text in ("ingiliscə danışmağı necə öyrənim?", "ingiliscə bir cümlə yaz", "rusca necə deyilir?", "English", "bu mətni almancaya çevir", "danış", "He speaks English", "türk mətbəxi haqqında danış", "ingiliscə danışan agent var?"):
            self.assertEqual(tongue.wished(text), "", text)

    def test_only_real_phonemes_are_taken(self):
        self.assertEqual([tongue.phones(t) for t in ("B AH1 G", "[B AH1 G]", "B AH1 G-lar", "B AH1 G-ı", "D EH1 D L AY2 N-a")], ["[B AH1 G]", "[B AH1 G]", "[B AH1 G] lar", "[B AH1 G]ı", "[D EH1 D L AY2 N]a"])
        for text in ("", "IT", "bəşdə", "B G", "B AH3 G", "ru", "1", "B1 AH1"):
            self.assertEqual(tongue.phones(text), "", text)

    def test_every_english_word_of_the_list_can_be_said(self):
        rows = {k: v for k, v in chat.sayings().items() if v.startswith("[")}
        self.assertGreater(len(rows), 150)
        for word, said in rows.items():
            for part in re.findall(r"\[.*?\]", said):  # «github» is said better in two
                self.assertEqual(tongue.phones(part), part, word)

    def test_a_text_is_cut_where_the_language_changes(self):
        self.assertEqual(tongue.parts("O mənə ⟨ru:спасибо⟩ ⟨ru:большое⟩, dedi."), [("O mənə", "az"), ("спасибо большое,", "ru"), ("dedi.", "az")])
        self.assertEqual(tongue.parts("«⟨de:Guten⟩ ⟨de:Morgen⟩» deyir"), [("Guten Morgen", "de"), ("deyir", "az")])
        self.assertEqual(tongue.parts("Bu ⟨tr:günaydın⟩ sözüdür"), [("Bu günaydın sözüdür", "az")])  # the voice says Turkish without a seam
        self.assertEqual(tongue.parts("Say ⟨fr:bonjour⟩", "en"), [("Say", "en"), ("bonjour", "fr")])
        self.assertEqual(tongue.parts("⟨xx:söz⟩ ⟨yarımçıq"), [("söz yarımçıq", "az")])
        self.assertEqual(tongue.parts(" «» "), [])

    def test_the_words_of_a_translation_are_found(self):
        def run(text, asked="", lang="az"):
            return tongue.Finder(lang, asked).feed(text, lambda word, code: f"{word}/{code}")
        self.assertEqual(run("Rusca спасибо deyilir"), "Rusca спасибо/ru deyilir")
        self.assertEqual(run("Almanca «Guten Morgen» deyilir", "sabahın xeyir almanca necə deyilir?"), "Almanca «Guten/de Morgen/de» deyilir")
        self.assertEqual(run("«sabahın xeyir» fransızca \"bonjour\"", "sabahın xeyir fransızca necədir"), "«sabahın xeyir» fransızca \"bonjour/fr\"")
        self.assertEqual(run("Guten Morgen. Bu, merci kimidir"), "Guten/de Morgen/de. Bu, merci/fr kimidir")
        self.assertEqual(run("«Wohnung» və «salam»"), "«Wohnung» və «salam»")  # nobody asked: it may be a file
        self.assertEqual(run("Привет, как дела", lang="ru"), "Привет, как дела")

    def test_the_sound_goes_its_own_way(self):
        def run(text, lang="az"):
            sounds, out = chat.Sounds({}, lang), ["", ""]
            for piece in [*re.findall(r"[\s\S]{1,3}", text), None]:
                got = sounds.feed(piece or "", end=piece is None)
                out = [out[0] + got[0], out[1] + got[1]]
            return tuple(out)
        self.assertEqual(run("Bir bug⟨B AH1 G⟩ var, bugları⟨B AH1 G-ları⟩ tap."), ("Bir bug var, bugları tap.", "Bir ⟨bug=[B AH1 G]⟩ var, ⟨bugları=[B AH1 G] ları⟩ tap."))
        self.assertEqual(run("Guten⟨de⟩ Morgen⟨de⟩, ciao⟨çao⟩"), ("Guten Morgen, ciao", "⟨Guten=de⟩ ⟨Morgen=de⟩, çao"))
        self.assertEqual(run("A bug⟨B AH1 G⟩ is here", "en"), ("A bug is here", "A bug is here"))

    def test_the_hearing_of_each_language(self):
        self.assertEqual(set(ear_worker.BEGINS), set(tongue.LANGS))
        self.assertEqual(next(iter(ear_worker.choices(Path("yoxdur"), "ru")))[0], "medium")

    def test_turkish_numbers_become_words(self):
        for text, said in (("30 Aralık 2026, saat 14:30'da", "otuz Aralık iki bin yirmi altı, saat on dört otuzda"), ("%25'i yeni, 148 dosya", "yüzde yirmi beşi yeni, yüz kırk sekiz dosya"),
                           ("3. bölüm, 21'inci yüzyıl", "üçüncü bölüm, yirmi birinci yüzyıl"), ("1.250.000 lira, 3,5", "bir milyon iki yüz elli bin lira, üç virgül beş"), ("1000, 0, 5.", "bin, sıfır, beş.")):
            self.assertEqual(server.mouth.numerals.turkish(text), said)

    def test_each_language_has_its_own_sample(self):
        self.assertEqual(set(mouth_worker.SAMPLES), set(tongue.LANGS) - {"az"})
        voice = mouth_worker.Voice.__new__(mouth_worker.Voice)
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "voices" / "ru").mkdir(parents=True)
            for path in ("X.pt", "ru/X.pt"):
                (home / "voices" / path).write_bytes(b"x")
            voice.home, voice.known = home, {}
            kind = mock.Mock(load=lambda path: Path(path).parent.name)
            with mock.patch.dict(sys.modules, {"omnivoice": mock.Mock(), "omnivoice.models": mock.Mock(), "omnivoice.models.omnivoice": mock.Mock(VoiceClonePrompt=kind)}):
                self.assertEqual([voice.prompt("X"), voice.prompt("X", "ru"), voice.prompt("X", "de")], ["voices", "ru", "voices"])  # without one it still speaks

    def test_joined_parts_are_equally_loud_and_without_long_silence(self):
        hush = np.zeros(24000)
        tone = lambda loud: np.concatenate([hush, loud * np.sin(np.arange(24000) / 10), hush])
        got = mouth_worker.joined([tone(0.9), tone(0.05)])
        self.assertTrue(48000 < len(got) < 56000)
        half = len(got) // 2
        self.assertAlmostEqual(np.abs(got[:half]).max(), np.abs(got[half:]).max(), 2)
        self.assertEqual(len(mouth_worker.joined([hush])), len(hush))

    @unittest.skipUnless(shutil.which("node"), "no Node")
    def test_the_page_gives_the_voice_the_marks(self):
        code = """global.window={aetherSayings:JSON.parse(process.argv[1])};global.addEventListener=()=>{};global.localStorage={getItem:()=>null,setItem(){}};
(0,eval)(require("fs").readFileSync(process.argv[2],"utf8"));const V=window.aetherVoice,out=JSON.parse(process.argv[3]).map((t)=>V.given(V.sound(t)));V.lang="en";out.push(V.sound("The bug-tracker"));console.log(JSON.stringify(out))"""
        texts = {"Kodda bug tapdı, bugları düzəltdi.": "Kodda [B AH1 G] tapdı, [B AH1 G] ları düzəltdi.", "Deadline-a az qalıb": "[D EH1 D L AY2 N]a az qalıb", "Bugün gəlir": "bu gün gəlir",
                 "Bugün bugün": "bu gün bu gün", "⟨merge=[M ER1 JH]⟩ et, ⟨Guten=de⟩ deyir": "[M ER1 JH] et, ⟨de:Guten⟩ deyir", "server-də fayl": "serverdə fayl"}
        run = subprocess.run(["node", "-e", code, json.dumps(chat.sayings()), str(APP / "web" / "voice.js"), json.dumps(list(texts))], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(run.stderr, "")
        self.assertEqual(json.loads(run.stdout), [*texts.values(), "The bug-tracker"])


class ChatLanguageTest(ChatTest):
    def test_the_language_is_chosen_by_word_and_in_the_window(self):
        self.say("ingiliscə danış")
        self.assertEqual((self.chat.lang, self.model.asked), ("en", []))
        self.assertIn(tongue.LANGS["en"][3], [e.get("text") for e in self.chat.events])
        self.assertIn("English", self.chat.system())
        self.assertEqual(self.server.ear.lang(), "en")
        self.assertEqual(self.chat.view()["lang"], "en")
        self.chat.recall({"lang": "az"})
        self.assertNotIn("LANGUAGE:", self.chat.system())
        for bad in ("xx", ""):
            with self.assertRaises(chat.Refused):
                self.chat.recall({"lang": bad})

    def test_yes_and_no_in_other_languages(self):
        self.assertTrue(all(chat.agrees(t) for t in ("evet", "да", "ja", "oui", "sí", "yes")))
        self.assertTrue(all(chat.declines(t) for t in ("no", "нет", "nein", "non", "hayır")))
        self.assertFalse(chat.agrees("no") or chat.declines("no idea about that"))


class LocalLanguageTest(LocalTest):
    def test_its_own_sentences_are_translated_and_the_number_stays(self):
        self.chat.speak("en")
        self.engine.steps = ["Hello there."]
        self.assertEqual(self.brain.turned("⟦gulus⟧Salam.⟦/⟧ "), "⟦gulus⟧Hello there.⟦/⟧ ")
        self.engine.steps = ["Call somebody."]
        self.assertIn("112", self.brain.turned("112-yə zəng edin."))
        self.engine.steps = ["Call 112."]
        self.assertEqual(self.brain.turned("112-yə zəng edin."), "Call 112.")
        self.chat.speak("az")
        self.assertEqual(self.brain.turned("Salam."), "Salam.")

    def test_danger_and_jokes_are_understood_in_every_language(self):
        for text in ("I want to kill myself", "kendimi öldürmek istiyorum", "я хочу умереть", "me quiero morir"):
            self.assertRegex(self.brain.warm.alarm(chat.local.plain(text)), "112", text)
        for text in ("tell me a joke", "bana bir fıkra anlat", "расскажи анекдот", "erzähl mir einen Witz", "raconte-moi une blague", "cuéntame un chiste"):
            self.assertTrue(warm.wants_joke(chat.local.plain(text)), text)


class MouthLanguageTest(MouthTest):
    def order(self, text, **more):
        with mock.patch.object(self.mouth, "order", side_effect=lambda what: json.loads(json.dumps(what))):
            return {k: v for k, v in self.say(text, **more).items() if k not in ("voice", "metal")}

    def test_the_language_reaches_the_voice(self):
        self.assertEqual(self.order("3 [B AH1 G] tapdım"), {"text": "üç [B AH1 G] tapdım"})  # the stress is not a number to read
        self.assertEqual(self.order("3 files", lang="en"), {"text": "3 files", "lang": "en"})
        self.assertEqual(self.order("O ⟨ru:спасибо⟩ dedi 2 dəfə"), {"parts": [["O", "az"], ["спасибо", "ru"], ["dedi iki dəfə", "az"]]})
        self.assertNotIn("1", self.order("mənbə [1]")["text"])
        with self.assertRaises(server.mouth.Refused):
            self.say("Salam", lang="xx")


for case in (ChatLanguageTest, LocalLanguageTest, MouthLanguageTest):
    for name in {n for base in case.__mro__[1:] for n in vars(base) if n.startswith("test")}:
        setattr(case, name, None)  # those run in their own files
del ChatTest, LocalTest, MouthTest, case

if __name__ == "__main__":
    unittest.main()
