"""Integration checks for opt-in model verification and saved comparison evidence."""

from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from filegnos import Index, models
from filegnos.cli import main
from filegnos.paths import canonical
from test_filegnos_layout import descriptor, gguf, safetensors, string


def weights(order="ab", data=b"abcd", title="Example"):
    header = {"__metadata__": {"modelspec.title": title}}
    for i, name in enumerate(order):
        header[name] = dict(dtype="U8", shape=[2], data_offsets=[i * 2, i * 2 + 2])
    return safetensors(header) + data


class ModelReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base / "root"
        self.root.mkdir()
        self.index = Index(base / "index.sqlite")
        self.addCleanup(self.index.close)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def scan(self):
        self.index.scan(self.root)
        self.index.enrich()

    def test_exact_equivalent_and_distinct(self):
        original = self.write("a.safetensors", weights())
        copy = self.write("downloads/b.safetensors", weights())
        repacked = self.write("c.safetensors", weights("ba", b"cdab", "Longer header"))
        self.write("d.safetensors", weights(data=b"abce"))
        self.write("e.safetensors", weights("ac"))
        self.scan()
        with patch.object(models, "_hash_stream", side_effect=AssertionError):
            checked = self.index.verify_models()
        self.assertEqual(checked["summary"]["layout_counts"], {"checked": 5})
        self.assertFalse(checked["binary_duplicates"])
        result = self.index.verify_models(compare=True)
        self.assertEqual(result["verification"]["hashed_files"], 5)
        self.assertEqual(result["summary"]["logical_duplicate_bytes"], len(weights()))
        self.assertIsNone(result["summary"]["reclaimable_bytes"])
        self.assertEqual(result["binary_duplicates"], [
            dict(sha256=hashlib.sha256(weights()).hexdigest(), logical_extra_bytes=len(weights()), installed_tags=[],
                 paths=sorted(map(canonical, (original, copy))))])
        group, = result["equivalent_weights"]
        self.assertEqual(set(group["paths"]), set(map(canonical, (original, copy, repacked))))
        self.assertEqual(self.index.models(copy.parent)["summary"]["source_counts"], {"download": 1})
        self.assertFalse(self.index.models(copy)["binary_duplicates"])
        with self.assertRaises(ValueError):
            self.index.models(self.root / "missing")

    def test_hash_all_includes_singletons_and_reuses_saved_evidence(self):
        path = self.write("one/model.safetensors", weights())
        self.write("two/model.safetensors", weights(title="Another"))
        self.scan()
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(["--db", self.index.path, "models", str(path), "--hash-all"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["verification"]["hashed_files"], 1)
        self.assertEqual(report["files"][0]["comparison"]["sha256"], hashlib.sha256(weights()).hexdigest())
        result = self.index.verify_models(hash_all=True)
        self.assertEqual(result["verification"]["hashes_reused"], 1)
        self.assertEqual(result["verification"]["hashed_files"], 1)

    def test_new_framework_metadata_keeps_existing_digests(self):
        data = safetensors({"__metadata__": {"format": "mlx"},
                            "x": {"dtype": "U8", "shape": [2], "data_offsets": [0, 2]}}) + b"ab"
        self.write("weights.safetensors", data)
        self.scan()
        with patch("filegnos.tensor_layout.declares_mlx", return_value=False):
            previous = self.index.verify_models(hash_all=True)["files"][0]
        self.assertNotIn("framework_claim", previous["layout"])
        with patch.object(models, "_hash_stream", side_effect=AssertionError):
            refreshed = self.index.verify_models(hash_all=True)["files"][0]
        self.assertEqual(refreshed["layout"]["framework_claim"], "mlx")
        self.assertEqual(previous["comparison"], refreshed["comparison"])

    def test_gguf_padding_and_truncated_files(self):
        header = gguf([descriptor("x", (1,)), descriptor("y", (1,), offset=32)])
        data = header + b"abcd" + bytes(28) + b"efgh"
        self.write("a.gguf", data)
        self.write("b.gguf", header + b"abcd" + b"x" * 28 + b"efgh" + b"trailer")
        self.write("c.gguf", data[:-1])
        self.write("d.gguf.partial", data[:-1])
        self.scan()
        result = self.index.verify_models(compare=True)
        self.assertEqual(result["summary"]["incomplete"], 2)
        self.assertEqual(result["summary"]["layout_counts"], {"checked": 2, "incomplete": 2})
        self.assertEqual(result["summary"]["binary_duplicate_groups"], 1)
        self.assertEqual(result["summary"]["equivalent_weight_groups"], 1)
        a, b, c, d = result["files"]
        self.assertEqual(result["equivalent_weights"][0]["paths"], [a["path"], b["path"]])
        self.assertEqual(c["layout"]["tensors_out_of_bounds"], 1)
        self.assertEqual(c["layout"]["expected_min_bytes"], len(data))
        self.assertIsNone(d["comparison"]["tensor_sha256"])
        self.assertEqual(self.index.get(c["path"])["model_identity"]["download_status"], "incomplete")

    def test_installed_weight_totals_exclude_copies_and_truncated_layers(self):
        arch = string(b"general.architecture") + struct.pack("<I", 8) + string(b"family")
        data = gguf([descriptor("x", (1,))], [arch]) + b"abcd"
        layers = []
        for payload in (data, data[:-1]):
            digest = hashlib.sha256(payload).hexdigest()
            self.write("models/blobs/sha256-" + digest, payload)
            layers.append({"mediaType": "application/vnd.ollama.image.model", "digest": "sha256:" + digest})
        self.write("models/manifests/registry.example/team/pkg/tag", json.dumps({"layers": layers}).encode())
        self.write("downloads/copy.gguf", data)
        self.index.scan(self.root)
        self.index.enrich(max_bytes=64)
        self.index.verify_models(compare=True)
        self.index.enrich(retry=True)
        report = self.index.models()
        family = report["summary"]["by_architecture"]["family"]
        self.assertEqual(family, dict(files=3, logical_bytes=3 * len(data) - 1, installed_weights=1,
                                     installed_weight_bytes=len(data), incomplete=1, incomplete_bytes=len(data) - 1))
        self.assertEqual(report["binary_duplicates"][0]["installed_tags"], ["registry.example/team/pkg:tag"])
        self.assertEqual(report["summary"]["compared_files"], 2)

    def test_hard_links_and_shared_observations(self):
        a = self.write("a.safetensors", weights())
        try:
            os.link(a, self.root / "alias.safetensors")
        except OSError as exc:
            self.skipTest(str(exc))
        self.scan()
        result = self.index.verify_models(compare=True)
        self.assertEqual(result["summary"]["unique_files"], 1)
        self.assertEqual(result["summary"]["path_count"], 2)
        self.assertEqual(result["verification"]["hashed_files"], 0)
        self.assertFalse(result["binary_duplicates"])
        self.write("copy.safetensors", weights())
        self.scan()

        def shared(fd, size):
            return dict(status="known", shared_bytes=size, layout_id="shared")

        with patch.object(models, "extent_info", shared):
            result = self.index.verify_models(compare=True)
            self.assertEqual(result["verification"]["hashed_files"], 2)
            self.assertEqual(result["summary"]["shared_extent_groups"], 1)
            self.assertEqual(result["summary"]["logical_duplicate_bytes"], len(weights()))
            self.index.verify_models(a)
            self.assertFalse(self.index.models()["shared_extents"])

    def test_read_only_cache_and_invalidation(self):
        a = self.write("a.safetensors", weights())
        b = self.write("b.safetensors", weights())
        self.scan()
        self.index.verify_models(compare=True)
        self.scan()
        with patch.object(models, "_open", side_effect=AssertionError):
            with Index(self.index.path, read_only=True) as reader:
                self.assertEqual(reader.models()["summary"]["binary_duplicate_groups"], 1)
                with self.assertRaises(ValueError):
                    reader.verify_models()
        with patch.object(models, "_hash_stream", side_effect=AssertionError):
            reused = self.index.verify_models(compare=True)
        self.assertEqual(reused["verification"]["hashes_reused"], 2)
        b.write_bytes(weights(data=b"abce"))
        os.utime(b, ns=(a.stat().st_atime_ns, a.stat().st_mtime_ns + 2_000_000_000))
        self.scan()
        self.assertFalse(self.index.models()["binary_duplicates"])
        result = self.index.verify_models(compare=True)
        self.assertFalse(result["binary_duplicates"])
        self.assertEqual(result["verification"]["hashes_reused"], 1)
        self.assertEqual(result["verification"]["hashed_files"], 1)

    def test_change_during_comparison_requires_rescan(self):
        a = self.write("a.safetensors", weights())
        self.write("b.safetensors", weights())
        self.scan()
        original = models._hash_stream

        def change(stream, size, tensors):
            hashes = original(stream, size, tensors)
            if os.fstat(stream.fileno()).st_ino == a.stat().st_ino:
                with a.open("ab") as writer:
                    writer.write(b"x")
            return hashes

        with patch.object(models, "_hash_stream", change):
            changed = self.index.verify_models(compare=True)
        self.assertEqual(changed["verification"]["stale"], 1)
        self.assertFalse(changed["binary_duplicates"])
        self.assertEqual(self.index.get(a)["semantic_status"], "stale")
        self.assertEqual(self.index.verify_models()["verification"]["stale"], 1)
        self.assertFalse(self.index.models(a)["files"][0]["comparison"])

    def test_concurrent_scan_wins_over_verification(self):
        path = self.write("model.safetensors", weights())
        self.scan()
        inspect = models._inspect

        def rescan(row, observed_ns):
            evidence = inspect(row, observed_ns)
            path.write_bytes(weights(title="New title"))
            with Index(self.index.path) as other:
                other.scan(self.root)
            return evidence

        with patch.object(models, "_inspect", rescan):
            result = self.index.verify_models()
        self.assertEqual(result["verification"]["concurrent_updates"], 1)
        self.assertEqual(result["files"], [])
        self.assertEqual(self.index.get(path)["semantic_status"], "pending")

    def test_unknown_identity_does_not_authorize_a_content_read(self):
        self.write("a.safetensors", weights())
        self.write("b.safetensors", weights())
        self.scan()
        with self.index.db:
            self.index.db.execute("UPDATE nodes SET ino=NULL WHERE category='model'")
        with patch.object(models, "read_layout", side_effect=AssertionError):
            report = self.index.verify_models(compare=True)
        self.assertEqual(report["summary"]["unknown_identities"], 2)
        self.assertEqual(report["verification"]["stale"], 2)
        self.assertFalse(report["binary_duplicates"])

    def test_replaced_parent_cannot_redirect_reads(self):
        path = self.write("work/model.safetensors", weights())
        self.scan()
        moved = self.root / "moved"
        path.parent.rename(moved)
        try:
            path.parent.symlink_to(moved, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        with patch.object(models, "read_layout", side_effect=AssertionError):
            result = self.index.verify_models()
        self.assertEqual(result["verification"]["stale"], 1)

    def test_cli_query_and_explicit_comparison(self):
        self.write("a.safetensors", weights())
        self.write("b.safetensors", weights())
        self.scan()
        for options in (["--verify"], ["--compare"], []):
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["--db", self.index.path, "models", str(self.root), *options]), 0)
            report = json.loads(output.getvalue())
            self.assertEqual("verification" in report, bool(options))
            self.assertEqual(report["summary"]["binary_duplicate_groups"], int(options != ["--verify"]))


if __name__ == "__main__":
    unittest.main()
