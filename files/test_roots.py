"""K12 integration tests. All roots, configuration and trash live in one disposable fixture."""

import errno
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.errors import AetherError
from files import apply, operations, propose, read, restore, roots, service, tree
from files import transfer


class MasterTests(unittest.TestCase):
    def setUp(self):
        data = Path(__file__).resolve().parents[1] / "data"
        data.mkdir(exist_ok=True)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=data)))
        self.base = self.home / "projects" / "AETHER"
        self.settings = self.base / "cortex" / "root.txt"
        self.settings.parent.mkdir(parents=True)
        self.first = self.home / "Bir qovluq"
        self.second = self.home / "İkinci"
        self.first.mkdir()
        self.second.mkdir()
        self.enterContext(patch.object(service, "_ROOTS", {"aether": self.base}))
        self.enterContext(patch.object(operations, "_plans", {}))
        self.choose(self.first)
        self.key = roots()[1]["id"]

    def choose(self, path):
        self.settings.write_text(str(path) + "\n", encoding="utf-8-sig")

    def plan(self, *ops):
        return propose(self.key, list(ops))["plan_id"]

    def test_reloaded_roots_and_stable_path_ids(self):
        self.assertEqual([r["id"] for r in roots()], ["aether", self.key])
        self.assertEqual(roots()[1]["path"], str(self.first))
        self.choose(self.second)
        second = roots()[1]["id"]
        self.assertNotEqual(self.key, second)
        for call in (lambda: tree(self.key), lambda: read(self.key, "test.txt"),
                     lambda: self.plan({"op": "mkdir", "path": "new"})):
            with self.assertRaises(AetherError) as error:
                call()
            self.assertEqual(error.exception.code, "unknown_root")
        self.choose(self.first)
        self.assertEqual(roots()[1]["id"], self.key)

    def test_invalid_or_absent_selection(self):
        self.settings.unlink()
        self.assertEqual([r["id"] for r in roots()], ["aether"])
        for path in ("", "   ", self.base, self.home / "missing", self.settings, "relative"):
            with self.subTest(path=path):
                self.choose(path)
                self.assertEqual([r["id"] for r in roots()], ["aether"])
        with patch.object(Path, "home", return_value=self.first):
            self.choose(self.first)
            self.assertEqual(len(roots()), 1)
        self.choose(self.home.anchor)
        self.assertEqual(len(roots()), 1)
        self.settings.write_bytes(b"\xff")
        self.assertEqual(len(roots()), 1)

    def test_closed_paths_links_and_config_aliases(self):
        (self.first / "BurPro").mkdir()
        (self.first / "alias").hardlink_to(self.settings)
        self.assertEqual(len(roots()), 1)
        (self.first / "alias").unlink()
        outside = self.second / "sample"
        outside.touch()
        (self.first / "hard").hardlink_to(outside)
        link = self.first / "link"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.second), str(link))
        else:
            link.symlink_to(self.second, target_is_directory=True)
        self.assertTrue(all(row["closed"] for row in tree(self.key)))
        for name in ("BurPro", "hard", "link/sample", "../other", "credentials.txt"):
            with self.subTest(name=name):
                with self.assertRaises(AetherError):
                    read(self.key, name)
                with self.assertRaises(AetherError):
                    self.plan({"op": "delete", "path": name})
        self.choose(link)
        self.assertEqual(len(roots()), 1)

    def test_data_is_reserved_only_for_aether(self):
        ops = [{"op": "mkdir", "path": "data"}, {"op": "write", "path": "data/test", "text": "OK"}]
        with self.assertRaises(AetherError):
            propose("aether", ops)
        self.assertFalse(apply(self.plan(*ops))["failed"])
        self.assertEqual(read(self.key, "data/test")["text"], "OK")
        self.assertEqual(tree(self.key, "data")[0]["name"], "test")

    def test_overlap_protects_both_endpoints_and_ancestors(self):
        self.choose(self.home)
        self.key = roots()[1]["id"]
        item = "projects/AETHER/note"
        self.assertFalse(apply(propose("aether", [{"op": "write", "path": "note", "text": "kept"}])["plan_id"])["failed"])
        self.assertEqual(read(self.key, item)["text"], "kept")
        for op in ({"op": "delete", "path": "projects"}, {"op": "delete", "path": item},
                   {"op": "rename", "path": "projects/AETHER", "name": "other"},
                   {"op": "move", "path": "İkinci", "to": "projects/AETHER/new"},
                   {"op": "move", "path": item, "to": "new"},
                   {"op": "write", "path": item, "text": "oops"}):
            with self.subTest(op=op), self.assertRaises(AetherError) as exc:
                self.plan(op)
            self.assertEqual(exc.exception.code, "protected_path")
        self.assertEqual((self.base / "note").read_bytes(), b"kept")

    def test_switched_plan_fails_before_any_step(self):
        plan = self.plan({"op": "mkdir", "path": "new"}, {"op": "mkdir", "path": "next"})
        self.choose(self.second)
        result = apply(plan)
        self.assertEqual([r["code"] for r in result["failed"]], ["stale_plan", "skipped"])
        self.assertFalse(any(self.first.iterdir()))
        self.assertFalse(any(self.second.iterdir()))

    def test_switch_back_does_not_reactivate_an_old_plan(self):
        plan = self.plan({"op": "mkdir", "path": "new"})
        self.choose(self.second)
        replacement = self.settings.with_suffix(".tmp")
        replacement.write_text(str(self.first), encoding="utf-8")
        os.replace(replacement, self.settings)
        self.assertEqual(roots()[1]["id"], self.key)
        self.assertEqual(apply(plan)["failed"][0]["code"], "stale_plan")
        self.assertFalse(any(self.first.iterdir()))

    def test_master_trash_restart_conflicts_selection_and_old_layout(self):
        for folder in (self.base, self.first):
            (folder / "file").write_bytes(b"old")
        old = propose("aether", [{"op": "delete", "path": "file"}])["plan_id"]
        self.assertEqual(apply(old)["done"][0]["trash"], f"data/trash/{old}/0/file")
        (self.first / "edit").write_bytes(b"\xef\xbb\xbfold\r\n")
        plan = self.plan({"op": "delete", "path": "file"}, {"op": "write", "path": "edit", "text": "new\n"})
        result = apply(plan)
        self.assertFalse(result["failed"])
        folder = f"data/trash/master/{plan}"
        meta = json.loads(read("aether", folder + "/root.json")["text"])
        self.assertEqual((meta["id"], meta["path"]), (self.key, str(self.first)))
        self.assertEqual(read("aether", folder + "/1.path")["text"], "edit")
        self.assertEqual((self.base / result["done"][1]["trash"]).read_bytes(), b"\xef\xbb\xbfold\r\n")
        self.assertEqual([p.name for p in self.first.iterdir()], ["edit"])
        self.assertEqual((self.first / "edit").read_bytes(), b"\xef\xbb\xbfnew\r\n")
        self.assertFalse(list(self.base.glob("*.tmp")))
        with patch.object(operations, "_plans", {}):
            self.choose(self.second)
            for args in ((plan,), (plan, self.key), (old, self.key)):
                with self.assertRaises(AetherError) as exc:
                    restore(*args)
                self.assertEqual(exc.exception.code, "root_changed")
            self.assertFalse(any(self.second.iterdir()))
            self.assertFalse(restore(old)["failed"])
            self.assertEqual((self.base / "file").read_bytes(), b"old")
            self.choose(self.first)
            result = restore(plan, self.key)
            self.assertEqual(result["failed"][0]["code"], "exists")
            self.assertEqual((self.first / "file").read_bytes(), b"old")
            (self.first / "edit").rename(self.first / "saved")
            self.assertFalse(restore(plan)["failed"])
            self.assertEqual((self.first / "edit").read_bytes(), b"\xef\xbb\xbfold\r\n")
            self.assertEqual(restore(plan), {"done": [], "failed": []})

    def test_replaced_directory_and_missing_metadata_do_not_redirect(self):
        (self.first / "note").touch()
        plan = self.plan({"op": "delete", "path": "note"})
        backup = self.base / apply(plan)["done"][0]["trash"]
        self.first.rename(self.home / "previous")
        self.first.mkdir()
        with self.assertRaises(AetherError) as exc:
            restore(plan)
        self.assertEqual(exc.exception.code, "root_changed")
        (backup.parent.parent / "root.json").unlink()
        with self.assertRaises(AetherError) as exc:
            restore(plan)
        self.assertEqual(exc.exception.code, "invalid_trash")
        self.assertTrue(backup.is_file())
        self.assertFalse((self.first / "note").exists())
        self.assertFalse((self.base / "note").exists())

    def cross_device(self):
        rename = os.rename

        def separate_volumes(src, dst):
            if Path(src).is_relative_to(self.first) != Path(dst).is_relative_to(self.first):
                raise OSError(errno.EXDEV, "sample volumes")
            return rename(src, dst)

        self.enterContext(patch.object(os, "rename", side_effect=separate_volumes))

    def test_cross_device_verified_directory_round_trip(self):
        self.cross_device()
        folder = self.first / "dir"
        (folder / "empty").mkdir(parents=True)
        (folder / "sub").mkdir()
        blob = b"\x00\xff" * 600_000
        (folder / "sub" / "sample.bin").write_bytes(blob)
        plan = self.plan({"op": "delete", "path": "dir"})
        result = apply(plan)
        self.assertFalse(result["failed"], result)
        self.assertFalse(any(self.first.iterdir()))
        backup = self.base / result["done"][0]["trash"]
        self.assertEqual((backup / "sub/sample.bin").read_bytes(), blob)
        result = restore(plan)
        self.assertFalse(result["failed"], result)
        self.assertTrue((folder / "empty").is_dir())
        self.assertEqual((folder / "sub/sample.bin").read_bytes(), blob)
        self.assertFalse(backup.exists())

    def test_copy_failure_or_corruption_never_removes_source(self):
        self.cross_device()
        item = self.first / "note"
        item.write_bytes(b"kept")
        for failure in (OSError("interrupted"), lambda src, dst, size: dst.write(b"oops")):
            plan = self.plan({"op": "delete", "path": "note"})
            with patch.object(transfer.shutil, "copyfileobj", side_effect=failure):
                self.assertTrue(apply(plan)["failed"])
            self.assertEqual(item.read_bytes(), b"kept")
            self.assertEqual(restore(plan), {"done": [], "failed": []})
        plan = self.plan({"op": "delete", "path": "note"})
        backup = self.base / apply(plan)["done"][0]["trash"]
        with patch.object(transfer.shutil, "copyfileobj", side_effect=OSError("interrupted")):
            self.assertTrue(restore(plan)["failed"])
        self.assertEqual(backup.read_bytes(), b"kept")
        self.assertFalse(any(self.first.iterdir()))
        self.assertFalse(restore(plan)["failed"])
        self.assertEqual(item.read_bytes(), b"kept")

    def test_bad_overwrite_backup_stops_before_replace(self):
        item = self.first / "note"
        item.write_bytes(b"kept")
        plan = self.plan({"op": "write", "path": "note", "text": "new"})
        with patch.object(operations, "verify_bytes", side_effect=OSError("bad backup")):
            self.assertTrue(apply(plan)["failed"])
        self.assertEqual(item.read_bytes(), b"kept")
        self.assertEqual(restore(plan), {"done": [], "failed": []})

    def test_interrupted_directory_copy_keeps_every_original(self):
        self.cross_device()
        folder = self.first / "dir"
        folder.mkdir()
        for name in ("one", "two"):
            (folder / name).write_bytes(name.encode())
        plan = self.plan({"op": "delete", "path": "dir"})
        copy_file = transfer._copy_file

        def copy_first(fd, destination):
            if any(destination.parent.iterdir()):
                raise OSError("interrupted")
            copy_file(fd, destination)

        with patch.object(transfer, "_copy_file", side_effect=copy_first):
            self.assertTrue(apply(plan)["failed"])
        for name in ("one", "two"):
            self.assertEqual((folder / name).read_bytes(), name.encode())
        self.assertEqual(restore(plan), {"done": [], "failed": []})

    def test_late_removal_failure_puts_back_earlier_children(self):
        self.cross_device()
        folder = self.first / "dir"
        folder.mkdir()
        for name in ("one", "two"):
            (folder / name).write_bytes(name.encode())
        plan = self.plan({"op": "delete", "path": "dir"})
        unlink = Path.unlink

        def refuse_second(path, *args, **kwargs):
            if path.parent == folder and len(list(folder.iterdir())) == 1:
                raise PermissionError
            unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", refuse_second):
            self.assertTrue(apply(plan)["failed"])
        for name in ("one", "two"):
            self.assertEqual((folder / name).read_bytes(), name.encode())
