"""Model store links, read budgets and checkpoint-only queries."""

import json
import os
from pathlib import Path
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.core import canonical
from filegnos.semantic import MAX_ITEMS


class StoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        self.root = base / "root"
        self.root.mkdir()
        self.store = self.root / ".ollama" / "models"
        self.index = Index(base / "index.sqlite")
        self.addCleanup(self.index.close)

    @staticmethod
    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def manifest(self, tag, layers, **options):
        path = self.store / "manifests" / "registry.ollama.ai" / "library" / "test" / tag
        return self.write(path, json.dumps(dict(layers=layers, **options)).encode())

    def blob(self, digit, data):
        return self.write(self.store / "blobs" / ("sha256-" + digit * 64), data)

    @staticmethod
    def layer(digit, role="model"):
        return dict(digest="sha256:" + digit * 64, mediaType="application/vnd.ollama.image." + role)

    @staticmethod
    def link(alias, target):
        alias.parent.mkdir(parents=True, exist_ok=True)
        try:
            alias.symlink_to(target)
        except (NotImplementedError, OSError):
            raise unittest.SkipTest("symlink creation unavailable")

    @staticmethod
    def tensor():
        header = json.dumps({"t": dict(dtype="F32", shape=[1], data_offsets=[0, 4])}).encode()
        return struct.pack("<Q", len(header)) + header + b"1234"

    def test_priority_uses_new_manifest_in_same_batch_and_never_promotes_by_size(self):
        blob = self.blob("a", b"GGUF" + struct.pack("<IQQ", 3, 10, 0))
        other = self.blob("b", b"ordinary file")
        large = self.write(self.root / "large", b"")
        with large.open("ab") as stream:
            stream.truncate(64 * 1024 * 1024)
        future = time.time_ns() + 10_000_000_000
        for path in (other, large):
            os.utime(path, ns=(future, future))
        manifest = self.manifest("latest", [self.layer("a")])
        self.index.scan(self.root)
        self.assertEqual(self.index.enrich(limit=2)["processed"], 2)
        self.assertEqual(self.index.get(manifest)["format"], "ollama")
        self.assertEqual(self.index.get(blob)["format"], "gguf")
        self.assertEqual(self.index.get(other)["semantic_status"], "pending")
        self.index.enrich(limit=1)
        self.assertEqual(self.index.get(other)["category"], "file")
        self.assertEqual(self.index.get(other)["semantic_status"], "ready")
        self.index.enrich()
        self.assertEqual(self.index.get(large)["category"], "file")

    def test_shared_refs_roles_and_missing_blobs_reconcile_without_manifest_reread(self):
        model = self.blob("a", b"payload")
        first = self.manifest("latest", [self.layer("a")], config=self.layer("b"))
        second = self.manifest("other", [self.layer("a", "adapter")])
        self.index.scan(self.root)
        self.index.enrich()
        with patch("os.lstat", side_effect=AssertionError("query touched filesystem")):
            refs = self.index.relations(first)
            shared = self.index.relations(second)
            counts = self.index.status()["ollama"]
        self.assertEqual(refs[0]["target"], "sha256:" + "a" * 64)
        self.assertEqual(refs[0]["evidence"]["role"], "model")
        self.assertEqual(refs[0]["file"], canonical(model))
        self.assertEqual(shared[0]["file"], canonical(model))
        self.assertEqual(shared[0]["evidence"]["role"], "adapter")
        self.assertEqual(refs[1]["evidence"]["role"], "config")
        self.assertIsNone(refs[1]["file"])
        self.assertEqual(counts, dict(manifests=2, references_count=3, unresolved_references=1,
                                      unique_blobs=1, unique_file_bytes=7))
        config = self.blob("b", b"{}")
        self.index.scan(self.root, paths=[config])
        self.assertEqual(self.index.relations(first)[1]["file"], canonical(config))
        self.assertEqual(self.index.status()["ollama"]["unique_file_bytes"], 9)
        model.unlink()
        self.index.scan(self.root, paths=[model])
        self.assertIsNone(self.index.relations(second)[0]["file"])
        self.assertEqual(self.index.status()["ollama"]["unique_file_bytes"], 2)
        first.unlink()
        self.index.scan(self.root, paths=[first])
        self.assertEqual(self.index.status()["ollama"]["manifests"], 1)
        self.assertEqual(self.index.status()["ollama"]["unique_file_bytes"], 0)

    def test_manifest_bounded_read_and_digest_validation(self):
        invalid = [{"digest": "sha256:../../credentials"}, None, {"digest": 1}]
        manifest = self.manifest("latest", invalid + [self.layer("c")] * MAX_ITEMS)
        self.index.scan(self.root)
        tiny = self.index.enrich(max_bytes=64)
        self.assertEqual(tiny["skipped"], 1)
        self.assertEqual(tiny["bytes_read"], 0)
        self.assertFalse(self.index.relations(manifest))
        self.index.enrich(retry=True)
        metadata = self.index.get(manifest)["details"]["metadata"]
        self.assertEqual(metadata["invalid_references"], 3)
        self.assertTrue(metadata["truncated"])
        self.assertFalse(metadata["digests_verified"])
        self.assertEqual(len(self.index.relations(manifest, limit=1000)), MAX_ITEMS - 3)

    def test_alias_added_after_initial_parse_requeues_only_target(self):
        target = self.write(self.root / "blobs" / "1234", self.tensor())
        self.index.scan(self.root)
        self.index.enrich()
        self.assertEqual(self.index.get(target)["category"], "file")
        alias = self.root / "snapshots" / "weights.safetensors"
        self.link(alias, os.path.relpath(target, alias.parent))
        self.index.scan(self.root, paths=[alias])
        self.assertEqual(self.index.get(target)["semantic_status"], "pending")
        self.assertEqual(self.index.enrich(limit=1)["bytes_read"], len(self.tensor()) - 4)
        model = self.index.get(target)
        self.assertEqual(model["format"], "safetensors")
        self.assertEqual(model["details"]["metadata"]["safetensors_alias"], canonical(alias))
        self.assertEqual(self.index.get(alias)["kind"], "symlink")
        self.index.scan(self.root)
        self.assertEqual(self.index.enrich()["processed"], 0)
        self.assertEqual(len(self.index.relations(alias)), 1)

    def test_alias_never_reads_unindexed_external_or_moved_targets(self):
        outside = self.write(self.root.parent / "outside", self.tensor())
        external_alias = self.root / "external.safetensors"
        self.link(external_alias, outside)
        self.link(self.root / "broken.safetensors", "absent")
        self.index.scan(self.root)
        self.assertFalse(self.index.relations(external_alias))
        self.assertEqual(self.index.enrich()["processed"], 0)
        target = self.write(self.root / "inside", self.tensor())
        alias = self.root / "inside.safetensors"
        self.link(alias, target)
        self.index.scan(self.root)
        alias.unlink()
        self.link(alias, outside)
        with patch("filegnos.core.enrich_file", side_effect=AssertionError("used stale alias")):
            self.assertEqual(self.index.enrich()["stale"], 1)
        self.index.scan(self.root)
        self.assertFalse(self.index.relations(alias))
        self.index.enrich()
        self.assertEqual(self.index.get(target)["category"], "file")

    def test_stale_target_identity_prevents_alias_read(self):
        target = self.write(self.root / "inside", self.tensor())
        self.link(self.root / "inside.safetensors", target)
        self.index.scan(self.root)
        target.write_bytes(b"replaced")
        with patch("filegnos.core.enrich_file", side_effect=AssertionError("used stale target")):
            self.assertEqual(self.index.enrich()["stale"], 1)

    def test_intermediate_symlink_and_parent_do_not_alias_an_unrelated_file(self):
        target = self.write(self.root / "inside", self.tensor())
        elsewhere = self.root.parent / "other" / "folder"
        elsewhere.mkdir(parents=True)
        self.link(self.root / "hop", elsewhere)
        alias = self.root / "misleading.safetensors"
        self.link(alias, os.path.join("hop", "..", "inside"))
        self.index.scan(self.root)
        self.assertFalse(self.index.relations(alias))
        self.index.enrich()
        self.assertEqual(self.index.get(target)["category"], "file")


if __name__ == "__main__":
    unittest.main()
