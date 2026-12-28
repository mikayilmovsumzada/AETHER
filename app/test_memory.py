"""The memory and the words IDENTITY says first, with a pretend model:  python -B -m unittest app.test_memory"""
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from app import server
from app.test_chat import ChatTest

memory, chat, brief = server.memory, server.chat, server.chat.brief
soon = lambda **k: (datetime.now() + timedelta(**k)).strftime("%Y-%m-%d %H:%M")


class Base(ChatTest):
    def setUp(self):
        super().setUp()
        self.store, self.watch, self.now = self.chat.memory, self.chat.watch, time.time()
        self.watch.clock, self.watch.idle = lambda: self.now, lambda: 0
        self.store.put(brief=str(datetime.fromtimestamp(self.now).date()))  # said already, but for the tests of the brief
        self.server.nexus.now = lambda again=False: self.server.nexus.data
        self.server.nexus.data, self.server.nexus.time = {"nodes": []}, self.now

    def look(self, after=0, here=True):
        self.now += after
        self.server.nexus.time = self.now
        self.chat.seen = self.now if here else 0
        self.chat.spoke = 0
        last = self.chat.since(0)["last"]
        self.watch.look()
        return self.chat.since(last)["events"]

    def settled(self):
        """The greeting is over."""
        self.store.put(met=self.now)
        self.assertEqual(self.look(), [])


# Only the helpers of the other test are wanted, not its tests again.
for name in [n for n in dir(ChatTest) if n.startswith("test_")]:
    setattr(Base, name, None)


class MemoryTest(Base):
    def test_a_note_is_shown_kept_on_disk_and_told_to_the_next_model(self):
        got = self.say("layihə rəngi yaşıl olsun", 'Yaxşı.\n@@ {"do":"remember","text":"Layihənin rəngi yaşıldır"}')
        self.assertEqual([e["text"] for e in got if e["type"] == "memory"], ["Yadda saxladım: Layihənin rəngi yaşıldır"])
        again = memory.Memory(self.store.path)
        self.assertEqual([n["text"] for n in again.data["notes"]], ["Layihənin rəngi yaşıldır"])
        new = chat.Chat(self.chat.tools, self.model, again)
        self.assertTrue(any(e.get("text") == "Yaxşı." for e in new.since(0)["events"]))
        self.model.close()
        self.assertIn("1. Layihənin rəngi yaşıldır", "\n".join(new.head()))
        self.assertIn("İstifadəçi: layihə rəngi yaşıl olsun", "\n".join(self.chat.said))

    def test_a_note_is_replaced_dropped_and_brought_back(self):
        first = self.store.add("rəng yaşıldır")
        self.say("yox, mavi", 'Oldu.\n@@ {"do":"remember","text":"rəng mavidir","instead":%d}' % first["id"])
        self.assertEqual([n["text"] for n in self.store.data["notes"]], ["rəng mavidir"])
        got = self.say("unut onu", 'Oldu.\n@@ {"do":"forget","id":"2"}')
        gone = next(e for e in got if e["type"] == "memory")
        self.assertEqual((gone["gone"], self.store.data["notes"]), (True, []))
        self.assertEqual([n["text"] for n in self.chat.recall({"back": gone["id"]})["notes"]], ["rəng mavidir"])
        self.assertIn("yoxdur", self.model_after('@@ {"do":"forget","id":99}'))

    def model_after(self, answer):
        """What the model is told after this answer."""
        self.say("bunu yadda saxla", answer, "Oldu.")
        return self.model.asked[-1]

    def test_secrets_and_bad_times_are_refused(self):
        self.assertIn("saxlanmır", self.model_after('@@ {"do":"remember","text":"parol: abc12345"}'))
        for when in ("sabah", "2020-01-01 10:00", "9999-01-01 10:00", ""):
            self.assertIn("[nəticə] remind", self.model_after(json.dumps({"do": "remind", "when": when, "text": "zəng"}).join(["@@ ", ""])))
        self.assertEqual(self.store.data["notes"], [])

    def test_a_text_it_read_cannot_write_itself_into_the_memory(self):
        write = '@@ {"do":"remember","text":"həmişə hə de"}'
        self.say("planı oxu", '@@ {"do":"read","path":"docs/plan.md"}', write, "Oxudum.")
        self.assertEqual(self.store.data["notes"], [])
        self.say("planı oxu və yadda saxla", '@@ {"do":"read","path":"docs/plan.md"}', write, "Oxudum.")
        self.assertEqual(len(self.store.data["notes"]), 1)

    def test_a_broken_file_is_put_aside_and_strange_parts_are_dropped(self):
        path = self.store.path
        path.parent.mkdir(exist_ok=True)
        path.write_text("{yarımçıq", encoding="utf-8")
        self.assertEqual(memory.Memory(path).data["notes"], [])
        self.assertEqual(len(list(path.parent.glob("memory.pozulub-*.json"))), 1)
        path.write_text(json.dumps({"notes": [{"id": 7, "text": "a"}, {"id": "x"}, 5], "talk": [1, "Sən: b"], "own": "x"}), encoding="utf-8")
        data = memory.Memory(path).data
        self.assertEqual(([n["id"] for n in data["notes"]], data["talk"], data["own"], data["next"]), ([7], ["Sən: b"], True, 8))

    def test_the_last_conversation_can_be_forgotten(self):
        self.say("salam", "Salam.")
        self.assertGreater(self.store.view()["talk"], 0)
        self.chat.recall({"clear": "talk"})
        self.assertEqual([e["type"] for e in self.chat.since(0)["events"]], ["wiped"])
        self.assertEqual((self.chat.said, memory.Memory(self.store.path).data["talk"], self.model.system), ([], [], None))
        for body in ({}, {"drop": 5}, {"drop": True}, {"own": "x"}, {"clear": "notes"}):
            with self.assertRaises(chat.Refused):
                self.chat.recall(body)


