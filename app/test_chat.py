"""The conversation and the hearing, with a pretend model:  python -B -m unittest app.test_chat"""
import http.client
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

from app import server
from app.test_server import FakeAgents

chat, ear = server.chat, server.ear


class Model:
    """Answers with what the test wrote; every question it got is kept."""

    def __init__(self):
        self.answers, self.asked, self.new, self.system, self.opened, self.gate = [], [], True, None, 0, None

    def alive(self, system):
        return self.system == system

    def open(self, system):
        self.system, self.new, self.opened = system, True, self.opened + 1

    def ask(self, text):
        self.new = False
        self.asked.append(text)
        answer = self.answers.pop(0) if self.answers else "oldu"
        for k in range(0, len(answer), 3):  # in small pieces, as the real one does
            if self.gate:
                self.gate.wait(5)
            yield answer[k:k + 3]

    def guide(self, tools):
        return chat.who() + chat.GUIDE + "\n\n" + tools.signature()

    def cut(self):
        self.close()

    def close(self):
        self.system = None


class ChatTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name, "root")
        (root / "docs" / "old").mkdir(parents=True)
        (root / "docs" / "plan.md").write_text("Karusel sabah\ntoken = abc123456789\n", encoding="utf-8")
        (root / "docs" / "old" / "Şəkil.txt").write_text("köhnə", encoding="utf-8")
        (root / ".env").write_text("X=gizli-soz", encoding="utf-8")
        old = server.build.ROOT
        server.build.ROOT = root.resolve()
        self.addCleanup(setattr, server.build, "ROOT", old)
        self.fake, self.model = FakeAgents(), Model()
        self.server = server.make(0, journal=Path(folder.name, "data", "journal.jsonl"), agents=self.fake, brain=self.model)
        self.addCleanup(self.server.server_close)
        self.server.feeling = server.feeling.Feeling(Path(folder.name, "voice"), reach=lambda: False)  # not the person's own sentences
        self.chat = self.server.chat
        self.addCleanup(self.chat.close)

    def card(self, mode="read"):
        self.server.agents.cards.save({"id": "", "root": str(server.build.ROOT), "name": "Karusel", "provider": "claude", "model": "m", "effort": "low",
                                       "folder": "docs", "mode": mode, "note": "Karusel edir."})

    def say(self, text, *answers, spoken=False):
        """One message; returns the events it brought."""
        self.model.answers = list(answers)
        last = self.chat.since(0)["last"]
        self.chat.say({"text": text, "spoken": spoken})
        for _ in range(500):
            got = self.chat.since(last)["events"]
            if any(e["type"] == "end" for e in got):
                return got
            time.sleep(0.01)
        self.fail("no end")

    def text(self, events):
        return "".join(e["text"] for e in events if e["type"] == "text")

    def test_words_are_shown_and_orders_are_not(self):
        got = self.say("aç", 'Açıram, e-poçt a@b.c.\n@@ {"do":"open","path":"docs/plan.md"}\nHazırdır.')
        self.assertEqual(self.text(got), "Açıram, e-poçt a@b.c.\nHazırdır.")
        self.assertIn({"do": "open", "path": "docs/plan.md", "dir": False}, [{k: e[k] for k in ("do", "path", "dir")} for e in got if e["type"] == "do"])

    def test_a_folder_is_opened_by_the_program_and_not_by_the_model(self):
        got = self.say("old qovlugunu ac", 'Açıldı.\n@@ {"do":"show","what":"nexus"}')
        self.assertEqual([(e["do"], e["path"], e["dir"]) for e in got if e["type"] == "do"], [("open", "docs/old", True)])
        self.assertIn("docs/old", self.text(got))
        self.assertEqual(self.model.asked, [])
        self.say("sağ ol")
        self.assertIn("docs/old", self.model.asked[-1])  # the model hears of it with the next message

    def test_the_master_folder_is_named_and_changed_by_the_program(self):
        other = server.build.ROOT.parent / "Bağça"
        (other / "gul").mkdir(parents=True)
        (other / "gul" / "a.md").write_text("a", encoding="utf-8")
        self.server.master.chosen = server.build.ROOT.parent / "root.txt"  # never the person's own choice
        here = server.build.ROOT
        self.assertIn(str(here), self.text(self.say("esas qovluq hansidir")))
        got = self.say("əsas qovluq kimi Bağça qovluğuna keç")
        self.assertEqual((server.build.ROOT, [e["what"] for e in got if e["type"] == "do"]), (here, ["root"]))  # never chosen before: only its list opens
        self.server.master.list.parent.mkdir(parents=True, exist_ok=True)
        self.server.master.list.write_text(json.dumps([str(other.resolve())]), encoding="utf-8")
        self.assertIn("ayrıca", self.text(self.say("bağça qovluğunu aç")))
        self.assertEqual(server.build.ROOT, here)
        with mock.patch.dict(self.server.agents.working, {"x": "docs"}):
            self.assertIn("dəyişmədi", self.text(self.say("əsas qovluğu bağça et")))
        with mock.patch.object(server.master, "fit", Path):  # a temporary folder is a system one and would be refused
            got = self.say("esas qovluq kimi Bağça qovluguna kec")
        self.assertEqual((server.build.ROOT, [e["do"] for e in got if e["type"] == "do"]), (other.resolve(), ["root"]))
        self.assertIn("onsuz da", self.text(self.say("əsas qovluğu bağça et")))
        self.assertEqual(self.model.asked, [])

    def test_a_greeting_can_be_a_name(self):
        for text, said in (("salam qovlugunu ac", "«root» içində «salam» adlı qovluq yoxdur."), ("salam faylını aç", "«root» içində «salam» adlı fayl yoxdur."), ("sağ ol qovluğunu tap", "«root» içində «sağ ol» adlı qovluq yoxdur."),
                           ("plan qovluğunu aç", "«root» içində «plan» adlı qovluq yoxdur. Amma belə fayl var: «docs/plan.md»."), ("plan faylını aç", "«docs/plan.md» ekrandadır."), ("salam, old qovluğunu aç", "«docs/old» qovluğu ekrandadır.")):
            self.assertEqual(self.text(self.say(text)), said, text)
        for text, said in (("sagol fayli var?", "Xeyr, «root» içində «sagol» adlı fayl yoxdur."), ("sağ ol faylı var?", "Xeyr, «root» içində «sağ ol» adlı fayl yoxdur."), ("plan faylı var?", "Bəli, var: «docs/plan.md»."),
                           ("old qovluğu haradadır?", "Bəli, var: «docs/old».")):
            got = self.say(text)
            self.assertEqual((self.text(got), [e for e in got if e["type"] == "do"]), (said, []), text)
        self.assertEqual([e["path"] for e in self.say("onu aç") if e["type"] == "do"], ["docs/old"])
        self.assertEqual(self.model.asked, [])
        self.assertEqual(self.text(self.say("salam", "Salam!")), "Salam!")
        self.say(".env faylını aç")
        self.assertIn(".env", self.model.asked[-1])  # closed files are still explained by the model

    def test_nexus_does_not_open_for_a_folder_nobody_has(self):
        got = self.say("bitkilər olan qovluğu ekrana gətir", '@@ {"do":"show","what":"nexus"}', "Belə qovluq tapmadım.")
        self.assertEqual([e for e in got if e["type"] == "do"], [])
        self.assertIn("qovluq istəyir", self.model.asked[-1])
        got = self.say("köhnəni göstərsən yaxşı olar", 'Açıram.\n@@ {"do":"open","path":"old"}')  # a name in place of the path
        self.assertEqual([e["path"] for e in got if e["type"] == "do"], ["docs/old"])

    def test_a_question_about_itself_comes_with_a_way_to_begin(self):
        for text, there in (("sen nesen ve seni kim qurub?", True), ("Linux nədir?", False)):
            self.say(text)
            self.assertEqual("[üslub]" in self.model.asked[-1], there, text)

    def test_a_text_is_found_by_its_words_and_closed_files_are_said_to_be_closed(self):
        tools = self.chat.tools
        Path(server.build.ROOT, "docs", "muqavile.md").write_text("Ödəniş hər ayın 17-də edilir.", encoding="utf-8")
        self.assertIn("17-də", tools.grep({"what": "müqaviləmizə görə ödənişlər"}))
        self.assertIn("tapılmadı.", tools.grep({"what": "geyim qaydası"}))
        Path(server.build.ROOT, "docs", "tetil.md").write_text("# Tətil qaydası\n\nİldə 24 gün.", encoding="utf-8")
        self.assertIn("İldə 24 gün", tools.grep({"what": "tətil qaydası"}))
        for got in (tools.find({"what": ".env"}), tools.read({"path": ".env"})):
            self.assertEqual(got, chat.SHUT)

    def test_an_answer_ends_before_the_next_message_is_taken(self):
        tell, late = self.chat.tell, []

        def slow(kind, turn=None, **fields):
            if kind == "end" and not late:
                late.append(1)
                time.sleep(0.2)  # the next message tries to get in here
            return tell(kind, turn, **fields)

        def push(text):
            for _ in range(500):
                try:
                    return self.chat.say({"text": text})
                except server.agentapi.Refused:
                    time.sleep(0.005)
            self.fail("still busy")

        def order():
            return [e["type"] for e in self.chat.since(0)["events"] if e["type"] in ("me", "end")]

        with mock.patch.object(self.chat, "tell", slow):
            push("bir")
            push("iki")
            for _ in range(500):
                if order().count("end") == 2:
                    break
                time.sleep(0.01)
            self.assertEqual(order(), ["me", "end", "me", "end"])
            late.clear()
            self.model.gate = threading.Event()  # now the answer is stopped by the person
            push("üç")
            stopping = threading.Thread(target=self.chat.stop)
            stopping.start()
            push("dörd")
            stopping.join()
            self.model.gate.set()
            for _ in range(500):
                if order().count("end") == 4:
                    break
                time.sleep(0.01)
            self.assertEqual(order()[4:], ["me", "end", "me", "end"])

    def test_a_look_goes_back_to_the_model_and_guesses_written_after_it_are_dropped(self):
        got = self.say("planı tap", 'Baxıram.\n@@ {"do":"find","what":"plan"}\n[nəticə] uydurma\n@@ {"do":"open","path":"docs"}', "Tapdım.")
        self.assertEqual(self.text(got), "Baxıram.\nTapdım.")
        self.assertFalse([e for e in got if e["type"] == "do"])
        self.assertIn("docs/plan.md", self.model.asked[1])

    def test_folded_names_folders_and_lists(self):
        tools = self.chat.tools
        self.assertIn("docs/old/Şəkil.txt", tools.find({"what": "sekil"}))
        self.assertIn("qovluq docs/old/", tools.find({"what": "old"}))
        self.assertIn("old/ (1 fayl", tools.list({"path": "docs"}))
        self.assertEqual(tools.place("docs/old"), {"path": "docs/old", "dir": True})
        self.assertIsNone(tools.place("docs/ol"))

    def test_closed_files_stay_closed_and_secrets_are_hidden(self):
        tools = self.chat.tools
        for path in (".env", "../root/.env", "docs/../.env", "C:/Windows/win.ini"):
            self.assertIn("bağlıdır", tools.read({"path": path}))
        self.assertNotIn(".env", tools.find({"what": "env"}))
        self.assertNotIn(".env", tools.list({"path": ""}))
        self.assertNotIn("gizli-soz", tools.grep({"what": "gizli"}))
        text = tools.read({"path": "docs/plan.md"})
        self.assertIn("Karusel sabah", text)
        self.assertNotIn("abc123456789", text)
        self.assertNotIn("abc123456789", tools.grep({"what": "token"}))

    def test_a_task_waits_for_the_person(self):
        self.card()
        order = '@@ {"do":"task","agent":"karusel","text":"Karusel hazırla"}'
        got = self.say("göndər", "Göndərim?\n" + order)  # a yes that came before the card is no yes to it
        self.assertEqual(self.fake.started, [])
        self.assertEqual([e["text"] for e in got if e["type"] == "task"], ["Karusel hazırla"])
        self.say("hə göndər, amma sonunu dəyiş", "Necə?")
        self.assertEqual(self.fake.started, [])
        got = self.say("hə, göndər", "Getdi.")
        self.assertEqual([s["prompt"].endswith("Karusel hazırla") for s in self.fake.started], [True])
        self.assertIn("göndərildi", self.model.asked[-1])
        self.assertTrue(next(e for e in got if e["type"] == "settled")["sent"])
        self.say("hə göndər", "Artıq getdi.")
        self.assertEqual(len(self.fake.started), 1)

    def test_a_refusal_drops_the_card_and_a_click_needs_the_right_one(self):
        self.card()
        order = '@@ {"do":"task","agent":"Karusel","text":"iş"}'
        self.say("tapşır", order)
        self.say("yox, lazım deyil", "Oldu.")
        self.assertIsNone(self.chat.task)
        first = next(e for e in self.say("tapşır", order) if e["type"] == "task")["task"]
        second = next(e for e in self.say("yenisini", order) if e["type"] == "task")["task"]
        with self.assertRaises(server.agentapi.Refused):
            self.chat.decide({"task": first, "allow": True})
        with self.assertRaises(server.agentapi.Refused):
            self.chat.decide({"task": second, "allow": "true"})
        self.assertEqual(self.fake.started, [])
        self.chat.decide({"task": second, "allow": True})
        self.assertEqual(len(self.fake.started), 1)

    def test_a_spoken_yes_does_not_start_an_agent_that_changes_files(self):
        self.card("work")
        self.say("tapşır", '@@ {"do":"task","agent":"Karusel","text":"iş"}')
        self.say("hə", "Düyməni basın.", spoken=True)
        self.assertEqual(self.fake.started, [])
        self.assertIsNotNone(self.chat.task)
        self.assertIn("düyməsini bassın", self.model.asked[-1])

    def test_the_model_cannot_stop_an_agent_on_its_own(self):
        with mock.patch.object(self.chat.tools, "stop", return_value=["Karusel"]) as stop:
            self.say("necə gedir", '@@ {"do":"stop","agent":"Karusel"}', "Yaxşı.")
            stop.assert_not_called()
            self.say("karuseli dayandır", '@@ {"do":"stop","agent":"Karusel"}', "Dayandı.")
            stop.assert_called_once()

    def test_the_voice_can_be_chosen_by_words(self):
        for order, told in (({"name": "Etherial"}, {"name": "Etherial"}), ({"name": "off"}, {"name": "off"}), ({"metal": False}, {"metal": False}),
                            ({"name": "Etherion", "metal": True}, {"name": "Etherion", "metal": True}), ({"name": "Siri"}, None), ({}, None), ({"metal": 1}, None)):
            before = self.chat.seq
            result = self.chat.do(self.chat.turn, {"do": "voice", **order}, "")
            made = [{k: v for k, v in e.items() if k in ("name", "metal")} for e in self.chat.since(before)["events"]]
            self.assertEqual((made, result is None), ([told], True) if told else ([], False))

    def test_unknown_and_broken_orders_do_nothing(self):
        for order in ('{"do":"send"}', '{"do":"delete","path":"docs"}', "[1]", '{"do":5}', "{", '{"do":"show","what":"x"}', '{"do":"voice","name":"x"}'):
            got = self.say("bax", "@@ " + order, "Olmadı.")
            self.assertFalse([e for e in got if e["type"] == "do"], order)
            self.assertEqual(self.text(got), "Olmadı.")

    def test_one_at_sign_is_an_order_too_and_an_address_is_not(self):
        got = self.say("aç", 'E-poçt: a@b.az, @ad.\n@ {"do":"open","path":"docs"}', "")
        self.assertEqual(self.text(got).strip(), "E-poçt: a@b.az, @ad.")
        self.assertEqual([e["path"] for e in got if e["type"] == "do"], ["docs"])
        self.assertEqual(self.text(self.say("de", "ünvan a@")), "ünvan a@")

    def test_an_agent_is_found_by_the_way_people_name_it(self):
        self.card()
        for name in ("karusel", "Karusel agenti", "KARUSEL", "karu"):
            self.assertIsNotNone(self.chat.tools.card(name), name)
        for name in ("", "agent", "video"):
            self.assertIsNone(self.chat.tools.card(name), name)

    def test_looks_in_a_row_end(self):
        self.say("bax", *['@@ {"do":"find","what":"plan"}'] * 30)
        self.assertEqual(len(self.model.asked), chat.ROUNDS)

    def test_stopping_silences_the_answer(self):
        self.model.gate = threading.Event()
        self.model.answers = ['Uzun cavab.\n@@ {"do":"open","path":"docs"}']
        self.chat.say({"text": "danış"})
        with self.assertRaises(server.agentapi.Refused):
            self.chat.say({"text": "ikinci"})
        self.chat.stop()
        self.model.gate.set()
        time.sleep(0.2)
        self.assertEqual([e["type"] for e in self.chat.since(0)["events"]], ["me", "end"])
        self.assertFalse(self.chat.since(0)["busy"])

    def test_a_new_model_is_told_what_was_said(self):
        self.say("adım Aydındır", "Salam, Aydın.")
        self.card()  # the list of agents changed, so it starts anew
        self.say("adım nədir", "Aydın.")
        self.assertEqual(self.model.opened, 2)
        self.assertIn("Sən: Salam, Aydın.", self.model.asked[-1])
        self.say("sağ ol", "Buyurun.")
        self.assertNotIn("Bundan əvvəl deyilənlər", self.model.asked[-1])

    def test_a_plain_yes(self):
        for text in ("hə", "Hə, göndər.", "bəli", "OK", "başla", "yaxşı, göndər"):
            self.assertTrue(chat.agrees(text), text)
        for text in ("", "yox", "hə, amma rəngi dəyiş", "göndərmə", "nə göndərim", "yaxşı", "hə hə hə hə hə hə hə", "başlamazdan əvvəl göstər"):
            self.assertFalse(chat.agrees(text), text)
        self.assertTrue(chat.declines("yox, göndərmə"))
        self.assertFalse(chat.declines("yox, rəngi qırmızı olsun"))

    def test_the_model_has_no_tools_of_its_own(self):
        with mock.patch("agents.discovery._find_claude", return_value="claude"), mock.patch.object(chat.subprocess, "Popen") as popen, tempfile.TemporaryDirectory() as folder:
            chat.Brain(Path(folder, "empty")).open("salam")
        args, options = popen.call_args[0][0], popen.call_args[1]
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertEqual(args[args.index("--setting-sources") + 1], "")
        self.assertIn("--strict-mcp-config", args)
        self.assertEqual(Path(options["cwd"]).name, "empty")

    def test_only_the_apps_own_page_may_talk_or_listen(self):
        self.server.RequestHandlerClass.log_message = lambda *a: None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        port = self.server.server_port

        def ask(method, path, body=None, cookie=True, origin=None, kind="application/json"):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            headers = {"Content-Type": kind, "Origin": origin or f"http://127.0.0.1:{port}"}
            if cookie:
                headers["Cookie"] = f"aether{port}={self.server.token}"
            c.request(method, path, body=body, headers=headers)
            r = c.getresponse()
            out = r.status, r.read()
            c.close()
            return out
        text = json.dumps({"text": "salam"})
        with mock.patch.object(self.server.ear, "hear", return_value={"text": "a"}) as hear, mock.patch.object(self.server.ear, "wake", return_value={}), mock.patch.object(server, "open_in") as edge:
            for path in ("/api/chat", "/api/hush", "/api/warm", "/api/ear", "/api/edge"):
                self.assertEqual(ask("POST", path, text, cookie=False)[0], 403, path)
                self.assertEqual(ask("POST", path, text, origin="http://127.0.0.1:1")[0], 403, path)
            self.assertEqual(ask("POST", "/api/hear", b"x", cookie=False, kind="audio/wav")[0], 403)
            self.assertEqual(ask("POST", "/api/hear", b"x", origin="http://evil.example", kind="audio/wav")[0], 403)
            self.assertEqual(ask("POST", "/api/hear", b"{}")[0], 403)
            self.assertEqual(ask("POST", "/api/chat", text, kind="audio/wav")[0], 403)
            hear.assert_not_called()
            edge.assert_not_called()
            self.assertEqual(ask("GET", "/api/chat?after=0", cookie=False)[0], 403)
            self.assertEqual(ask("GET", "/api/chat?after=x")[0], 404)
            self.assertEqual(self.chat.since(0)["last"], 0)
            self.assertEqual(ask("POST", "/api/hear", b"x", kind="audio/wav")[0], 200)
            with mock.patch.object(self.server.mouth, "say", return_value=b"RIFF") as say, mock.patch.object(self.server.mouth, "names", return_value=["Etherion 1.0"]):
                self.assertEqual(ask("POST", "/api/mouth", text, cookie=False)[0], 403)
                self.assertEqual(ask("POST", "/api/mouth", text, origin="http://evil.example")[0], 403)
                say.assert_not_called()
                self.assertEqual(ask("POST", "/api/mouth", text), (200, b"RIFF"))
                self.assertEqual(json.loads(ask("POST", "/api/mouth", "{}")[1]), {"voices": ["Etherion 1.0"], "loading": False})
                say.side_effect = server.agentapi.Refused("no_mouth", "yox")
                self.assertEqual(ask("POST", "/api/mouth", text)[0], 400)
            self.assertEqual(ask("POST", "/api/chat", text)[0], 200)
            self.assertIn(b"salam", ask("GET", "/api/chat?after=0")[1])


