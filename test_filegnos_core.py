"""Checkpoint and filesystem correctness tests using an isolated local tree."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.core import canonical
from filegnos.semantic import MAX_PARSE_BYTES, VERSION


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # macOS temp roots can contain /var -> /private/var; the fixture itself
        # must have real ancestors so no-follow tests exercise their own links.
        self.home = Path(self.temp.name).resolve()
        self.root = self.home / "root"
        self.root.mkdir()
        self.index = Index(self.home / "index.sqlite")
        self.addCleanup(self.index.close)

    def write(self, name, value="content"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
        return path

    def test_warm_checkpoint_reuses_content_and_survives_reopen(self):
        source = self.write("app.py", "import json\ndef entry(): pass\n")
        self.write("notes.txt", "notes")
        first = self.index.scan(self.root)
        enriched = self.index.enrich()
        self.assertEqual(first["content_reads"], 0)
        self.assertEqual(enriched["processed"], 2)
        self.assertGreater(enriched["bytes_read"], 0)
        before = self.index.get(source)["details"]
        with patch("filegnos.core.enrich_file", side_effect=AssertionError("warm scan read content")):
            second = self.index.scan(self.root)
            warm = self.index.enrich()
        self.assertEqual(second["added"], 0)
        self.assertEqual(second["changed"], 0)
        self.assertEqual(second["deleted"], 0)
        self.assertEqual(warm["processed"], 0)
        self.assertEqual(warm["bytes_read"], 0)
        with Index(self.home / "index.sqlite") as reopened:
            self.assertEqual(reopened.get(source)["details"], before)
            self.assertEqual(reopened.status()["roots"][0]["generation"], 2)

    def test_reopening_an_existing_index_can_read_during_a_write(self):
        source = self.write("app.py")
        self.index.scan(self.root)

        def reopen():
            with Index(self.index.path) as reader:
                return reader.get(source)

        with ThreadPoolExecutor(1) as pool:
            self.index.db.execute("BEGIN IMMEDIATE")
            try:
                self.index.db.execute("DELETE FROM nodes WHERE path=?", (canonical(source),))
                saved = pool.submit(reopen).result(timeout=5)
                self.assertEqual(saved["path"], canonical(source))
            finally:
                self.index.db.rollback()

    def test_same_size_edit_detected_without_parent_timestamp_change(self):
        source = self.write("nested/module.py", "import os\n")
        self.index.scan(self.root)
        self.index.enrich()
        parent_before = source.parent.stat()
        source_before = source.stat()
        source.write_text("import io\n", encoding="utf-8")
        # Set an observable file change while restoring the directory metadata.
        os.utime(source, ns=(source_before.st_atime_ns, source_before.st_mtime_ns + 10_000_000))
        os.utime(source.parent, ns=(parent_before.st_atime_ns, parent_before.st_mtime_ns))
        self.assertEqual(source.parent.stat().st_mtime_ns, parent_before.st_mtime_ns)
        self.index.scan(self.root)
        self.assertEqual(self.index.get(source)["semantic_status"], "pending")
        self.assertEqual(self.index.relations(source), [])
        self.index.enrich()
        self.assertEqual([edge["target"] for edge in self.index.relations(source)], ["python:io"])

    def test_targeted_create_delete_rename_updates_tree_and_edges(self):
        original = self.write("nested/original.py", "import json\n")
        self.write("elsewhere/retained.txt", "keep")
        self.index.scan(self.root)
        self.index.enrich()
        created = self.write("nested/created.txt", "created")
        self.index.scan(self.root, paths=[created])
        self.assertIsNotNone(self.index.get(created))
        renamed = original.with_name("renamed.py")
        original.rename(renamed)
        changed = self.index.scan(self.root, paths=[original, renamed])
        self.assertIsNone(self.index.get(original))
        self.assertIsNotNone(self.index.get(renamed))
        self.assertEqual(self.index.relations(original), [])
        self.assertEqual(changed["mode"], "targeted")
        self.index.enrich()
        self.assertEqual(self.index.relations(renamed)[0]["target"], "python:json")
        created.unlink()
        self.index.scan(self.root, paths=[created])
        self.assertIsNone(self.index.get(created))
        self.assertIsNotNone(self.index.get(self.root / "elsewhere" / "retained.txt"))
        expected = renamed.stat().st_size + (self.root / "elsewhere" / "retained.txt").stat().st_size
        self.assertEqual(self.index.get(self.root)["tree_size"], expected)

    def test_targeted_totals_update_shared_ancestors_but_not_siblings(self):
        left = self.write("project/a/one.txt", "a")
        right = self.write("project/b/two.txt", "bb")
        self.write("other/keep.txt", "ccc")
        self.index.scan(self.root)
        db = self.index.db
        db.executescript("""
            CREATE TEMP TABLE touched(path TEXT);
            CREATE TEMP TRIGGER record_totals AFTER UPDATE OF tree_size ON nodes
            WHEN NEW.kind='directory' BEGIN
                INSERT INTO touched VALUES(NEW.path);
            END;
        """)
        left.write_bytes(b"longer")
        right.unlink()
        self.index.scan(self.root, paths=[left, right, left])
        touched = [row[0] for row in db.execute("SELECT path FROM touched")]
        self.assertEqual(set(touched), {canonical(p) for p in
                         (left.parent, right.parent, left.parent.parent, self.root)})
        self.assertEqual(touched.count(canonical(self.root)), 1)
        self.assertEqual(self.index.get(self.root)["tree_size"], 9)
        self.assertEqual(self.index.get(left.parent.parent)["tree_size"], 6)
        self.assertEqual(self.index.get(right.parent)["tree_size"], 0)

    def test_targeted_type_changes_match_full_reconciliation(self):
        leaf = self.write("view/branch/sub/file.txt", "old")
        branch = leaf.parent.parent
        self.write("outside/retained", "keep")
        self.index.scan(self.root)
        leaf.unlink()
        leaf.parent.rmdir()
        branch.rmdir()
        branch.write_bytes(b"new")
        result = self.index.scan(branch.parent)
        self.assertEqual(result["deleted"], 2)
        self.assertEqual(self.index.get(self.root)["tree_size"], 7)
        branch.unlink()
        branch.mkdir()
        self.write("view/branch/new.txt", "replacement")
        result = self.index.scan(self.root, paths=[branch])
        self.assertEqual(result["deleted"], 0)
        def sizes():
            return dict(self.index.db.execute("SELECT path,tree_size FROM nodes"))
        targeted = sizes()
        self.index.scan(self.root)
        self.assertEqual(targeted, sizes())

    def test_targeted_deleted_directory_reconciles_surviving_parent(self):
        file = self.write("removed/child.py", "import os\n")
        self.index.scan(self.root)
        self.index.enrich()
        file.unlink()
        file.parent.rmdir()
        self.index.scan(self.root, paths=[file])
        self.assertIsNone(self.index.get(file))
        self.assertIsNone(self.index.get(file.parent))
        self.assertEqual(self.index.get(self.root)["tree_size"], 0)

    def test_hardlinks_count_apparent_and_unique_bytes_separately(self):
        source = self.write("first.bin", "0123456789")
        duplicate = self.root / "second.bin"
        try:
            os.link(source, duplicate)
        except (OSError, NotImplementedError):
            self.skipTest("hardlink creation unavailable")
        self.index.scan(self.root)
        status = self.index.status()
        self.assertEqual(status["apparent_bytes"], 20)
        self.assertEqual(status["unique_file_bytes"], 10)
        self.assertEqual(self.index.get(self.root)["tree_size"], 20)

    def test_unique_bytes_with_mocked_file_ids_and_unknown_ids(self):
        # Exercise provider identities even where this sandbox forbids os.link.
        for name, length in (("first.bin", 10), ("second.bin", 10), ("another-volume.bin", 10),
                             ("unknown-a.bin", 7), ("unknown-b.bin", 9)):
            self.write(name, "x" * length)
        original_put = self.index._put

        def identified(path, root, info, generation, children=None):
            name = Path(path).name
            if name.endswith(".bin"):
                fields = {key: getattr(info, key) for key in dir(info) if key.startswith("st_")}
                fields["st_dev"] = 8 if name == "another-volume.bin" else 7
                fields["st_ino"] = 0 if name.startswith("unknown") else 19
                fields["st_nlink"] = 2 if name in {"first.bin", "second.bin"} else 1
                info = SimpleNamespace(**fields)
            return original_put(path, root, info, generation, children)

        with patch.object(self.index, "_put", side_effect=identified):
            self.index.scan(self.root)
        status = self.index.status()
        self.assertEqual(status["apparent_bytes"], 46)
        # Identical inode on another volume and missing inode are never merged.
        self.assertEqual(status["unique_file_bytes"], 36)

    def test_unreadable_directory_preserves_previously_indexed_children(self):
        child = self.write("private/retained.py", "import json\n")
        self.index.scan(self.root)
        self.index.enrich()
        child.unlink()
        real_scandir = os.scandir

        def guarded(path):
            if canonical(path) == canonical(child.parent):
                raise PermissionError("test permission denied")
            return real_scandir(path)

        with patch("filegnos.core.os.scandir", side_effect=guarded):
            result = self.index.scan(self.root)
        self.assertTrue(result["errors"])
        self.assertFalse(self.index.status()["roots"][0]["complete"])
        self.assertIsNotNone(self.index.get(child))
        self.assertEqual(self.index.relations(child)[0]["target"], "python:json")
        self.index.scan(self.root)
        self.assertIsNone(self.index.get(child))
        self.assertTrue(self.index.status()["roots"][0]["complete"])

    def test_failed_directory_iteration_retains_children(self):
        child = self.write("private/retained.py", "import json\n")
        self.index.scan(self.root)
        real_scandir = os.scandir

        class PartialListing:
            def __enter__(self):
                def entries():
                    with real_scandir(child.parent) as stream:
                        yield next(stream)
                    raise PermissionError("test enumeration failure after first entry")
                return entries()

            def __exit__(self, *exc):
                return False

        def guarded(path):
            return PartialListing() if canonical(path) == canonical(child.parent) else real_scandir(path)

        with patch("filegnos.core.os.scandir", side_effect=guarded):
            result = self.index.scan(self.root)
        self.assertTrue(result["errors"])
        self.assertIsNotNone(self.index.get(child))
        self.assertFalse(self.index.status()["roots"][0]["complete"])

    @unittest.skipIf(os.name == "nt", "POSIX permissions only")
    def test_real_unreadable_directory_preserves_checkpoint(self):
        child = self.write("private/retained.py", "import json\n")
        self.index.scan(self.root)
        self.index.enrich()
        child.unlink()
        private = child.parent
        previous_mode = private.stat().st_mode & 0o777
        self.addCleanup(private.chmod, previous_mode)
        private.chmod(0)
        # Root/capability-bearing processes can bypass Unix mode restrictions.
        try:
            with os.scandir(private) as entries:
                list(entries)
        except PermissionError:
            pass
        else:
            self.skipTest("process can enumerate directories with mode 000")
        result = self.index.scan(self.root)
        self.assertTrue(result["errors"])
        self.assertFalse(self.index.status()["roots"][0]["complete"])
        self.assertIsNotNone(self.index.get(child))
        self.assertEqual(self.index.relations(child)[0]["target"], "python:json")
        private.chmod(previous_mode)
        self.index.scan(self.root)
        self.assertIsNone(self.index.get(child))
        self.assertTrue(self.index.status()["roots"][0]["complete"])

    def test_deleted_file_before_enrichment_is_stale(self):
        source = self.write("disappearing.py", "import json\nclass Old: pass\n")
        self.index.scan(self.root)
        source.unlink()
        result = self.index.enrich()
        self.assertEqual(result["stale"], 1)
        self.assertEqual(result["processed"], 0)
        self.assertEqual(result["bytes_read"], 0)
        self.assertEqual(self.index.get(source)["semantic_status"], "stale")
        self.assertEqual(self.index.relations(source), [])
        self.index.scan(self.root, paths=[source])
        self.assertIsNone(self.index.get(source))

    def test_stale_priority_does_not_starve_later_batches(self):
        gone = self.write("old/a.py", "import json")
        valid = self.write("other/b.py", "import os")
        self.index.scan(self.root)
        self.index.prioritize(gone)
        gone.unlink()
        self.assertEqual(self.index.enrich(limit=1)["stale"], 1)
        with Index(self.index.path) as reopened:
            self.assertEqual(reopened.status()["semantic"]["stale"], 1)
            self.assertEqual(reopened.search(summary=True)["summary"]["ast"]["stale"], 1)
            self.assertEqual(reopened.enrich(limit=1, retry=True)["ready"], 1)
            self.assertEqual(reopened.get(valid)["semantic_status"], "ready")
            reopened.scan(self.root, paths=[valid])
            self.assertEqual(reopened.get(gone)["semantic_status"], "stale")
            self.assertEqual(reopened.enrich(limit=1)["stale"], 0)
            reopened.scan(self.root, paths=[gone])
            self.assertIsNone(reopened.get(gone))

    def test_stale_requeued_only_after_successful_observation(self):
        source = self.write("src/a.py", "import json")
        self.index.scan(self.root)
        source.write_text("import pathlib")
        self.assertEqual(self.index.enrich()["stale"], 1)
        with patch("os.scandir", side_effect=PermissionError("unreadable")):
            self.index.scan(self.root, paths=[source])
        self.assertEqual(self.index.get(source)["semantic_status"], "stale")
        self.index.scan(self.root, paths=[source])
        self.assertEqual(self.index.get(source)["semantic_status"], "pending")
        with patch.object(self.index, "_extract", return_value=(None, 0)):
            self.assertEqual(self.index.enrich()["stale"], 1)
        self.index.scan(self.root, paths=[source])  # Same fingerprint on recovery.
        self.assertEqual(self.index.enrich()["ready"], 1)
        self.assertEqual(self.index.relations(source)[0]["target"], "python:pathlib")

    def test_targeted_scan_does_not_clear_an_unresolved_coverage_gap(self):
        self.write("private/retained.py", "import json\n")
        another = self.write("available/other.py", "import os\n")
        self.index.scan(self.root)
        real_scandir = os.scandir

        def guarded(path):
            if canonical(path) == canonical(self.root / "private"):
                raise PermissionError("test unreadable subtree")
            return real_scandir(path)

        with patch("filegnos.core.os.scandir", side_effect=guarded):
            self.index.scan(self.root)
        original_errors = self.index.status()["roots"][0]["errors"]
        self.index.scan(self.root, paths=[another])
        root_status = self.index.status()["roots"][0]
        self.assertFalse(root_status["complete"])
        self.assertEqual(root_status["errors"], original_errors)

    def test_missing_nested_changed_path_falls_back_to_surviving_ancestor(self):
        existing = self.write("available/existing.py", "import os\n")
        self.index.scan(self.root)
        result = self.index.scan(self.root, paths=[self.root / "missing" / "nested" / "file.py"])
        self.assertEqual(result["errors"], [])
        self.assertIsNotNone(self.index.get(existing))
        self.assertTrue(self.index.status()["roots"][0]["complete"])

    def test_aborted_refresh_rolls_back_nodes_and_checkpoint(self):
        original = self.write("original.py", "import json\n")
        self.index.scan(self.root)
        self.index.enrich()
        before = self.index.status()
        old_node = self.index.get(original)
        self.write("added.txt", "new")
        original.write_text("import pathlib\n", encoding="utf-8")
        original_put = self.index._put
        calls = 0

        def interrupted(*args, **kwargs):
            nonlocal calls
            result = original_put(*args, **kwargs)
            calls += 1
            if calls == 2:
                raise KeyboardInterrupt("test interruption")
            return result

        with patch.object(self.index, "_put", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                self.index.scan(self.root)
        self.assertEqual(self.index.status(), before)
        self.assertEqual(self.index.get(original), old_node)
        self.assertIsNone(self.index.get(self.root / "added.txt"))

    def test_repository_membership_is_independent_of_source_category(self):
        self.write("project/.git", "gitdir: ../git-data")
        source = self.write("project/module.py", "def hello(): pass\n")
        image = self.root / "project" / "photo.jpg"
        image.write_bytes(b"not a decoded image")
        self.index.scan(self.root)
        self.assertEqual(self.index.get(source)["repository"], canonical(source.parent))
        self.assertEqual(self.index.get(image)["repository"], canonical(image.parent))
        self.assertEqual(self.index.get(image)["category"], "image")
        self.assertEqual(self.index.get(source)["category"], "source")

    def test_stale_edges_removed_before_reenrichment(self):
        source = self.write("changing.py", "import requests\n")
        self.index.scan(self.root)
        self.index.enrich()
        self.assertTrue(self.index.relations(source))
        self.write("changing.py", "invalid python !!!\n")
        self.index.scan(self.root)
        self.assertEqual(self.index.relations(source), [])
        self.assertEqual(self.index.get(source)["details"], {})
        self.index.enrich()
        self.assertEqual(self.index.get(source)["semantic_status"], "error")
        self.assertEqual(self.index.relations(source), [])

    def test_symlink_directory_is_visible_but_never_traversed(self):
        outside = self.home / "outside"
        outside.mkdir()
        (outside / "secret.py").write_text("class Secret: pass")
        link = self.root / "linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlink creation unavailable")
        self.index.scan(self.root)
        self.assertEqual(self.index.get(link)["kind"], "symlink")
        self.assertIsNone(self.index.get(link / "secret.py"))
        self.assertEqual(self.index.enrich()["processed"], 0)
        with self.assertRaises(ValueError):
            self.index.scan(self.root, paths=[link / "secret.py"])

    def test_reparse_directory_is_not_traversed_without_link_privileges(self):
        nested = self.write("reparse/hidden.py", "class Hidden: pass\n")
        reparse = nested.parent
        real_lstat = os.lstat
        real_scandir = os.scandir
        opened = []

        def metadata(path):
            info = real_lstat(path)
            if canonical(path) == canonical(reparse):
                fields = {name: getattr(info, name) for name in dir(info) if name.startswith("st_")}
                fields["st_file_attributes"] = fields.get("st_file_attributes", 0) | 0x400
                return SimpleNamespace(**fields)
            return info

        class Entry:
            def __init__(self, value):
                self.name, self.path = value.name, value.path

            def stat(self, follow_symlinks=True):
                return metadata(self.path)

        class Listing:
            def __init__(self, path):
                opened.append(canonical(path))
                with real_scandir(path) as iterator:
                    self.entries = [Entry(value) for value in iterator]

            def __enter__(self):
                return iter(self.entries)

            def __exit__(self, *exc):
                return False

        with patch("filegnos.core.os.lstat", side_effect=metadata), patch("filegnos.core.os.scandir", side_effect=Listing):
            self.index.scan(self.root)
            with self.assertRaises(ValueError):
                self.index.scan(self.root, paths=[nested])
        self.assertNotIn(canonical(reparse), opened)
        self.assertEqual(self.index.get(reparse)["kind"], "symlink")
        self.assertIsNone(self.index.get(nested))

    def test_database_and_sidecars_excluded_from_scan(self):
        local_db = self.root / "self.sqlite"
        self.write("normal.txt", "keep")
        with Index(local_db) as local:
            local.scan(self.root)
            paths = {node["path"] for node in local.search(limit=1000)}
            for suffix in ("", "-wal", "-shm", "-journal"):
                self.assertNotIn(canonical(str(local_db) + suffix), paths)
            self.assertEqual(local.status()["apparent_bytes"], 4)

    def test_default_state_directory_is_excluded_entirely(self):
        self.write(".filegnos/sidecar.txt", "state")
        self.write("normal.txt", "keep")
        with Index(self.root / ".filegnos" / "index.sqlite") as local:
            local.scan(self.root)
            self.assertIsNone(local.get(self.root / ".filegnos"))
            self.assertEqual(local.status()["apparent_bytes"], 4)

    def test_state_directory_exclusion_keeps_regular_files_with_the_same_name(self):
        regular = self.write("project/.filegnos", "keep")
        self.write("other/.filegnos/hidden", "private")
        self.index.scan(self.root)
        self.assertEqual(self.index.get(self.root)["tree_size"], 4)
        regular.write_bytes(b"updated")
        self.index.scan(self.root, paths=[regular])
        self.assertEqual(self.index.get(regular)["size"], 7)
        regular.unlink()
        regular.mkdir()
        self.index.scan(self.root, paths=[regular])
        self.assertIsNone(self.index.get(regular))
        self.assertEqual(self.index.get(self.root)["tree_size"], 0)

    def test_unsafe_changed_paths_rejected_and_checkpoint_untouched(self):
        self.write("okay.py", "import json\n")
        self.index.scan(self.root)
        before = self.index.status()
        for paths in ([self.home / "outside.txt"], [self.root / ".." / "outside.txt"], []):
            with self.assertRaises(ValueError):
                self.index.scan(self.root, paths=paths)
            self.assertEqual(self.index.status(), before)

    def test_targeted_refresh_requires_full_checkpoint(self):
        source = self.write("okay.py", "import json\n")
        with self.assertRaises(ValueError):
            self.index.scan(self.root, paths=[source])
        self.assertEqual(self.index.status()["roots"], [])

    def test_nested_root_is_a_view_and_preserves_sibling_coverage(self):
        source = self.write("nested/okay.py", "import json\n")
        sibling = self.write("other/sibling.txt")
        excluded = self.write("private/ignored.py")
        original = os.scandir

        def guarded(path):
            if canonical(path) == canonical(sibling.parent):
                raise PermissionError("test")
            return original(path)

        with patch("os.scandir", side_effect=guarded):
            self.index.scan(self.root, exclude=[excluded.parent])
        source.write_text("import pathlib")
        result = self.index.scan(source.parent)
        self.assertEqual(result["view"], canonical(source.parent))
        self.assertEqual(result["root"], canonical(self.root))
        self.assertEqual(result["directories"], 1)
        self.assertFalse(self.index.status()["roots"][0]["complete"])
        self.assertIsNone(self.index.get(sibling))
        self.assertEqual(self.index.get(source)["size"], source.stat().st_size)
        self.assertEqual(self.index.usage(self.root)["total_bytes"], source.stat().st_size)
        self.assertEqual(len(self.index.status()["roots"]), 1)
        self.assertEqual(self.index.get(source.parent)["parent"], canonical(self.root))
        self.assertEqual(self.index.scan(source.parent, paths=[source])["directories"], 1)
        with self.assertRaises(ValueError):
            self.index.scan(excluded.parent)
        with self.assertRaises(ValueError):
            self.index.scan(source.parent, paths=[sibling])
        with self.assertRaises(ValueError):
            self.index.scan(source.parent, exclude=[])
        self.assertIsNone(self.index.get(excluded))

    def test_larger_root_adopts_checkpoints_without_losing_evidence_or_exclusions(self):
        first = self.write("a/deep/one.py", "import json\n")
        second = self.write("b/two.py", "import sys\n")
        hidden = self.write("a/deep/private/no.py")
        self.index.scan(first.parent, exclude=[hidden.parent])
        self.index.scan(first.parent)
        self.index.scan(second.parent)
        self.index.enrich()
        before = self.index.get(first)["details"]
        result = self.index.scan(self.root)
        self.assertEqual(result["generation"], 3)
        self.assertEqual(self.index.enrich()["processed"], 0)
        self.assertEqual(self.index.get(first)["details"], before)
        self.assertEqual(self.index.relations(first)[0]["target"], "python:json")
        self.assertIsNone(self.index.get(hidden))
        self.assertEqual([r["path"] for r in self.index.status()["roots"]], [canonical(self.root)])
        self.assertEqual(self.index.usage(self.root)["file_paths"], 2)
        self.assertEqual(self.index.get(self.root)["tree_size"], first.stat().st_size + second.stat().st_size)
        self.assertEqual(self.index.get(first.parent)["parent"], canonical(first.parent.parent))
        self.assertEqual(self.index.get(second)["root"], canonical(self.root))
        self.assertEqual(self.index.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_adopted_root_replaced_by_a_file_loses_its_descendants(self):
        source = self.write("project/src/module.py", "import sys")
        project = source.parent.parent
        self.index.scan(project)
        self.index.enrich()
        self.assertTrue(self.index.relations(source))
        project.rename(self.home / "moved")
        project.write_bytes(b"x")

        result = self.index.scan(self.root)
        self.assertEqual(result["deleted"], 2)
        self.assertEqual(self.index.get(project)["kind"], "file")
        self.assertIsNone(self.index.get(source))
        self.assertEqual(self.index.relations(source), [])
        self.assertEqual(self.index.status()["apparent_bytes"], 1)
        self.assertEqual(self.index.get(self.root)["tree_size"], 1)

    def test_unreachable_child_rolls_back_adoption_and_missing_child_is_removed(self):
        child = self.write("a/deep/one.py")
        self.index.scan(child.parent)
        before = self.index.status()
        with patch("os.scandir", side_effect=PermissionError("test")):
            with self.assertRaises(PermissionError):
                self.index.scan(self.root)
        self.assertEqual(self.index.status(), before)
        child.unlink()
        child.parent.rmdir()
        self.index.scan(self.root)
        self.assertIsNone(self.index.get(child))
        self.assertEqual(self.index.status()["nodes"], 2)

    def test_index_does_not_read_file_contents_until_enrichment(self):
        self.write("script.py", "raise RuntimeError('not executed')\n")
        with patch("filegnos.core.enrich_file", side_effect=AssertionError("unexpected content read")):
            result = self.index.scan(self.root)
            self.index.get(self.root / "script.py")
            self.index.children(self.root)
            self.index.search("script")
        self.assertEqual(result["content_reads"], 0)

    def test_maximum_content_budget_agrees_with_extractor(self):
        source = self.write("small.py", "import json\n")
        self.index.scan(self.root)
        result = self.index.enrich(max_bytes=MAX_PARSE_BYTES)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(self.index.get(source)["semantic_status"], "ready")
        with self.assertRaises(ValueError):
            self.index.enrich(max_bytes=MAX_PARSE_BYTES + 1)

    def test_explicit_interest_prioritizes_older_subtree_and_survives_scan(self):
        old = self.write("old/module.py", "class Old: pass\n")
        recent = self.write("recent/module.py", "class Recent: pass\n")
        future = time.time_ns() + 10_000_000_000
        os.utime(recent, ns=(future, future))
        self.index.scan(self.root)
        self.index.prioritize(old.parent)
        self.index.scan(self.root)
        result = self.index.enrich(limit=1)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(self.index.get(old)["semantic_status"], "ready")
        self.assertEqual(self.index.get(recent)["semantic_status"], "pending")

    def test_retry_requeues_skipped_content_with_larger_budget(self):
        source = self.write("larger.py", "value = 1\n" * 20)
        self.index.scan(self.root)
        first = self.index.enrich(max_bytes=64)
        self.assertEqual(first["skipped"], 1)
        self.assertEqual(first["bytes_read"], 0)
        self.assertEqual(self.index.get(source)["semantic_status"], "skipped")
        self.assertEqual(self.index.enrich(max_bytes=1024)["processed"], 0)
        second = self.index.enrich(max_bytes=1024, retry=True)
        self.assertEqual(second["ready"], 1)
        self.assertEqual(self.index.get(source)["semantic_status"], "ready")

    def test_extractor_upgrade_invalidates_facts_but_retains_inventory(self):
        source = self.write("entry.py", "import json\nclass Entry: pass\n")
        self.index.scan(self.root)
        self.index.enrich()
        self.assertTrue(self.index.relations(source))
        before = self.index.status()
        with patch("filegnos.core.VERSION", VERSION + 1):
            with Index(self.home / "index.sqlite") as upgraded:
                self.assertEqual(upgraded.status()["nodes"], before["nodes"])
                self.assertEqual(upgraded.status()["roots"], before["roots"])
                row = upgraded.get(source)
                self.assertEqual(row["semantic_status"], "pending")
                self.assertEqual(row["details"], {})
                self.assertEqual(row["category"], "source")
                self.assertEqual(upgraded.relations(source), [])
                upgraded.enrich()
                self.assertEqual(upgraded.get(source)["details"]["extractor_version"], VERSION + 1)
                self.assertEqual(upgraded.relations(source)[0]["target"], "python:json")

    def test_deleted_percent_and_underscore_names_do_not_match_other_paths(self):
        wildcard = self.write("a_%/old.py", "import json\n")
        retained = self.write("abc_/keep.py", "import os\n")
        self.index.scan(self.root)
        wildcard.unlink()
        wildcard.parent.rmdir()
        self.index.scan(self.root)
        self.assertIsNone(self.index.get(wildcard))
        self.assertIsNotNone(self.index.get(retained))

    @staticmethod
    def compact_bytes(value):
        return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")

    def test_context_contains_symbols_imports_and_has_exact_byte_accounting(self):
        source = self.write("caffè.py", "import json\nimport pathlib\nclass Café:\n    pass\n")
        self.index.scan(self.root)
        self.index.enrich()
        full = self.index.context(source)
        row = full["nodes"][0]
        self.assertEqual(row["symbols"][0]["name"], "Café")
        self.assertEqual(row["relations"][0]["target"], "python:json")
        exact = len(self.compact_bytes(full))
        self.assertGreaterEqual(exact, 512)
        with patch("filegnos.core.enrich_file", side_effect=AssertionError("context read content")):
            same = self.index.context(source, max_bytes=exact)
        self.assertEqual(same, full)
        self.assertEqual(len(self.compact_bytes(same)), exact)

    def test_context_subtree_keeps_priority_order_and_tie_breaks(self):
        self.write("app/a.py", "x")
        self.write("app/b.py", "y")
        self.write("app/nested/package.json", "{}")
        self.write("app-other/package.json", "{}")
        self.index.scan(self.root)
        result = self.index.context(self.root / "app", limit=4)
        self.assertEqual([n["path"] for n in result["nodes"]],
                         ["nested", os.path.join("nested", "package.json"), "a.py", "b.py"])
        self.assertTrue(result["truncated"])

    def test_context_truncates_bytes_rows_and_details_explicitly(self):
        code = "\n".join("import m%d\nclass C%d: pass" % (i, i) for i in range(12))
        self.write("many.py", code)
        self.write("other.py", "import os\n")
        self.index.scan(self.root)
        self.index.enrich()
        full = self.index.context(self.root)
        many = next(row for row in full["nodes"] if row["path"] == "many.py")
        self.assertEqual(len(many["symbols"]), 8)
        self.assertEqual(len(many["relations"]), 8)
        self.assertTrue(many["details_truncated"])
        self.assertFalse(full["truncated"])
        header = dict(full, nodes=[])
        budget = max(512, len(self.compact_bytes(header)) + 16)
        bounded = self.index.context(self.root, max_bytes=budget)
        self.assertLessEqual(len(self.compact_bytes(bounded)), budget)
        self.assertTrue(bounded["truncated"])
        self.assertTrue(bounded["coverage_complete"])
        limited = self.index.context(self.root, limit=1)
        self.assertEqual(len(limited["nodes"]), 1)
        self.assertTrue(limited["truncated"])

    def test_context_distinguishes_incomplete_scan_from_output_truncation(self):
        child = self.write("private/retained.py", "import os\n")
        self.index.scan(self.root)
        original_scandir = os.scandir

        def guarded(path):
            if canonical(path) == canonical(child.parent):
                raise PermissionError("test coverage gap")
            return original_scandir(path)

        with patch("filegnos.core.os.scandir", side_effect=guarded):
            self.index.scan(self.root)
        result = self.index.context(self.root)
        self.assertFalse(result["coverage_complete"])
        self.assertFalse(result["truncated"])
        self.assertEqual(result["generation"], 2)

    def test_context_validates_budget_limit_and_indexed_path(self):
        source = self.write("entry.py", "import json\n")
        self.index.scan(self.root)
        self.assertIsInstance(self.index.context(source, max_bytes=1024 * 1024), dict)
        for value in (True, 511, 1024 * 1024 + 1):
            with self.assertRaises(ValueError):
                self.index.context(source, max_bytes=value)
        for value in (True, 0, 1001):
            with self.assertRaises(ValueError):
                self.index.context(source, limit=value)
        with self.assertRaises(ValueError):
            self.index.context(self.root / "not-indexed")


if __name__ == "__main__":
    unittest.main()