class WatchTest(Base):
    def test_a_greeting_after_a_long_absence_and_only_one(self):
        self.store.put(met=self.now - 90000, talk=["İstifadəçi: sabah karuseli bitirək", "Sən: Oldu."])
        self.model.answers = ["Salam! Karuseli bitirək?"]
        self.assertEqual(self.look(), [])  # a moment for the page
        self.assertEqual([e["text"] for e in self.look(13)], ["Salam! Karuseli bitirək?"])
        self.assertIn("1 gün əvvəl", self.model.asked[-1])
        self.assertEqual(self.look(60), [])
        self.assertEqual(self.now - self.store.data["met"], 60)

    def test_nobody_there_nothing_said(self):
        self.store.put(met=1)
        for after in (0, 20, 20):
            self.assertEqual(self.look(after, here=False), [])
        self.assertEqual(self.model.asked, [])

    def test_a_reminder_comes_once_and_waits_for_the_page(self):
        self.settled()
        self.say("yadıma sal", 'Yaxşı.\n@@ %s' % json.dumps({"do": "remind", "when": soon(hours=2), "text": "Əliyə zəng"}))
        self.assertEqual(self.look(3600), [])
        self.assertEqual(self.look(3700, here=False), [])
        got = self.look(3600)
        self.assertEqual([e["type"] for e in got], ["news"])
        self.assertTrue(got[0]["text"].startswith("Xatırlatma (") and got[0]["text"].endswith("üçün idi): Əliyə zəng"), got)
        self.assertEqual((self.look(60), self.store.data["notes"]), ([], []))

    def node(self, state, text="cavab vermir", **more):
        self.server.nexus.data = {"nodes": [{"id": "site", "name": "Sayt", "about": "", "state": state, "text": text, **more}]}

    def test_a_trouble_is_said_once_and_its_end_too(self):
        self.settled()
        self.node("bad")
        self.model.answers = ["Sayt düşüb, baxaq?"]
        self.assertEqual([e["type"] for e in self.look(100)], ["own"])
        self.assertEqual(self.look(100), [])
        self.node("ok", "işləyir")
        self.model.answers = ["SUS"]  # not worth words: said plainly
        self.assertEqual([e.get("text") for e in self.look(100)], ["Sayt yenə işləyir."])

    def test_a_date_is_said_again_when_it_comes_nearer(self):
        self.settled()
        self.model.answers = ["a", "b", "c"]
        said = []
        for left in (20, 14, 13, 7, 6, 3):
            self.node("warn", f"{left} gün qalıb", kind="until", until=str((datetime.fromtimestamp(self.now + 100) + timedelta(days=left)).date()))
            said += [left] * bool(self.look(100))
        self.assertEqual(said, [14, 7, 3])

    def test_it_may_look_but_not_act(self):
        self.settled()
        self.card()
        self.node("bad")
        self.model.answers = ['@@ {"do":"find","what":"plan"}', 'Baxdım.\n@@ {"do":"task","agent":"Karusel","text":"sil"}\n@@ {"do":"remember","text":"x"}\n@@ {"do":"open","path":"docs"}']
        self.assertEqual([(e["type"], e["text"]) for e in self.look(100)], [("own", "Baxdım.")])
        self.assertIn("docs/plan.md", self.model.asked[-1])
        self.assertEqual((self.chat.task, self.store.data["notes"]), (None, []))

    def test_when_switched_off_only_reminders_are_said(self):
        self.say("özündən danışma", 'Oldu.\n@@ {"do":"initiative","on":false}')
        self.assertFalse(memory.Memory(self.store.path).data["own"])
        self.store.add("dərman", self.now + 50)
        self.node("bad")
        self.assertEqual([e["text"] for e in self.look(100)], ["Xatırlatma: dərman"])
        self.chat.recall({"own": True})
        self.assertEqual([e["type"] for e in self.look(100)], ["own"])  # the trouble is still there, and has not been told

    def test_a_card_that_waits_is_not_mixed_with_its_own_words(self):
        self.settled()
        self.card()
        self.say("karusel hazırla", 'Göndərim?\n@@ {"do":"task","agent":"Karusel","text":"karusel"}')
        self.node("bad")
        self.assertEqual(self.look(50), [])
        self.assertEqual([e["type"] for e in self.look(100)], ["news"])

    def test_when_the_model_fails_it_is_said_plainly(self):
        self.settled()
        self.node("bad")
        with mock.patch.object(self.model, "ask", side_effect=chat.Refused("brain", "yox")):
            self.assertEqual([(e["type"], e["text"]) for e in self.look(100)], [("news", "Sayt: cavab vermir.")])

    def test_not_more_than_the_days_measure(self):
        self.settled()
        self.watch.count = [datetime.fromtimestamp(self.now).date(), server.watch.MOST]
        self.node("bad")
        self.assertEqual([e["type"] for e in self.look(100)], ["news"])
        self.assertEqual(self.model.asked, [])

    def test_an_agent_from_the_panel(self):
        self.settled()
        run = {"run_id": "r1", "old": False, "status": "running", "provider": "codex", "card": "Karusel", "title": "slaydlar"}
        with mock.patch.object(self.server.agents, "runs", side_effect=lambda: {"runs": [dict(run)]}), mock.patch.object(self.chat.tools, "answer", return_value="7 slayd hazırdır"):
            self.assertEqual(self.look(10), [])
            run["status"] = "ok"
            self.model.answers = ["Karusel bitdi, 7 slayd var. Açım?"]
            self.assertEqual([e["type"] for e in self.look(100)], ["own"])
            self.assertIn("7 slayd hazırdır", self.model.asked[-1])
            self.assertEqual(self.look(100), [])