ECHO = """import json, sys
while True:
    line = sys.stdin.buffer.readline()
    if not line: break
    head = json.loads(line); raw = sys.stdin.buffer.read(head["size"])
    print(json.dumps({"text": f"{len(raw)} {head['names']}"}), flush=True)
"""


class EarTest(unittest.TestCase):
    def sound(self, seconds=1, rate=16000, channels=1):
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(b"\1\0" * int(seconds * rate) * channels)
        return out.getvalue()

    def make(self, code=ECHO):
        made = ear.Ear(lambda: ["Layihəm"], [sys.executable, "-c", code])
        self.addCleanup(made.close)
        return made

    def test_the_sound_and_the_names_reach_the_worker_and_it_is_kept(self):
        made = self.make()
        got = made.hear(self.sound())["text"]
        self.assertTrue(got.startswith("32000 "))
        self.assertIn("Layihəm", got)
        first = made.process
        made.hear(self.sound(2))
        self.assertIs(made.process, first)
        made.rest()
        self.assertIsNotNone(first.poll())
        self.assertTrue(made.hear(self.sound())["text"])  # and it comes back

    def test_only_short_plain_sound(self):
        made = self.make()
        for raw in (None, b"", b"RIFFxxxx", self.sound(rate=8000), self.sound(channels=2), self.sound(0), self.sound(ear.LONGEST + 1)):
            with self.assertRaises(server.agentapi.Refused):
                made.hear(raw)
        self.assertIsNone(made.process)

    def test_a_worker_that_dies_is_an_answer_not_a_hang(self):
        made = self.make("import sys; sys.stdin.buffer.readline()")
        with self.assertRaises(server.agentapi.Refused):
            made.hear(self.sound())
        self.assertIsNone(made.process)

    def test_the_best_model_that_works_is_taken(self):
        import ear_worker
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            self.assertEqual(list(ear_worker.choices(home)), [("small", "cpu", "int8")])
            (home / "model").mkdir()
            (home / "model" / "model.bin").write_bytes(b"x")
            tried = []

            class Whisper:
                def __init__(self, name, device, **options):
                    self.device = device
                    tried.append((Path(name).name, device, options["local_files_only"]))

                def transcribe(self, *a, **k):
                    if self.device == "cuda":  # the card's library is missing
                        raise RuntimeError("cublas64_12.dll is not found")
                    return iter(()), None
            with mock.patch.dict(sys.modules, {"faster_whisper": mock.Mock(WhisperModel=Whisper), "numpy": mock.Mock()}):
                self.assertEqual(ear_worker.load(home)[1], "model cpu")
            self.assertEqual(tried, [("model", "cuda", True), ("model", "cpu", True)])

    def test_a_missing_model_is_said(self):
        with self.assertRaises(server.agentapi.Refused) as e:
            self.make("import sys; sys.stdin.buffer.readline(); sys.stdin.buffer.read(32000); print('{\"error\": \"missing\"}', flush=True)").hear(self.sound())
        self.assertIn("faster-whisper", e.exception.message)


