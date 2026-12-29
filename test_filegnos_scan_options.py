"""Shallow inventory, coverage and cancellation for interactive scans."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.paths import canonical


class ScanOptionsTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = home / "project"
        self.root.mkdir()
        self.index = self.enterContext(Index(home / "test.sqlite"))

    def test_shallow_root_is_partial_until_recursive_refresh(self):
        direct = self.root / "a.txt"
        direct.write_bytes(b"abc")
        for i in range(10):
            (self.root / str(i)).mkdir()
        nested = self.root / "0" / "b.txt"
        nested.write_bytes(b"1234")
        result = self.index.scan(self.root, recursive=False)
        self.assertEqual(result["mode"], "shallow")
        self.assertEqual(result["directories"], 1)
        self.assertEqual(result["skipped_directories"], 10)
        self.assertEqual(result["errors"], [])
        self.assertIsNone(self.index.get(nested))
        self.assertEqual(self.index.get(self.root)["tree_size"], 3)
        self.assertTrue(self.index.get(direct)["coverage_complete"])
        self.assertFalse(self.index.get(nested.parent)["coverage_complete"])
        self.assertFalse(self.index.get(nested.parent)["inaccessible"])
        self.index.scan(self.root, recursive=False)
        status = self.index.status()["roots"][0]
        self.assertFalse(status["complete"])
        self.assertEqual(len(status["errors"]), 1)
        self.assertTrue(status["errors"][0]["shallow"])
        self.index.scan(nested.parent)
        self.assertFalse(self.index.usage(self.root)["coverage_complete"])
        self.assertTrue(self.index.usage(nested.parent)["coverage_complete"])
        for metric in ("logical-paths", "logical-unique"):
            branches = {item["name"]: item for item in self.index.children(self.root, metric=metric)}
            self.assertTrue(branches["0"]["coverage_complete"])
            self.assertFalse(branches["1"]["coverage_complete"])
            self.assertTrue(branches["a.txt"]["coverage_complete"])
        self.index.scan(self.root)
        self.assertTrue(self.index.status()["roots"][0]["complete"])
        self.assertEqual(self.index.usage(self.root)["total_bytes"], 7)

    def test_shallow_view_keeps_unvisited_data_and_saved_exclusions(self):
        folder = self.root / "src"
        repo = folder / "module"
        repo.mkdir(parents=True)
        (repo / ".git").mkdir()
        source = repo / "kept.py"
        source.write_bytes(b"print(1)")
        ignored = folder / "private"
        ignored.mkdir()
        self.index.scan(self.root, exclude=[ignored])
        source.unlink()
        (folder / "direct.txt").write_bytes(b"new")
        result = self.index.scan(folder, recursive=False)
        self.assertEqual(result["view"], canonical(folder))
        self.assertEqual(result["root"], canonical(self.root))
        self.assertEqual(result["skipped_directories"], 1)
        self.assertIsNone(self.index.get(ignored))
        self.assertEqual(self.index.get(repo)["category"], "repository")
        self.assertIsNotNone(self.index.get(source))
        self.assertFalse(self.index.get(source)["coverage_complete"])
        self.assertEqual(self.index.get(self.root)["tree_size"], 11)
        repo.rename(self.root / "moved")
        result = self.index.scan(folder, recursive=False)
        self.assertEqual(result["deleted"], 3)
        self.assertIsNone(self.index.get(source))
        self.assertEqual(self.index.get(self.root)["tree_size"], 3)
        self.assertTrue(self.index.status()["roots"][0]["complete"])

    def test_shallow_root_preserves_directory_totals_but_not_former_file_sizes(self):
        kept = self.root / "kept"
        kept.mkdir()
        (kept / "child.txt").write_bytes(b"saved")
        replaced = self.root / "replaced"
        replaced.write_bytes(b"obsolete")
        self.index.scan(self.root)
        replaced.unlink()
        replaced.mkdir()
        self.index.scan(self.root, recursive=False)
        self.assertEqual(self.index.get(kept)["tree_size"], 5)
        self.assertEqual(self.index.get(replaced)["tree_size"], 0)
        self.assertEqual(self.index.get(self.root)["tree_size"], 5)
        self.assertEqual(self.index.usage(self.root)["total_bytes"], 5)

    def test_shallow_scan_preserves_access_errors_and_rejects_root_adoption(self):
        private = self.root / "private"
        private.mkdir()
        scandir = os.scandir

        def guarded(path):
            if canonical(path) == canonical(private):
                raise PermissionError("test")
            return scandir(path)

        with patch("os.scandir", side_effect=guarded):
            self.index.scan(self.root)
        self.index.scan(self.root, recursive=False)
        self.assertTrue(self.index.get(private)["inaccessible"])
        before = self.index.status()
        with self.assertRaisesRegex(ValueError, "Include subdirectories"):
            self.index.scan(self.root.parent, recursive=False)
        self.assertEqual(self.index.status(), before)

    def test_progress_and_cancellation_roll_back_even_at_commit(self):
        self.index.scan(self.root)
        before = self.index.status()
        for i in range(150):
            (self.root / str(i)).touch()
        for cancel_at in (128, 150):
            snapshots = []

            def progress(counts):
                snapshots.append(counts)
                if counts["enumerated"] >= cancel_at:
                    raise RuntimeError("cancelled")

            with self.assertRaisesRegex(RuntimeError, "cancelled"):
                self.index.scan(self.root, progress=progress)
            self.assertEqual(snapshots[0], {"directories": 0, "enumerated": 0})
            self.assertEqual(snapshots[-1], {"directories": 1, "enumerated": cancel_at})
            self.assertEqual(self.index.status(), before)
            self.assertFalse(self.index.db.in_transaction)