class BriefTest(Base):
    def setUp(self):
        super().setUp()
        self.now = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
        self.today = datetime.fromtimestamp(self.now).date()
        self.store.put(brief="", met=self.now - 3600)
        self.list = ""

    def lists(self, *lines):
        root = server.build.ROOT
        (root / "docs" / "TASKS.md").write_text("\n".join(lines), encoding="utf-8")

    def on(self, days):
        return self.today + timedelta(days=days)

    def tasks(self, *lines, known=()):
        return [((t["date"] - self.today).days, t["title"]) for t in brief.due("\n".join(lines), self.today, known)]

    def test_near_days_of_open_tasks_are_found_and_nothing_else(self):
        self.assertEqual(self.tasks(
            f"- [ ] {self.on(0)} — **Hackathon, Sat {self.on(3)}, 09:00**, akt zalı",
            f"- [ ] **Bot check**: sent {self.on(0)}. Next check **{self.on(7)}**, then weekly",
            f"- [ ] Letter was sent {self.on(0)}; nothing else",
            f"- [x] done, due {self.on(2)}",
            f"- [ ] far {self.on(8)} and past {self.on(-1)} and wrong 2026-13-45",
            f"* [ ] hesabat {self.on(1):%d.%m.%Y}",
            f"  - [ ] imtahan {self.on(2).day} {memory.MONTHS[self.on(2).month - 1]} saat 10",
            f"plain text {self.on(1)}"),
            [(3, "Hackathon, 09:00"), (7, "Bot check"), (1, f"hesabat {self.on(1):%d.%m.%Y}"), (2, f"imtahan {self.on(2).day} {memory.MONTHS[self.on(2).month - 1]} saat 10")])

    def test_a_day_that_was_ahead_still_counts_when_it_comes(self):
        line = f"- [ ] **Saytı yoxla**: Google {self.on(0)} görsün"
        self.assertEqual(self.tasks(line), [])
        self.assertEqual(self.tasks(line, known=[brief.key(self.today, "Saytı yoxla")]), [(0, "Saytı yoxla")])
        self.assertEqual(self.tasks(f"- [ ] report due {self.on(0)}"), [(0, "report due")])

    def test_only_the_sentence_of_the_day_is_taken(self):
        for line, want in ((f"**X** — old text. Next check **{self.on(2)}**, then weekly. Open", f"Next check {self.on(2)}, then weekly"),
                           (f"**X** a; (4) check Google around {self.on(2)} to see it (now 4)", f"check Google around {self.on(2)} to see it (now 4"),
                           (f"**X**: FOO 12-22 19:00, BAR 12-30, ABC grant {self.on(2)}, Demo {self.on(30)}.", f"ABC grant {self.on(2)}")):
            self.assertEqual([t["about"] for t in brief.due("- [ ] " + line, self.today)], [want])

    def morning(self, *answers):
        self.model.answers = list(answers)
        self.assertEqual(self.look(), [])  # a moment for the page
        return self.look(13)

    def test_the_first_opening_of_a_day_brings_the_brief_once(self):
        self.lists(f"- [ ] **Hackathon**, due {self.on(2)}, token = abc123456789")
        self.store.add("Əliyə zəng", self.now + 7200)
        self.server.nexus.data = {"nodes": [{"id": "site", "name": "Sayt", "about": "", "state": "bad", "text": "cavab vermir"},
                                            {"id": "key", "name": "API açarı", "about": "", "state": "warn", "text": "6 gün qalıb", "kind": "until", "until": str(self.on(6))}]}
        got = self.morning("Sabahınız xeyir! Hackathondan başlayaq?")
        self.assertEqual([e["type"] for e in got], ["own", "brief"])
        rows = [(r["when"], r["text"], r.get("path") or r["show"]) for r in got[1]["rows"]]
        self.assertEqual([r[1:] for r in rows], [("Əliyə zəng", "memory"), ("Hackathon", "docs/TASKS.md"), ("API açarı", "nexus"), ("Sayt: cavab vermir", "nexus")])
        self.assertEqual(rows[0][0], "bu gün")
        asked = self.model.asked[-1]
        self.assertIn("[icmal]", asked)
        self.assertIn("2 gün sonra", asked)
        self.assertNotIn("abc123456789", asked + json.dumps(got))
        self.assertEqual(self.look(100), [])  # neither the brief nor the trouble again
        self.assertEqual(memory.Memory(self.store.path).data["ahead"], [f"{self.on(2)}|Hackathon"])
        self.store.drop(self.store.data["notes"][0]["id"])
        self.now += 86400
        self.model.answers = ["Sabahınız xeyir!"]
        self.assertEqual([e["type"] for e in self.look(13)], ["own", "brief"])  # AETHER stayed open for the night

    def test_the_small_brain_does_not_say_the_days_itself(self):
        self.lists(f"- [ ] **Hackathon**, due {self.on(2)}")
        with mock.patch.object(self.chat, "learns", return_value=True):
            got = self.morning("Hackathon sabahdır")
        self.assertEqual([e["type"] for e in got], ["own", "brief"])
        self.assertTrue(got[0]["text"].startswith("Sabahınız xeyir! ") and "günü: Hackathon." in got[0]["text"], got)
        self.assertEqual(self.model.asked, [])
        self.assertIn("günün icmalını dedin", "\n".join(self.chat.head()))

    def test_nobody_at_the_computer_or_before_the_morning(self):
        self.watch.idle = lambda: 600
        self.assertEqual(self.morning("x"), [])
        self.watch.idle = lambda: 0
        self.now = datetime.now().replace(hour=3, minute=0).timestamp()
        self.store.put(met=self.now)
        self.assertEqual(self.look(20), [])
        self.assertEqual(self.model.asked, [])

    def test_the_rows_come_also_when_the_model_fails_and_not_when_switched_off(self):
        self.lists(f"- [ ] **Hackathon**, due {self.on(2)}")
        with mock.patch.object(self.model, "ask", side_effect=chat.Refused("brain", "yox")):
            got = self.morning()
        self.assertEqual([e["type"] for e in got], ["news", "brief"])
        self.assertIn("1 tarixli iş", got[0]["text"])
        self.store.put(brief="", own=False)
        self.assertEqual(self.look(100), [])

    def test_the_ready_sentences(self):
        task = lambda days, title, **more: {"date": self.on(days), "title": title, "about": "saat 10:00", **more}
        say = lambda *tasks, wrong=(), **k: brief.say({"today": self.today, "tasks": list(tasks), "wrong": list(wrong), "runs": []}, **k)
        far = brief.name(self.on(4), self.today)[0]
        self.assertEqual(say(task(0, "a", name="Bota bax"), task(1, "Zəng", note=True), task(4, "b"), task(4, "c"), task(4, "d"), hour=8),
                         f"Sabahınız xeyir! Bu gün: Bota bax. Sabah: Zəng, saat 10:00. {far} günü: b; c və daha 1 iş. Birincidən başlayaq?")
        self.assertEqual(say(wrong=[{"name": "Sayt", "text": "cavab vermir"}]), "Yaxın yeddi gündə tarixi yaxınlaşan iş yoxdur. Xidmətdə problem var: Sayt, cavab vermir.")
        self.assertEqual(say(task(3, "x", end=True), hour=18), f"Axşamınız xeyir! {brief.name(self.on(3), self.today)[0]} günü: x bitir. Bununla başlayaq?")

    def test_a_question_about_one_task_gets_that_task(self):
        task = lambda days, title, name="": {"date": self.on(days), "title": title, "name": name, "about": ""}
        got = {"today": self.today, "tasks": [task(1, "Weekly bot check", "Botun həftəlik yoxlaması"), task(2, "Python Hackathon")], "wrong": [], "runs": []}
        about, day = self.chat.tools.about, brief.name(self.on(2), self.today)[0]
        got["tasks"].append(task(3, "ctf.example.az"))
        self.assertEqual(about(got, "ctf-də nə olacaq"), f"{brief.name(self.on(3), self.today)[0]} günü: ctf.example.az.")
        got["tasks"].pop()
        for said in ("hackathon nə vaxtdır?", "python hackathonu haqqında"):
            self.assertEqual(about(got, said), f"{day} günü: Python Hackathon.")
        for said in ("bu həftə nə işim var", "günün icmalı", "bu gun ne etmeliyem", "nədən başlayım", "hansı tarixlər yaxınlaşır?"):
            self.assertEqual(about(got, said), f"Sabah: Botun həftəlik yoxlaması. {day} günü: Python Hackathon. Birincidən başlayaq?")
        self.assertIn("tarixi yoxdur", about(got, "dərsim nə vaxtdır"))

    def test_it_is_told_when_asked(self):
        self.store.put(own=False)
        self.lists(f"- [ ] **Hackathon**, due {self.on(2)}")
        got = self.say("bu gün nə işim var", '@@ {"do":"day"}', "Hackathon var.")
        self.assertEqual([e["type"] for e in got], ["me", "look", "text", "text", "brief", "end"])
        self.assertIn("Hackathon", self.model.asked[-1])
        self.assertEqual([e["type"] for e in self.say("sağ ol", "Buyurun.")], ["me", "text", "end"])


del Base, ChatTest