class SoundsTest(unittest.TestCase):
    """The page shows `Linux`, the voice says `linuks`, however the answer is cut into pieces."""

    def run_through(self, text, size):
        sounds, shown, said = chat.Sounds(), "", ""
        for k in range(0, len(text), size):
            a, b = sounds.feed(text[k:k + size])
            self.assertNotRegex(a + b, "[⟨⟩]")
            shown, said = shown + a, said + b
        a, b = sounds.feed("", end=True)
        return shown + a, said + b

    def test_word_and_sound_go_their_own_ways(self):
        for text, shown, said in (
            ("Linux⟨linuks⟩, bash-da⟨bəşdə⟩ yazılıb.", "Linux, bash-da yazılıb.", "linuks, bəşdə yazılıb."),
            ("Bu «Shakespeare»⟨şekspir⟩ deyil", "Bu «Shakespeare» deyil", "Bu şekspir» deyil"),
            ("Son söz Linux.⟨linuks⟩", "Son söz Linux.", "Son söz linuks."),
            ("Adi cümlə, heç nə yoxdur.\nİkinci", "Adi cümlə, heç nə yoxdur.\nİkinci", "Adi cümlə, heç nə yoxdur.\nİkinci"),
            ("Boş Go⟨⟩ və yarımçıq Rust⟨ra", "Boş Go və yarımçıq Rustra", "Boş Go və yarımçıq Rustra"),
        ):
            for size in (1, 2, 3, 7, 200):
                self.assertEqual(self.run_through(text, size), (shown, said))

    def test_the_list_is_stronger_than_the_model(self):
        sounds = chat.Sounds({"windows": "vindous"})
        self.assertEqual(sounds.feed("Windows-da⟨vindovsda⟩ «Windows»⟨vindovs⟩ Rust⟨rast⟩ ")[1], "Windows-da «Windows» rast ")

    def test_who_it_is_comes_first_and_may_be_missing(self):
        self.assertTrue(chat.who().startswith("# IDENTITY"))
        with mock.patch.object(chat, "IDENTITY", Path("yoxdur.md")):
            self.assertEqual(chat.who(), "")

    def test_orders_are_cleared_of_sounds(self):
        reader = chat.Reader()
        reader.feed('@@ {"do":"find","what":"Linux⟨linuks⟩ karusel"}', end=True)
        self.assertEqual(reader.orders, [{"do": "find", "what": "Linux karusel"}])

    def test_the_list_of_sounds_is_safe_in_the_page(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "oxunus.txt")
            path.write_text("# qeyd = yox\nlinux = linuks\nx = </script>\nboş =\n", encoding="utf-8")
            with mock.patch.object(chat, "SAYINGS", path):
                self.assertEqual(json.loads(server.sayings()), {"linux": "linuks", "x": "</script>"})
                self.assertNotIn("<", server.sayings())
            with mock.patch.object(chat, "SAYINGS", Path(folder, "yoxdur.txt")):
                self.assertEqual(server.sayings(), "{}")


if __name__ == "__main__":
    unittest.main()
