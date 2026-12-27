import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from agents.errors import AetherError
from files import apply, operations, propose, read, restore, service, tree


class OperationTests(unittest.TestCase):
    def setUp(self):
        data = Path(__file__).resolve().parents[1] / "data"
        data.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=data)
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / "sample"
        self.root.mkdir()
        self.original = self.root / "notes.txt"
        self.original.write_bytes(b"original")
        self.enterContext(patch.object(service, "_ROOTS", {"sample": self.root}))
        self.enterContext(patch.object(operations, "_plans", {}))

    def test_propose_is_inert_and_apply_uses_only_reviewed_operations(self):
        ops = [
            {"op": "mkdir", "path": "Sənədlər"},
            {"op": "write", "path": "Sənədlər/new.txt", "text": "salam 🌱"},
            {"op": "move", "path": "notes.txt", "to": "Sənədlər/notes.txt"},
            {"op": "rename", "path": "Sənədlər/notes.txt", "name": "old.txt"},
            {"op": "delete", "path": "Sənədlər/old.txt"},
        ]
        before = tree("sample")
        plan = propose("sample", ops)
        self.assertEqual(tree("sample"), before)
        self.assertEqual(self.original.read_bytes(), b"original")
        self.assertEqual(len(plan["warnings"]), 1)
        self.assertEqual(json.loads(json.dumps(plan)), plan)
        ops[1]["text"] = "modified"
        plan["ops"][1]["text"] = "also modified"
        result = apply(plan["plan_id"])
        self.assertEqual(result["failed"], [])
        self.assertEqual(len(result["done"]), 5)
        self.assertNotIn("text", result["done"][1])
        self.assertEqual(read("sample", "Sənədlər/new.txt")["text"], "salam 🌱")
        self.assertFalse(self.original.exists())
        trash = result["done"][-1]["trash"]
        self.assertTrue(trash.startswith("data/trash/"))
        self.assertEqual((self.root / trash).read_bytes(), b"original")
        with self.assertRaises(AetherError):
            apply(plan["plan_id"])

    def test_overwrite_and_failed_replacement(self):
        ops = [{"op": "write", "path": "notes.txt", "text": "new\n"}]
        plan = propose("sample", ops)
        self.assertTrue(plan["warnings"])
        self.assertEqual(self.original.read_bytes(), b"original")
        with patch("files.operations.os.replace", side_effect=PermissionError):
            result = apply(plan["plan_id"])
        self.assertEqual(len(result["failed"]), 1)
        self.assertEqual(self.original.read_bytes(), b"original")
        self.assertFalse(list(self.root.glob(".aether-*.tmp")))
        self.assertEqual(list((self.root / "data/trash").rglob("notes.txt"))[0].read_bytes(), b"original")
        self.assertFalse(apply(propose("sample", ops)["plan_id"])["failed"])
        self.assertEqual(self.original.read_bytes(), b"new\n")

    def test_overwrite_preserves_format_and_restore_never_replaces(self):
        for prefix, ending in ((b"", b"\r\n"), (b"\xef\xbb\xbf", b"\r\n"),
                               (b"\xef\xbb\xbf", b"\n"), (b"", b"\r")):
            with self.subTest(prefix=prefix, ending=ending):
                original = prefix + b"old" + ending
                self.original.write_bytes(original)
                plan = propose("sample", [{"op": "write", "path": "notes.txt", "text": "new\nrow\n"}])
                result = apply(plan["plan_id"])
                backup = self.root / result["done"][0]["trash"]
                updated = prefix + b"new" + ending + b"row" + ending
                self.assertEqual(self.original.read_bytes(), updated)
                self.assertEqual(backup.read_bytes(), original)
                self.assertEqual(restore(plan["plan_id"])["failed"][0]["code"], "exists")
                self.assertEqual(self.original.read_bytes(), updated)
                self.original.rename(self.home / plan["plan_id"])
                self.assertEqual(restore(plan["plan_id"])["failed"], [])
                self.assertEqual(self.original.read_bytes(), original)
                self.assertFalse(backup.exists())
                self.assertEqual(restore(plan["plan_id"]), {"done": [], "failed": []})

    def test_restore_directory_and_conflict_after_restart(self):
        folder = self.root / "sub"
        folder.mkdir()
        (folder / "text.txt").write_bytes(b"sample")
        plan = propose("sample", [{"op": "delete", "path": "sub"}, {"op": "delete", "path": "notes.txt"}])
        self.assertFalse(apply(plan["plan_id"])["failed"])
        self.original.write_bytes(b"occupied")
        with patch.object(operations, "_plans", {}):
            result = restore(plan["plan_id"])
        self.assertEqual(len(result["done"]), 1)
        self.assertEqual(result["failed"][0]["code"], "exists")
        self.assertEqual((folder / "text.txt").read_bytes(), b"sample")
        self.assertEqual(self.original.read_bytes(), b"occupied")

    def test_restore_validates_identifiers_and_saved_paths(self):
        plan = propose("sample", [{"op": "delete", "path": "notes.txt"}])
        backup = self.root / apply(plan["plan_id"])["done"][0]["trash"]
        for bad_id in ("..", "bad/plan", "", None):
            with self.assertRaises(AetherError):
                restore(bad_id)
        (backup.parent.parent / "0.path").write_bytes(b"../notes.txt")
        self.assertTrue(restore(plan["plan_id"])["failed"])
        self.assertTrue(backup.exists())
        self.assertFalse((self.home / "notes.txt").exists())

    def test_restore_does_not_guess_legacy_destinations(self):
        plan = propose("sample", [{"op": "delete", "path": "notes.txt"}])
        backup = self.root / apply(plan["plan_id"])["done"][0]["trash"]
        (backup.parent.parent / "0.path").unlink()
        self.assertEqual(restore(plan["plan_id"])["failed"][0]["code"], "missing_metadata")
        self.assertEqual(backup.read_bytes(), b"original")
        self.assertFalse(self.original.exists())

    def test_incomplete_backup_cannot_be_restored(self):
        plan = propose("sample", [{"op": "write", "path": "notes.txt", "text": "new"}])
        with patch("files.operations.os.fsync", side_effect=[None, OSError()]):
            self.assertTrue(apply(plan["plan_id"])["failed"])
        self.assertEqual(self.original.read_bytes(), b"original")
        self.assertEqual(restore(plan["plan_id"]), {"done": [], "failed": []})
        self.assertFalse(list((self.root / "data/trash").rglob("*.tmp")))

    def test_case_only_rename(self):
        plan = propose("sample", [{"op": "rename", "path": "notes.txt", "name": "Notes.TXT"}])
        self.assertEqual(apply(plan["plan_id"])["failed"], [])
        self.assertEqual(os.listdir(self.root), ["Notes.TXT"])
        self.assertEqual((self.root / "Notes.TXT").read_bytes(), b"original")

    def test_invalid_or_protected_paths_never_create_a_plan(self):
        for path in ("", ".", "..", "../outside", r"..\outside", str(self.original), "x:stream",
                     "NUL", ".git/config", "data/trash/file", "BurPro/test", ".ai-context/private/x",
                     ".git-credentials", ".credentials.json", "client_secret.json", "id_rsa.bak", "prod.env"):
            for op in ({"op": "write", "path": path, "text": "a"},
                       {"op": "move", "path": "notes.txt", "to": path},
                       {"op": "delete", "path": path}):
                with self.subTest(op=op), self.assertRaises(AetherError):
                    propose("sample", [op])
        self.assertFalse(operations._plans)
        self.assertEqual(self.original.read_bytes(), b"original")

    def test_invalid_operations_and_conflicts(self):
        for ops in (None, [], [{}], ["write"], [{"op": "link", "path": "notes.txt"}],
                    [{"op": "write", "path": "a", "text": None}],
                    [{"op": "rename", "path": "notes.txt", "name": "../b"}],
                    [{"op": "mkdir", "path": "notes.txt"}],
                    [{"op": "write", "path": "missing/file", "text": "x"}],
                    [{"op": "mkdir", "path": "d"}, {"op": "move", "path": "d", "to": "d/sub"}],
                    [{"op": "mkdir", "path": "d"}, {"op": "move", "path": "notes.txt", "to": "d"}]):
            with self.subTest(ops=ops), self.assertRaises(AetherError):
                propose("sample", ops)
        with self.assertRaises(AetherError):
            propose("missing", [{"op": "mkdir", "path": "x"}])
        with self.assertRaises(AetherError):
            apply("unknown")
        self.assertEqual(list(self.root.iterdir()), [self.original])

    def test_a_write_may_keep_or_drop_secrets_but_not_add_them(self):
        key = "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----"
        old = f"  token = nümunə-1\nadi sətir\nBearer köhnə.abc1\n{key}\nson\n"
        self.original.write_bytes(old.replace("\n", "\r\n").encode())

        def ask(text, path="notes.txt"):
            return propose("sample", [{"op": "write", "path": path, "text": text}])

        for text in (old.replace("adi", "başqa"), old.replace("  token", "token") + "yeni\n", "adi\n",
                     old.replace("token = nümunə-1\n", ""), old.replace("\n", "\r\n") + "x"):
            with self.subTest(text=text):
                ask(text)
        self.assertFalse(apply(ask(old.replace("adi", "başqa"))["plan_id"])["failed"])
        self.assertEqual(self.original.read_bytes(), old.replace("adi", "başqa").replace("\n", "\r\n").encode())
        for text, line in ((old + "password = nümunə-2\n", 8), (old.replace("nümunə-1", "nümunə-3"), 1),
                           (old.replace("adi sətir", "sk-numune123"), 2), (old.replace("\nabc\n", "\nabd\n"), 4)):
            with self.subTest(text=text), self.assertRaises(AetherError) as raised:
                ask(text)
            self.assertEqual(raised.exception.code, "new_secret")
            self.assertIn(f"sətir {line})", raised.exception.message)
            self.assertNotIn("numune", raised.exception.message.replace("ü", "u").replace("ə", "e"))
        with self.assertRaises(AetherError):
            ask("token = nümunə-1", "yeni.txt")  # another file is a new place for it
        (self.root / "binary.txt").write_bytes(b"token = x1\xff")
        with self.assertRaises(AetherError):
            ask("token = x1", "binary.txt")

    def _reject_secret(self, text, line, *, path="notes.txt", prior=()):
        write = {"op": "write", "path": path, "text": text}
        with self.assertRaises(AetherError) as raised:
            propose("sample", [*prior, write])
        self.assertEqual(raised.exception.code, "new_secret")
        self.assertIn(f"(sətir {line})", raised.exception.message)
        self.assertNotIn("fixture", raised.exception.message)

    def test_count_every_occurrence_and_report_first_extra_line(self):
        for value in ("password=fixture", "sk-fixture", "Bearer fixture",
                      "-----BEGIN PRIVATE KEY-----\nfixture\n-----END PRIVATE KEY-----"):
            with self.subTest(kind=value.split()[0]):
                self.original.write_bytes(value.encode())
                self._reject_secret(value + "\n" + value, value.count("\n") + 2)
        self.original.write_bytes(b"sk-fixture")
        self._reject_secret("sk-fixture sk-fixture", 1)
        self._reject_secret("ok\rpassword=fixture\r\npassword=fixture", 2)

    def test_credential_edits_and_incomplete_private_blocks(self):
        old = "password=fixture"
        self.original.write_bytes(old.encode())
        for extra in ("2", " ", "\t", " token=fixture"):
            with self.subTest(extra=extra):
                self._reject_secret(old + extra, 1)
        header = "-----BEGIN PRIVATE KEY-----"
        self._reject_secret("ok\n" + header, 2)
        self.original.write_bytes((header + "\nfixture").encode())
        for body in ("fixture2", "fixture\n-----END PRIVATE KEY-----"):
            self._reject_secret(header + "\n" + body, 1)

    def test_writes_cannot_reuse_a_vacated_paths_secrets(self):
        value = "token=fixture"
        self.original.write_bytes(value.encode())
        other = self.root / "other.txt"
        other.write_bytes(b"plain")
        move = {"op": "move", "path": "notes.txt", "to": "saved.txt"}
        delete = {"op": "delete", "path": "notes.txt"}
        for prior in ([move], [delete], [{"op": "write", "path": "notes.txt", "text": "plain"}],
                      [move, {"op": "rename", "path": "other.txt", "name": "notes.txt"}]):
            with self.subTest(prior=prior):
                self._reject_secret(value, 1, prior=prior)
        self._reject_secret(value, 1, path="other.txt")
        self.assertFalse((self.root / "saved.txt").exists())
        self.assertEqual(other.read_bytes(), b"plain")

    def test_moved_file_keeps_only_its_own_remaining_occurrences(self):
        self.original.write_bytes(b"token=fixture\ntoken=fixture\nplain")
        ops = [{"op": "mkdir", "path": "new"},
               {"op": "move", "path": "notes.txt", "to": "new/file.txt"},
               {"op": "rename", "path": "new", "name": "folder"},
               {"op": "write", "path": "folder/file.txt", "text": "edited\ntoken=fixture"}]
        self._reject_secret("token=fixture\ntoken=fixture", 2, path="folder/file.txt", prior=ops)
        plan = propose("sample", ops)
        self.assertNotIn("fixture", str(plan["warnings"]))
        result = apply(plan["plan_id"])
        self.assertFalse(result["failed"])
        self.assertEqual((self.root / "folder/file.txt").read_bytes(), b"edited\ntoken=fixture")

    def test_warnings_do_not_repeat_a_token_in_a_filename(self):
        path = self.root / "sk-fixture.txt"
        path.write_bytes(b"plain")
        plan = propose("sample", [{"op": "write", "path": path.name, "text": "edited"},
                                  {"op": "delete", "path": path.name}])
        self.assertEqual(len(plan["warnings"]), 2)
        self.assertNotIn("fixture", str(plan["warnings"]))

    def test_empty_binary_long_and_split_writes(self):
        for old in (b"", b"token=fixture\xff", b"token=fixture\0"):
            self.original.write_bytes(old)
            self._reject_secret("token=fixture", 1)
        first = {"op": "write", "path": "part.txt", "text": "sk-"}
        self._reject_secret("sk-fixture", 1, path="part.txt", prior=[first])
        plan = propose("sample", [first])
        self.assertFalse(apply(plan["plan_id"])["failed"])
        self._reject_secret("sk-fixture", 1, path="part.txt")
        self.assertEqual((self.root / "part.txt").read_bytes(), b"sk-")
        self._reject_secret("line\n" * 50000 + "token=fixture", 50001, path="new.txt")

    def test_bom_reorder_and_removal_preserve_line_endings(self):
        for sep in ("\r", "\r\n", "\n"):
            with self.subTest(sep=sep):
                old = "password=fixture\nplain\nBearer fixture"
                self.original.write_bytes(old.replace("\n", sep).encode("utf-8-sig"))
                self._reject_secret("ok" + sep + "password=fixture2", 2)
                for new in ("Bearer fixture\npassword=fixture\nedited", "edited"):
                    plan = propose("sample", [{"op": "write", "path": "notes.txt", "text": new}])
                    self.assertNotIn("fixture", str(plan["warnings"]))
                    self.assertFalse(apply(plan["plan_id"])["failed"])
                    self.assertEqual(self.original.read_bytes(), new.replace("\n", sep).encode("utf-8-sig"))

    def test_mixed_line_endings_do_not_change_a_reordered_private_block(self):
        block = "-----BEGIN PRIVATE KEY-----\n\nfixture\n-----END PRIVATE KEY-----"
        self.original.write_bytes(("intro\rtext\n" + block).encode())
        plan = propose("sample", [{"op": "write", "path": "notes.txt", "text": block}])
        self.assertFalse(apply(plan["plan_id"])["failed"])
        self.assertEqual(read("sample", "notes.txt")["text"], block)

    def test_removing_a_secret_after_review_even_with_matching_size_and_mtime(self):
        self.original.write_bytes(b"token=fixture")
        old = self.original.stat()
        plan = propose("sample", [{"op": "write", "path": "notes.txt", "text": "token=fixture\nok"}])
        replacement = b"x" * old.st_size
        self.original.write_bytes(replacement)
        os.utime(self.original, ns=(old.st_atime_ns, old.st_mtime_ns))
        # Simulate a filesystem where the edit is indistinguishable by metadata alone.
        stamp = operations._stamp
        with patch.object(operations, "_stamp", lambda info: stamp(old if os.path.samestat(old, info) else info)):
            result = apply(plan["plan_id"])
        self.assertFalse(result["done"])
        self.assertIn(result["failed"][0]["code"], ("stale_plan", "new_secret"))
        self.assertNotIn("fixture", str(result))
        self.assertEqual(self.original.read_bytes(), replacement)

    def test_a_file_changed_after_the_secret_check_is_not_overwritten(self):
        self.original.write_bytes(b"token = x1\n")
        plan = propose("sample", [{"op": "write", "path": "notes.txt", "text": "token = x1\nson\n"}])
        self.original.write_bytes(b"adi\n")
        self.assertEqual(apply(plan["plan_id"])["failed"][0]["code"], "stale_plan")
        self.assertEqual(self.original.read_bytes(), b"adi\n")

    def test_preflight_checks_all_paths_before_first_change(self):
        plan = propose("sample", [
            {"op": "mkdir", "path": "first"},
            {"op": "write", "path": "notes.txt", "text": "reviewed"},
        ])
        self.original.write_bytes(b"new local changes")
        result = apply(plan["plan_id"])
        self.assertFalse(result["done"])
        self.assertEqual(len(result["failed"]), 2)
        self.assertFalse((self.root / "first").exists())
        self.assertEqual(self.original.read_bytes(), b"new local changes")

    def test_new_destination_is_not_overwritten(self):
        plan = propose("sample", [{"op": "move", "path": "notes.txt", "to": "other.txt"}])
        other = self.root / "other.txt"
        other.write_bytes(b"keep")
        self.assertTrue(apply(plan["plan_id"])["failed"])
        self.assertEqual(other.read_bytes(), b"keep")
        self.assertEqual(self.original.read_bytes(), b"original")

    def test_partial_failure_stops_the_plan_and_reports_each_operation(self):
        plan = propose("sample", [
            {"op": "mkdir", "path": "created"},
            {"op": "write", "path": "notes.txt", "text": "replacement"},
            {"op": "delete", "path": "notes.txt"},
        ])
        with patch("files.operations.os.replace", side_effect=PermissionError):
            result = apply(plan["plan_id"])
        self.assertEqual(result["done"], [{"op": "mkdir", "path": "created"}])
        self.assertEqual([op["code"] for op in result["failed"]], ["access_denied", "skipped"])
        self.assertTrue((self.root / "created").is_dir())
        self.assertEqual(self.original.read_bytes(), b"original")
        self.assertEqual(len(list((self.root / "data/trash").rglob("notes.txt"))), 1)

    def test_a_second_plan_cannot_replace_the_first_plans_result(self):
        first = propose("sample", [{"op": "write", "path": "notes.txt", "text": "first"}])
        second = propose("sample", [{"op": "delete", "path": "notes.txt"}])
        self.assertFalse(apply(first["plan_id"])["failed"])
        self.assertEqual(apply(second["plan_id"])["failed"][0]["code"], "stale_plan")
        self.assertEqual(self.original.read_bytes(), b"first")

    @unittest.skipUnless(os.name == "nt", "Windows sharing modes")
    def test_active_writer_blocks_preview_and_apply(self):
        ops = [{"op": "delete", "path": "notes.txt"}]
        plan = propose("sample", ops)
        with self.original.open("ab"):
            with self.assertRaises(AetherError) as caught:
                propose("sample", ops)
            self.assertEqual(caught.exception.code, "access_denied")
            self.assertEqual(apply(plan["plan_id"])["failed"][0]["code"], "access_denied")
        self.assertEqual(self.original.read_bytes(), b"original")

    def test_directory_delete_preserves_tree_and_distinguishes_duplicate_names(self):
        ops = []
        for folder in ("a", "b"):
            path = self.root / folder / "copy"
            path.mkdir(parents=True)
            (path / "sample.txt").write_bytes(folder.encode())
            ops.append({"op": "delete", "path": f"{folder}/copy"})
        result = apply(propose("sample", ops)["plan_id"])
        self.assertEqual(result["failed"], [])
        for expected, done in zip((b"a", b"b"), result["done"], strict=True):
            self.assertEqual((self.root / done["trash"] / "sample.txt").read_bytes(), expected)

    def test_directory_with_closed_or_changed_children_is_blocked(self):
        parent = self.root / "folder"
        parent.mkdir()
        ops = [{"op": "delete", "path": "folder"}]
        plan = propose("sample", ops)
        (parent / "new.txt").touch()
        self.assertTrue(apply(plan["plan_id"])["failed"])
        (parent / "prod.env").touch()
        with self.assertRaises(AetherError):
            propose("sample", ops)
        self.assertTrue(parent.is_dir())

    def test_link_swap_and_hard_links(self):
        folder = self.root / "folder"
        folder.mkdir()
        outside = self.home / "other"
        outside.mkdir()
        plan = propose("sample", [{"op": "write", "path": "folder/new", "text": "test"}])
        folder.rename(self.root / "saved")
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(outside), str(folder))
        else:
            folder.symlink_to(outside, target_is_directory=True)
        self.assertTrue(apply(plan["plan_id"])["failed"])
        self.assertFalse((outside / "new").exists())
        (outside / "linked").hardlink_to(self.original)
        with self.assertRaises(AetherError):
            propose("sample", [{"op": "delete", "path": "notes.txt"}])

    def test_trash_cannot_be_redirected(self):
        plan = propose("sample", [{"op": "delete", "path": "notes.txt"}])
        outside = self.home / "other"
        outside.mkdir()
        folder = self.root / "data"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(outside), str(folder))
        else:
            folder.symlink_to(outside, target_is_directory=True)
        self.assertTrue(apply(plan["plan_id"])["failed"])
        with self.assertRaises(AetherError):
            propose("sample", [{"op": "delete", "path": "notes.txt"}])
        self.assertFalse(list(outside.iterdir()))
        self.assertEqual(self.original.read_bytes(), b"original")

    def test_one_plan_cannot_be_applied_twice_in_parallel(self):
        plan = propose("sample", [{"op": "delete", "path": "notes.txt"}])
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(apply, plan["plan_id"]) for _ in range(2)]
        self.assertEqual(sum(call.exception() is None for call in calls), 1)
        self.assertEqual([call.exception().code for call in calls if call.exception()], ["unknown_plan"])
        self.assertEqual(len(list((self.root / "data/trash").rglob("notes.txt"))), 1)
