"""The voice behind AETHER's own window, without a real Edge:  python -B -m unittest app.test_speaker"""
import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from app import server, speaker
from app.test_server import FakeAgents

Refused = server.speaker.Refused  # the class the server itself has loaded


class Edge:
    """A process that only says whether it lives."""
    pid = 0

    def __init__(self):
        self.code = None

    def poll(self):
        return self.code

    def kill(self):
        self.code = 1


class SpeakerTest(unittest.TestCase):
    def setUp(self):
        self.started = []
        self.voice = server.speaker.Speaker(self.open)
        self.addCleanup(self.voice.close)
        for patch in (mock.patch.object(server.speaker.subprocess, "run", side_effect=OSError), mock.patch.object(server.speaker, "START", 2)):
            patch.start()
            self.addCleanup(patch.stop)

    def open(self, ready=2):
        self.started.append(Edge())
        if ready is not None:
            threading.Timer(0.05, lambda: self.voice.tell({"ready": ready})).start()
        return self.started[-1]

    def test_says_and_reports_every_word(self):
        self.assertEqual(self.voice.wake(), {"at": 0})
        self.voice.say({"id": 7, "text": "Salam dünya", "name": "Babək"})
        self.assertEqual(self.voice.next(0), {"at": 1, "todo": [{"id": 7, "text": "Salam dünya", "name": "Babək"}]})
        for told in ({"ev": "start"}, {"ev": "word", "at": 6}, {"ev": "end"}):
            self.voice.tell({"id": 7, **told})
        got = self.voice.since(0)
        self.assertEqual([(e["ev"], e["at"]) for e in got["said"]], [("start", 0), ("word", 6), ("end", 0)])
        self.assertEqual((got["at"], got["alive"]), (3, True))
        self.voice.wake()
        self.assertEqual(len(self.started), 1)  # one Edge is enough

    def test_silence_drops_what_was_not_said_yet(self):
        self.voice.wake()
        for n in (1, 2):
            self.voice.say({"id": n, "text": "a", "name": ""})
        self.voice.hush()
        self.voice.say({"id": 3, "text": "b", "name": ""})
        self.assertEqual([job.get("id", "hush") for job in self.voice.next(0)["todo"]], ["hush", 3])

    def test_no_edge_no_voices_or_no_answer_is_said_plainly(self):
        for start in (lambda: None, lambda: self.open(ready=0), lambda: self.open(ready=None)):
            self.voice.start = start
            with self.assertRaises(Refused) as no:
                self.voice.wake()
            self.assertEqual(no.exception.code, "no_voice")
            self.assertFalse(self.voice.alive())
        with self.assertRaises(Refused):
            self.voice.say({"id": 1, "text": "a", "name": ""})

    def test_starts_again_after_edge_ended_and_tells_the_page(self):
        self.voice.wake()
        self.started[0].code = 0
        self.assertFalse(self.voice.since(0)["alive"])
        self.voice.wake()
        self.assertEqual(len(self.started), 2)

    def test_refuses_what_is_not_an_utterance(self):
        self.voice.wake()
        for body in ({}, {"id": "1", "text": "a", "name": ""}, {"id": 1, "text": "", "name": ""}, {"id": 1, "text": "a" * 2001, "name": ""}, {"id": True, "text": "a", "name": ""}, {"id": 1, "text": "a", "name": None}):
            with self.assertRaises(Refused):
                self.voice.say(body)
        for told in (None, [], "x"):
            with self.assertRaises(Refused):
                self.voice.tell(told)
        self.voice.tell({"id": 1, "ev": "run"})
        self.assertEqual(self.voice.at, 0)

    def test_closing_frees_everyone_who_waits(self):
        self.voice.wake()
        ends = []
        waiting = [threading.Thread(target=lambda: ends.append(self.voice.since(0)["alive"])), threading.Thread(target=self.wait_next, args=(ends,))]
        for thread in waiting:
            thread.start()
        time.sleep(0.1)
        self.voice.close()
        for thread in waiting:
            thread.join(3)
        self.assertEqual(sorted(map(str, ends)), ["False", "closed"])
        with self.assertRaises(Refused):
            self.voice.wake()
        self.assertEqual(len(self.started), 1)

    def wait_next(self, ends):
        try:
            self.voice.next(0)
        except Refused as e:
            ends.append(e.code)


class SpeakerPageTest(unittest.TestCase):
    """Over HTTP: the same key as for the rest of AETHER."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = server.make(0, journal=Path(folder.name, "journal.jsonl"), agents=FakeAgents())
        self.server.RequestHandlerClass.log_message = lambda *a: None
        self.server.speaker = mock.Mock(next=lambda n: {"at": n, "todo": []}, since=lambda n: {"at": n, "said": [], "alive": True},
                                        wake=lambda: {"at": 0}, say=lambda b: {"said": b["text"]}, hush=lambda: {"hushed": True}, tell=lambda t: {"told": t})
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, key=True):
        port = self.server.server_port
        link = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.addCleanup(link.close)
        headers = {"Cookie": f"aether{port}={self.server.token}"} if key else {}
        if body is not None:
            headers.update({"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
        link.request(method, path, None if body is None else json.dumps(body), headers)
        got = link.getresponse()
        return got, got.read()

    def test_page_opens_with_the_key_only(self):
        self.assertEqual(self.ask("GET", "/speaker", key=False)[0].status, 403)
        got, _ = self.ask("GET", f"/?t={self.server.token}&speaker", key=False)
        self.assertEqual((got.status, got.getheader("Location")), (303, "/speaker"))
        got, page = self.ask("GET", "/speaker")
        self.assertIn(b"SpeechSynthesisUtterance", page)
        self.assertIn("default-src 'none'", got.getheader("Content-Security-Policy"))

    def test_every_call_reaches_its_own_part(self):
        for body, key in (({}, "at"), ({"id": 1, "text": "a", "name": ""}, "said"), ({"hush": True}, "hushed"), ({"tell": {"ready": 1}}, "told")):
            got, raw = self.ask("POST", "/api/speaker", body)
            self.assertEqual(got.status, 200)
            self.assertIn(key, json.loads(raw))
        self.assertEqual(self.ask("POST", "/api/speaker", {}, key=False)[0].status, 403)
        self.assertIn("todo", json.loads(self.ask("GET", "/api/speaker?next=0")[1]))
        self.assertIn("alive", json.loads(self.ask("GET", "/api/speaker?after=3")[1]))
        for bad in ("", "?next=-1", "?after=x", "?next=9999999999999"):
            self.assertEqual(self.ask("GET", "/api/speaker" + bad)[0].status, 404)

    def test_each_port_has_an_edge_profile_of_its_own(self):
        one, two = (speaker.arguments("http://127.0.0.1/", port)[0] for port in (1, 2))
        self.assertNotEqual(one, two)


if __name__ == "__main__":
    unittest.main()
