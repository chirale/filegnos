"""Accounting, scan policy and public query interfaces."""

from contextlib import redirect_stdout, contextmanager
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.cli import main
from filegnos.core import canonical
from filegnos.paths import mount_points
from filegnos.ipc import IndexServer
from filegnos.usage import METRICS


class UsageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        self.root = home / "root"
        self.root.mkdir()
        self.index = Index(home / "test.sqlite")
        self.addCleanup(self.index.close)

    def cli(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--db", self.index.path, *map(str, args)]), 0)
        return output.getvalue()

    def write(self, name, data=b"x"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_sparse_cross_branch_links_rename_and_reverse_enumeration(self):
        size = 64 * 1024 * 1024
        source = self.write("z/data.py")
        with source.open("r+b") as output:
            output.truncate(size)
        other = self.root / "a" / "data.bin"
        other.parent.mkdir()
        link = self.root / "alias"
        try:
            os.link(source, other)
            link.symlink_to(source.parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("hard links and symlinks required")
        self.index.scan(self.root)
        apparent = self.index.usage(self.root)
        self.assertEqual(apparent["total_bytes"], 2 * size)
        self.assertEqual(apparent["file_paths"], 2)
        self.assertEqual(apparent["categories"]["file"]["bytes"], size)
        self.assertEqual(self.index.usage(link)["total_bytes"], 0)
        self.assertEqual(self.index.usage(source)["total_bytes"], size)
        self.assertEqual(self.index.usage(other.parent, "logical-unique")["total_bytes"], size)
        unique = self.index.usage(self.root, "logical-unique")
        self.assertEqual(unique["total_bytes"], size)
        self.assertEqual(unique["shared_bytes"], size)
        self.assertEqual(unique["categories"], {"source": {"bytes": size, "files": 1}})
        self.assertEqual(unique["aliases"][0]["owner"], canonical(source))
        self.assertEqual(unique["aliases"][0]["path"], canonical(other))
        self.assertEqual([r["bytes"] for r in unique["branches"]], [size, 0, 0])
        self.assertEqual(sum(r["shared_bytes"] for r in unique["branches"]), size * 2)
        self.assertEqual(self.index.children(self.root, metric="logical-unique", limit=1)[0]["name"], "z")
        allocated = getattr(source.stat(), "st_blocks", None)
        blocks = self.index.usage(self.root, "allocated-unique")
        if allocated is not None:
            self.assertEqual(blocks["total_bytes"], allocated * 512)
            self.assertEqual(blocks["shared_bytes"], allocated * 512)
        else:
            self.assertEqual(blocks["unavailable_blocks"], 1)
            self.assertFalse(blocks["measurement_complete"])

        original = os.scandir

        @contextmanager
        def reverse(directory):
            with original(directory) as stream:
                yield reversed(list(stream))

        with patch("os.scandir", side_effect=reverse):
            self.index.scan(self.root)
        again = self.index.usage(self.root, "logical-unique")
        self.assertEqual(again, dict(unique, generation=2))
        renamed = other.with_suffix(".py")
        other.rename(renamed)
        self.index.scan(self.root, paths=[other, renamed])
        changed = self.index.usage(self.root, "logical-unique")
        self.assertEqual(changed["aliases"][0]["owner"], canonical(renamed))
        self.assertEqual(changed["aliases"][0]["path"], canonical(source))
        self.assertEqual(changed["total_bytes"], size)
        self.assertEqual(self.index.usage(self.root, "allocated-unique")["total_bytes"], blocks["total_bytes"])
        self.assertEqual(self.index.usage(self.root)["total_bytes"], 2 * size)

    def test_unknown_identities_missing_blocks_and_paging(self):
        for name in ("a/b.py", "ab/c.py", "d", "e", "f", "g"):
            self.write(name, b"abcd")
        self.index.scan(self.root)
        with self.index.db as db:
            db.execute("UPDATE nodes SET dev='1',ino='0',allocated=NULL WHERE kind='file'")
            db.execute("UPDATE nodes SET dev='2',ino='3',allocated=512 WHERE name IN ('d','e','f')")
            db.execute("UPDATE nodes SET dev='3',ino='3',allocated=512 WHERE name='g'")
        with patch("os.lstat", side_effect=AssertionError("query touched filesystem")):
            result = self.index.usage(self.root, "allocated-unique", limit=1)
            self.assertEqual(result["unknown_identities"], 2)
            self.assertEqual(result["unavailable_blocks"], 2)
            status = self.index.status()
            self.assertEqual(status["unique_allocated_bytes"], result["total_bytes"])
            self.assertEqual(status["unknown_identities"], result["unknown_identities"])
            self.assertEqual(status["unavailable_blocks"], result["unavailable_blocks"])
            self.assertFalse(result["measurement_complete"])
            self.assertEqual(result["total_bytes"], 1024)
            self.assertEqual(result["counted_files"], 4)
            self.assertEqual(result["alias_count"], 2)
            self.assertEqual(result["branch_count"], 6)
            self.assertTrue(result["truncated"])
            self.assertEqual(len(result["aliases"]), 1)
            self.assertEqual(len(result["branches"]), 1)
            for metric, expected in zip(METRICS, (24, 16, 1024)):
                full = self.index.usage(self.root, metric)
                self.assertEqual(sum(c["bytes"] for c in full["categories"].values()), expected)
                self.assertEqual(sum(b["bytes"] for b in full["branches"]), expected)
                self.assertEqual(sum(b["usage_bytes"] for b in self.index.children(self.root, metric=metric)), expected)
                self.assertEqual(self.index.usage(self.root, metric, limit=1, offset=1)["total_bytes"], expected)
            self.assertEqual(self.index.usage(self.root / "a")["total_bytes"], 4)
        self.assertIn("blocchi non disponibili", self.cli("tree", self.root, "--metric", "allocated-unique"))

    def test_conflicting_saved_observations_of_one_inode(self):
        self.write("a.py", b"xx")
        self.write("b.bin", b"xxxx")
        self.index.scan(self.root)
        with self.index.db as db:
            db.execute("UPDATE nodes SET dev='2',ino='3' WHERE kind='file'")
        report = self.index.usage(self.root, "logical-unique")
        self.assertEqual(report["total_bytes"], self.index.status()["unique_file_bytes"])
        self.assertEqual(report["total_bytes"], 4)
        self.assertEqual(report["inconsistent_identities"], 1)
        self.assertFalse(report["measurement_complete"])

    def test_owner_priority_precedes_pagination_and_lexical_order(self):
        names = ["a.bin", "b.txt", "c.py", "d.gguf", "e.gguf"]
        for name in names:
            self.write(name)
        self.index.scan(self.root)
        with self.index.db as db:
            db.execute("UPDATE nodes SET dev='1',ino='2' WHERE kind='file'")
        for expected in ("d.gguf", "e.gguf", "c.py", "b.txt", "a.bin"):
            result = self.index.usage(self.root, "logical-unique", limit=1)
            self.assertEqual(result["total_bytes"], 1)
            self.assertEqual(result["branches"][0]["path"], canonical(self.root / expected))
            if result["aliases"]:
                self.assertEqual(result["aliases"][0]["owner"], canonical(self.root / expected))
            with self.index.db as db:
                db.execute("DELETE FROM nodes WHERE name=?", (expected,))

    def test_branch_gaps_include_retained_records_and_recover_independently(self):
        private = self.write("private/old", b"saved")
        public = self.write("public/readable")
        unknown = self.root / "unknown"
        self.index.scan(self.root)
        private.unlink()
        unknown.mkdir()
        original = os.scandir

        def denied(directory):
            if canonical(directory) in {canonical(private.parent), canonical(unknown)}:
                raise PermissionError("test")
            return original(directory)

        with patch("os.scandir", side_effect=denied):
            self.index.scan(self.root)
        self.assertTrue(self.index.usage(public.parent)["coverage_complete"])
        self.assertTrue(self.index.get(private)["inaccessible"])
        self.assertEqual(self.index.usage(private.parent)["total_bytes"], 5)
        for metric in METRICS:
            report = self.index.usage(self.root, metric)
            self.assertFalse(report["coverage_complete"])
            self.assertEqual(report["gap_count"], 2)
            self.assertEqual(len([b for b in report["branches"] if b["inaccessible"]]), 2)
            self.assertIn("inaccessibile", self.cli("tree", self.root, "--metric", metric))
            with patch("builtins.input", return_value="q"):
                self.assertIn("inaccessibile", self.cli("browse", unknown, "--metric", metric))
        self.index.scan(self.root, paths=[private])
        self.assertEqual(self.index.usage(self.root)["gap_count"], 1)
        self.assertIsNone(self.index.get(private))
        self.index.scan(self.root, paths=[unknown / "child"])
        self.assertTrue(self.index.usage(self.root)["coverage_complete"])

    def test_root_itself_inaccessible_on_first_scan(self):
        with patch("os.scandir", side_effect=PermissionError("test")):
            self.index.scan(self.root)
        self.assertTrue(self.index.usage(self.root)["inaccessible"])
        self.assertIn("inaccessibile", self.cli("tree", self.root))

    def test_persistent_exclusions_and_nested_refresh(self):
        excluded = self.write("cache/sub/unused")
        keep = self.write("cache-other/sub/keep")
        git = self.write(".git")
        self.index.scan(self.root)
        first = json.loads(self.cli("scan", self.root, "--exclude", excluded.parents[1],
                                    "--exclude", git, "--enrich", 0))
        self.assertEqual(first["exclusions"]["paths"], sorted(map(canonical, [excluded.parents[1], git])))
        self.assertEqual(self.index.get(self.root)["category"], "directory")
        self.assertIsNone(self.index.get(excluded))
        self.assertIsNotNone(self.index.get(keep))
        with Index(self.index.path) as reopened:
            reopened.scan(self.root, paths=[excluded])
            reopened.scan(self.root)
            self.assertEqual(reopened.usage(self.root)["total_bytes"], 1)
            self.assertEqual(reopened.status()["roots"][0]["exclusions"], first["exclusions"])
            self.assertIsNone(reopened.get(excluded.parent))
        new = self.write("new/subtree/child")
        self.index.scan(self.root, paths=[new])
        self.assertEqual(self.index.usage(self.root)["total_bytes"], 2)
        self.assertEqual(self.index.get(self.root)["tree_size"], 2)
        self.cli("scan", self.root, "--clear-exclusions", "--enrich", 0)
        self.assertEqual(self.index.usage(self.root)["total_bytes"], 4)
        self.assertIsNotNone(self.index.get(excluded))
        with self.assertRaises(ValueError):
            self.index.scan(self.root, exclude=[self.root.parent])

    def test_mount_paths_are_resolved_again_on_refresh(self):
        blocked = self.write("mount with space/sub/inside")
        other = self.write("elsewhere/unrelated")
        mounts = [(canonical(self.root), "ext4"), (canonical(blocked.parents[1]), "proc")]
        with patch("filegnos.paths.mount_points", return_value=mounts):
            self.cli("scan", self.root, "--exclude-mount-type", "proc", "--enrich", 0)
            self.index.scan(self.root, paths=[blocked])
            self.assertIsNone(self.index.get(blocked))
            self.assertEqual(self.index.usage(self.root)["exclusions"]["mount_types"], ["proc"])
            with self.assertRaises(ValueError):
                self.index.scan(self.root, exclude_mount_types=["ext4"])
        with patch("filegnos.paths.mount_points", return_value=mounts[:1]):
            self.assertEqual(self.index.scan(self.root, paths=[other])["mode"], "full")
            self.assertIsNotNone(self.index.get(blocked))
        info = b"10 20 0:12 / /a\\040b\\134c rw shared:1 - tmpfs tmpfs rw\n"
        with patch("sys.platform", "linux"), patch("builtins.open", return_value=io.BytesIO(info)):
            self.assertEqual(list(mount_points()), [("/a b\\c", "tmpfs")])

    def test_cli_and_rpc_report_identical_totals_and_filter_code(self):
        manifest = self.write("pyproject.toml", b"[project]\n")
        self.write(".git", b"")
        self.write("app.py", b"import os\n")
        self.write(".venv/site-packages/lib.py", b"import sys\n")
        self.index.scan(self.root)
        self.index.enrich()
        server = IndexServer(self.index, "unused.sock")
        self.addCleanup(server.close)

        def rpc(method, **params):
            raw = json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params)).encode()
            return json.loads(server.handle(raw))

        self.assertIn("usage", rpc("capabilities")["result"]["methods"])
        for metric in METRICS:
            params = dict(path=str(self.root), metric=metric, limit=1)
            result = json.loads(self.cli("usage", self.root, "--metric", metric, "--limit", 1))
            self.assertEqual(rpc("usage", **params)["result"], result)
            row = rpc("children", **params)["result"][0]
            self.assertEqual(row["usage_bytes"], result["branches"][0]["bytes"])
        found = json.loads(self.cli("find", "--language", "python", "--repository", self.root,
                                    "--manifest", manifest, "--no-venv", "--no-cache",
                                    "--no-dependency", "--summary"))
        response = rpc("search", language="python", repository=str(self.root), manifest=str(manifest),
                       venv=False, cache=False, dependency=False, summary=True)
        self.assertEqual(response["result"], found)
        self.assertEqual(found["summary"]["matches"], 1)
        self.assertEqual(found["summary"]["ast"]["relations"], 1)
        for method, params in (("search", {"venv": 1}), ("search", {"summary": "false"}),
                               ("usage", {"metric": "bad"}), ("usage", {"limit": 0}),
                               ("children", {"path": str(self.root), "metric": []})):
            self.assertEqual(rpc(method, **params)["error"]["code"], -32602)
        with self.assertRaises(ValueError):
            self.index.usage(self.root, "bad")
        with self.assertRaises(ValueError):
            self.index.usage(self.root / "missing")


if __name__ == "__main__":
    unittest.main()
