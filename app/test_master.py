import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import server
from app.server import agentapi, build, master


class MasterTest(unittest.TestCase):
    """The master folder can be changed while AETHER is open; each one keeps its own agents."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.one, self.two = self.home / "Bir", self.home / "İki"
        for folder in (self.one / "video", self.two / "kod", self.two / "BurPro"):
            folder.mkdir(parents=True)
            (folder / "a.md").write_text(folder.name, encoding="utf-8")
        for patch in (mock.patch.object(build, "ROOT", self.one),):
            patch.start()
            self.addCleanup(patch.stop)
        # Test folders live under AppData and the person's own folder, which are closed to the real choice.
        system = mock.patch.dict(master.os.environ)
        system.start()
        self.addCleanup(system.stop)
        for name in ("APPDATA", "LOCALAPPDATA"):
            master.os.environ.pop(name, None)
        self.runs = []
        fake = mock.Mock(runs=lambda: self.runs, providers=lambda: [{"id": "claude", "closes": ["read", "work"], "models": []}])
        self.agents = agentapi.Agents(self.home / "data" / "journal.jsonl", fake)
        self.answer, self.root_txt = "", self.home / "root.txt"
        self.master = master.Master(self.agents, self.root_txt, lambda start: self.answer)

    def code(self, work, *args):
        with self.assertRaises(agentapi.Refused) as raised:
            work(*args)
        return raised.exception.code

    def card(self, name, folder):
        return self.agents.card({"name": name, "provider": "claude", "model": "m", "effort": "", "folder": folder, "mode": "work", "note": ""})

    def test_a_new_folder_comes_from_the_window_and_an_old_one_from_the_list(self):
        self.assertEqual(self.code(self.master.change, str(self.two)), "unknown")  # the page cannot name one by itself
        self.assertTrue(self.master.pick()["folders"][0]["now"])  # closed without a choice: nothing changes
        self.assertEqual((build.ROOT, self.root_txt.exists()), (self.one, False))
        self.answer = str(self.two)
        found = self.master.pick()["folders"]
        self.assertEqual([(f["name"], f["now"]) for f in found], [("İki", True), ("Bir", False)])
        self.assertEqual((build.ROOT, self.root_txt.read_text(encoding="utf-8").strip()), (self.two, str(self.two)))
        self.assertEqual([f["path"] for f in self.agents.folders()], ["", "kod"])
        self.master.change(str(self.one))
        self.assertEqual((build.ROOT, self.root_txt.read_text(encoding="utf-8").strip()), (self.one, str(self.one)))

    def test_each_folder_keeps_its_own_agents(self):
        first = self.card("Video", "video")["id"]
        self.answer = str(self.two)
        self.master.pick()
        self.assertEqual(self.agents.info()["cards"], [])
        self.card("Kod", "kod")
        self.assertEqual(self.code(self.agents.card, {"id": first, "remove": True}), "unknown_card")
        self.master.change(str(self.one))
        self.assertEqual([c["name"] for c in self.agents.info()["cards"]], ["Video"])

    def test_cards_from_before_belong_to_the_open_folder(self):
        old = {"id": "x", "name": "Video", "provider": "claude", "model": "m", "effort": "", "folder": "video", "mode": "work", "note": ""}
        self.agents.cards.path.parent.mkdir(exist_ok=True)
        self.agents.cards.path.write_text(json.dumps([old]), encoding="utf-8")
        self.assertEqual([c["name"] for c in agentapi.Agents(self.agents.journal, self.agents.module).mine()], ["Video"])

    def test_not_while_an_agent_works_or_waits(self):
        self.answer = str(self.two)
        for change in (lambda: self.runs.append({"finished": None}), lambda: self.agents.working.update(x="video"),
                       lambda: self.agents.queue.append({"error": ""}), lambda: setattr(self.agents, "beginning", 1)):
            self.runs.clear(), self.agents.working.clear(), self.agents.queue.clear()
            change()
            self.assertEqual(self.code(self.master.pick), "busy")
            self.assertEqual((build.ROOT, self.root_txt.exists()), (self.one, False))

    def test_folders_that_cannot_be_the_master(self):
        for path, code in ((self.home.anchor, "too_wide"), (Path.home(), "too_wide"), (Path.home().parent, "too_wide"),
                           (master.os.environ["SystemRoot"], "too_wide"), (self.two / "BurPro", "closed"), (self.home / "yoxdur", "missing"),
                           (self.one / "video" / "a.md", "missing")):
            self.answer = str(path)
            self.assertEqual(self.code(self.master.pick), code, path)
        with mock.patch.object(master, "MOST", 1):
            self.answer = str(self.two)
            self.assertEqual(self.code(self.master.pick), "too_many")
        self.assertEqual(build.ROOT, self.one)

    def test_finished_work_is_on_the_map_and_leftovers_are_not(self):
        for name in ("out/post/1.png", "out/.linux-bundle/a.js", "node_modules/x/a.js", ".git/config"):
            path = self.one / "video" / name
            path.parent.mkdir(parents=True)
            path.write_bytes(b"x")
        self.assertEqual(server.Map().current().files, {"video/a.md", "video/out/post/1.png"})

    def test_the_map_follows(self):
        page = server.Map()
        self.assertEqual(page.current().files, {"video/a.md"})
        self.answer = str(self.two)
        self.master.pick()
        self.assertIn("kod/a.md", page.current().files)
        self.assertNotIn("video/a.md", page.current().files)
