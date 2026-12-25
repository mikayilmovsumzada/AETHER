import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.server import agentapi, build, rest


class RestTest(unittest.TestCase):
    """What the map leaves out can still be seen, but closed names stay closed."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ("a/x.md", "a/node_modules/lib/index.js", "a/node_modules/lib/.env", "a/.git/config", "a/dist/page.html", "a/.next/data.db", "a/.env"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x", encoding="utf-8")
        patch = mock.patch.object(build, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def test_skipped_folders_are_named_and_opened_one_level_at_a_time(self):
        self.assertEqual(rest.tops()["folders"], ["a/.git", "a/.next", "a/dist", "a/node_modules"])
        self.assertEqual(rest.look("a/node_modules"), {"dirs": ["lib"], "files": [], "more": 0})
        self.assertEqual({f["p"]: f["x"] for f in rest.look("a/node_modules/lib")["files"]}, {"a/node_modules/lib/index.js": 0, "a/node_modules/lib/.env": 1})
        self.assertEqual([f["x"] for f in rest.look("a/.git")["files"] + rest.look("a/.next")["files"]], [1, 1])

    def test_only_open_names_can_be_read(self):
        for path in ("a/node_modules/lib/index.js", "a/dist/page.html"):
            self.assertTrue(rest.opens(path), path)
        for path in ("a/node_modules/lib/.env", "a/.git/config", "a/.next/data.db", "a/.env", "a/x.md", "a/dist", "a/dist/../.env", "a/dist/yox.html",
                     "../x", "", "a\\dist\\page.html", str(self.root / "a/dist/page.html")):
            self.assertFalse(rest.opens(path), path)

    def test_links_and_ordinary_folders_are_refused(self):
        outside = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (outside / "s.txt").write_text("x", encoding="utf-8")
        import _winapi
        _winapi.CreateJunction(str(outside), str(self.root / "a/dist/link"))
        self.assertEqual(rest.look("a/dist")["dirs"], [])
        self.assertFalse(rest.opens("a/dist/link/s.txt"))
        for path in ("a/dist/link", "a", "", "a/dist/.."):
            with self.assertRaises(agentapi.Refused):
                rest.look(path)
