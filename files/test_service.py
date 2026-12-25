import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.errors import AetherError
from files import read, roots, service, tree


class FileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "sample"
        self.outside = Path(temp.name) / "sample-other"
        self.root.mkdir()
        self.outside.mkdir()
        (self.outside / "outside.txt").write_text("outside", encoding="utf-8")
        self.enterContext(patch.object(service, "_ROOTS", {"sample": self.root}))

    def assert_blocked(self, path):
        for function in (tree, read):
            with self.subTest(function=function.__name__, path=path):
                with self.assertRaises(AetherError):
                    function("sample", path)

    def test_roots_tree_and_read(self):
        folder = self.root / "Sənədlər"
        folder.mkdir()
        text = "Çiçək 🌱"
        document = folder / "note.txt"
        document.write_text(text, encoding="utf-8-sig")
        (self.root / "empty.txt").touch()
        self.assertEqual(roots(), [{"id": "sample", "path": str(self.root), "writable": True}])
        self.assertEqual([entry["name"] for entry in tree("sample")], ["Sənədlər", "empty.txt"])
        listing = tree("sample", "Sənədlər")
        self.assertEqual(listing, [{
            "name": "note.txt", "path": "Sənədlər/note.txt", "closed": False,
            "dir": False, "size": document.stat().st_size, "modified": document.stat().st_mtime,
        }])
        json.dumps(listing)
        path = listing[0]["path"]
        self.assertEqual(read("sample", path), {"text": text, "truncated": False})
        self.assertEqual(read("sample", path, len(text)), {"text": text, "truncated": False})
        self.assertEqual(read("sample", r"Sənədlər\note.txt", 3), {"text": "Çiç", "truncated": True})
        self.assertEqual(read("sample", path, 0), {"text": "", "truncated": True})
        self.assertEqual(read("sample", "empty.txt", 0), {"text": "", "truncated": False})

    def test_unknown_root_and_invalid_paths(self):
        for root_id in ("missing", str(self.outside), None, []):
            with self.assertRaises(AetherError):
                tree(root_id)
            with self.assertRaises(AetherError):
                read(root_id, "outside.txt")
        for path in (
            "..", "../sample-other", "../sample-other/outside.txt",
            r"..\sample-other\outside.txt", r"child/..\..\sample-other",
            str(self.outside), str(self.outside / "outside.txt"),
            "/absolute", r"\rooted", r"C:relative", r"C:\absolute", "child/C:relative",
            r"\\server\share", r"\\?\C:\absolute", r"\\.\pipe\device", "name:stream",
            ".. /outside.txt", "file.", "NUL", "CON.txt", "bad\x00name", None, {},
        ):
            self.assert_blocked(path)

    def test_closed_entries_are_name_only(self):
        for name in (".ENV.sample", ".dev.vars.local", "test.DB-wal", "a.sqlite3", "a.pem",
                     "a.key", "id_ed25519", "auth.json", "acar.txt", "keys.pfx", "app.kdbx",
                     ".git-credentials", ".credentials.json", "client_secret.json", "id_rsa.bak",
                     "prod.env", "PROD.ENV.bak", "ID_ED25519.old", "client_secret_sample.json",
                     "credentials.csv", "service-account-test.json", "serviceAccountKey.json",
                     "sample.p8", "sample.ovpn", ".pgpass", ".htpasswd", ".my.cnf", ".vault-token",
                     ".dockerconfigjson", "kubeconfig", "terraform.tfstate", "secrets.yml", "token.txt",
                     "passwords.txt", "parol.txt", "acarlar.txt"):
            (self.root / name).touch()
        private = self.root / ".ai-context" / "private"
        private.mkdir(parents=True)
        (self.root / "BurPro").mkdir()
        for folder in (private, self.root / "BurPro"):
            (folder / "example.txt").touch()
            self.assert_blocked((folder / "example.txt").relative_to(self.root).as_posix())
        listing = tree("sample") + tree("sample", ".ai-context")
        for entry in listing:
            if entry["name"] != ".ai-context":
                with self.subTest(path=entry["path"]):
                    self.assertTrue(entry["closed"])
                    self.assertIsNone(entry["size"])
                    self.assertIsNone(entry["modified"])
                    self.assert_blocked(entry["path"])

    def test_files_directories_limits_and_binary_data(self):
        (self.root / "binary").write_bytes(b"abc\x00def")
        (self.root / "invalid").write_bytes(b"\xff")
        for path in ("binary", "invalid", "", "missing"):
            with self.assertRaises(AetherError):
                read("sample", path)
        with self.assertRaises(AetherError):
            tree("sample", "binary")
        for limit in (-1, True, "2", None):
            with self.assertRaises(AetherError) as error:
                read("sample", "binary", limit)
            self.assertEqual(error.exception.code, "invalid_limit")

    def test_hard_link_is_closed(self):
        (self.root / "alias.txt").hardlink_to(self.outside / "outside.txt")
        self.assertTrue(tree("sample")[0]["closed"])
        self.assert_blocked("alias.txt")

    def test_parent_swap_during_read_cannot_redirect_file(self):
        folder = self.root / "folder"
        folder.mkdir()
        (folder / "outside.txt").write_text("inside", encoding="utf-8")
        original_open = service._open_component
        attempts = []

        def swap_before_open(path, parent):
            if path.name == "outside.txt":
                attempts.append(path.name)
                try:
                    folder.rename(self.root / "renamed")
                except PermissionError:
                    # Windows blocks the rename while the parent handle is held.
                    pass
                else:
                    folder.symlink_to(self.outside, target_is_directory=True)
            return original_open(path, parent)

        with patch.object(service, "_open_component", side_effect=swap_before_open):
            self.assertEqual(read("sample", "folder/outside.txt")["text"], "inside")
        self.assertEqual(attempts, ["outside.txt"])

    def test_default_read_limit(self):
        (self.root / "large.txt").write_text("ş" * 200_001, encoding="utf-8")
        result = read("sample", "large.txt")
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["text"]), 200_000)

    def test_symlinks_cannot_leave_root(self):
        try:
            (self.root / "link").symlink_to(self.outside, target_is_directory=True)
            (self.root / "alias.txt").symlink_to(self.outside / "outside.txt")
        except OSError as error:
            if getattr(error, "winerror", None) == 1314:
                self.skipTest("Windows simvolik keçid yaratmağa icazə vermədi.")
            raise
        self.assertTrue(all(entry["closed"] for entry in tree("sample")))
        for path in ("link", "link/outside.txt", "alias.txt"):
            self.assert_blocked(path)

    @unittest.skipUnless(os.name == "nt", "Windows junction")
    def test_windows_junction_cannot_leave_root(self):
        import _winapi

        link = self.root / "junction"
        _winapi.CreateJunction(str(self.outside), str(link))
        self.assertTrue(link.is_junction())
        self.assertTrue(tree("sample")[0]["closed"])
        self.assert_blocked("junction")
        self.assert_blocked(r"junction\outside.txt")
