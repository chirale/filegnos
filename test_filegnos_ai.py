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
from filegnos.ai import MAX_ALIAS_HOPS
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
    def link(alias, target, *, directory=False):
        alias.parent.mkdir(parents=True, exist_ok=True)
        try:
            alias.symlink_to(target, target_is_directory=directory)
        except (NotImplementedError, OSError):
            raise unittest.SkipTest("symlink creation unavailable")

    @staticmethod
    def tensor():
        header = json.dumps({"t": dict(dtype="F32", shape=[1], data_offsets=[0, 4])}).encode()
        return struct.pack("<Q", len(header)) + header + b"1234"

    def assert_alias(self, alias, target):
        refs = [(r["source"], r["target"]) for r in self.index.relations(alias)
                if r["relation"] == "safetensors_alias"]
        expected = [(canonical(alias), canonical(target))] if target is not None else []
        self.assertEqual(refs, expected)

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
        self.assert_alias(alias, target)
        self.index.scan(self.root)
        self.assertEqual(self.index.enrich()["processed"], 0)
        self.assertEqual(len(self.index.relations(alias)), 1)

    def test_alias_refresh_waits_for_a_fresh_observation_of_a_stale_blob(self):
        target = self.write(self.root / "blobs" / "data", self.tensor())
        alias = self.root / "snapshots" / "weights.safetensors"
        alias.parent.mkdir()
        self.index.scan(self.root)
        target.unlink()
        self.assertEqual(self.index.enrich()["stale"], 1)

        self.link(alias, target)
        self.index.scan(self.root, paths=[alias])
        self.assertEqual(self.index.get(target)["semantic_status"], "stale")
        self.assert_alias(alias, None)
        self.assertEqual(self.index.enrich(retry=True)["stale"], 0)

        self.write(target, self.tensor())
        self.index.scan(self.root, paths=[target])
        self.assert_alias(alias, target)
        self.assertEqual(self.index.enrich()["ready"], 1)
        self.assertEqual(self.index.get(target)["format"], "safetensors")

    def test_alias_chain_resolves_only_to_final_regular_file_and_reuses_header(self):
        target = self.write(self.root / "blobs" / "1234", self.tensor())
        alias = self.root / "snapshots" / "weights.safetensors"
        first = self.root / "cache" / "current"
        last = self.root / "cache" / "version"
        self.link(alias, os.path.relpath(first, alias.parent))
        self.link(first, last.name)
        self.link(last, os.path.relpath(target, last.parent))
        self.assertEqual(self.index.scan(self.root)["content_reads"], 0)
        self.assert_alias(alias, target)
        with patch("os.readlink", side_effect=AssertionError("query followed the chain")):
            self.assertEqual(self.index.relations(alias)[0]["evidence"]["via"],
                             [canonical(first), canonical(last)])
        result = self.index.enrich()
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["bytes_read"], len(self.tensor()) - 4)
        model = self.index.get(target)
        self.assertEqual(model["format"], "safetensors")
        self.assertEqual(model["details"]["metadata"]["safetensors_alias"], canonical(alias))
        for path in (alias, first, last):
            self.assertEqual(self.index.get(path)["kind"], "symlink")
        self.index.scan(self.root)
        self.assertEqual(self.index.enrich()["processed"], 0)
        self.assert_alias(alias, target)

    def test_chain_depth_is_bounded_even_when_another_alias_reaches_the_same_blob(self):
        target = self.write(self.root / "archive" / "data", self.tensor())
        path = target
        for i in range(MAX_ALIAS_HOPS - 1):
            hop = self.root / f"hop-{i}"
            self.link(hop, path)
            path = hop
        alias = self.root / "weights.SAFETENSORS"
        too_long = self.root / "extra.safetensors"
        self.link(alias, path)
        self.link(too_long, alias)
        self.index.scan(self.root)
        self.assert_alias(alias, target)
        self.assert_alias(too_long, None)
        self.assertEqual(self.index.enrich()["processed"], 1)
        self.assertEqual(self.index.get(target)["format"], "safetensors")

    def test_new_unindexed_intermediate_invalidates_a_pending_hint_before_reading(self):
        target = self.write(self.root / "blobs" / "data", self.tensor())
        alias = self.root / "weights.safetensors"
        hop = self.root / "hop"
        self.link(alias, hop)
        self.link(hop, target)
        self.index.scan(self.root)
        # Same final file, but the live chain is no longer the one we indexed.
        hop.unlink()
        self.link(hop, self.root / "new")
        self.link(self.root / "new", target)
        with patch("filegnos.core.enrich_file", side_effect=AssertionError("unverified alias")):
            self.assertEqual(self.index.enrich()["stale"], 1)
        self.index.scan(self.root)
        self.assertEqual(self.index.enrich()["processed"], 1)
        self.assertEqual(self.index.get(target)["format"], "safetensors")

    def test_targeted_refresh_tracks_intermediate_added_retargeted_and_removed(self):
        first = self.write(self.root / "blobs" / "1234", self.tensor())
        second = self.write(self.root / "blobs" / "5678", self.tensor())
        alias = self.root / "snapshots" / "weights.safetensors"
        hop = self.root / "cache" / "current"
        # Keep the changed parent separate from both the alias and the blobs.
        hop.parent.mkdir()
        self.link(alias, hop)
        self.index.scan(self.root)
        self.assert_alias(alias, None)
        self.index.enrich()
        for target in (first, second):
            self.assertEqual(self.index.get(target)["category"], "file")
        for target in (first, second):
            if target == second:
                hop.unlink()
            self.link(hop, target)
            self.assertEqual(self.index.scan(self.root, paths=[hop])["mode"], "targeted")
            self.assert_alias(alias, target)
            self.assertEqual(self.index.get(target)["semantic_status"], "pending")
            self.assertEqual(self.index.enrich()["processed"], 1)
            self.assertEqual(self.index.get(target)["format"], "safetensors")
        hop.unlink()
        self.index.scan(self.root, paths=[hop])
        self.assert_alias(alias, None)
        self.assertIsNone(self.index.get(hop))
        self.assertEqual(self.index.enrich()["processed"], 0)
        for target in (first, second):
            self.assertEqual(self.index.get(target)["format"], "safetensors")

    def test_alias_chains_ignore_excluded_external_missing_and_cyclic_targets(self):
        hidden = self.write(self.root / "excluded" / "blob", self.tensor())
        external = self.write(self.root.parent / "elsewhere" / "blob", self.tensor())
        loop = self.root / "loop"
        self.link(loop, "again")
        self.link(self.root / "again", loop)
        aliases = []
        for name, target in (("excluded", hidden), ("outside", external),
                             ("missing", self.root / "absent"), ("cycle", loop)):
            alias = self.root / (name + ".safetensors")
            hop = self.root / "cache" / name
            self.link(alias, hop)
            self.link(hop, target)
            aliases.append(alias)
        self.index.scan(self.root, exclude=[hidden.parent])
        for alias in aliases:
            self.assert_alias(alias, None)
        self.assertIsNone(self.index.get(hidden))
        self.assertIsNone(self.index.get(external))
        self.assertEqual(self.index.enrich()["bytes_read"], 0)

    def test_alias_chain_does_not_follow_directory_symlink_ancestors(self):
        target = self.write(self.root / "blobs" / "1234", self.tensor())
        linked_dir = self.root / "linked-directory"
        self.link(linked_dir, target.parent, directory=True)
        self.link(self.root / "hop", linked_dir / target.name)
        alias = self.root / "weights.safetensors"
        self.link(alias, "hop")
        self.index.scan(self.root)
        self.assertIsNone(self.index.get(linked_dir / target.name))
        self.assert_alias(alias, None)
        self.index.enrich()
        self.assertEqual(self.index.get(target)["category"], "file")

    def test_alias_chain_retargeted_during_header_read_discards_evidence(self):
        target = self.write(self.root / "blobs" / "1234", self.tensor())
        outside = self.write(self.root.parent / "outside", self.tensor())
        hop = self.root / "cache" / "current"
        alias = self.root / "snapshots" / "weights.safetensors"
        self.link(alias, hop)
        self.link(hop, target)
        self.index.scan(self.root)
        self.assert_alias(alias, target)
        original_read = os.read
        changed = False

        def retarget(fd, size):
            nonlocal changed
            data = original_read(fd, size)
            if not changed:
                changed = True
                hop.unlink()
                self.link(hop, outside)
            return data

        with patch("os.read", side_effect=retarget):
            result = self.index.enrich()
        self.assertTrue(changed)
        self.assertEqual(result["stale"], 1)
        self.assertEqual(result["processed"], 0)
        self.assertEqual(self.index.get(target)["details"], {})
        self.index.scan(self.root, paths=[hop])
        self.assert_alias(alias, None)
        self.index.enrich()
        self.assertEqual(self.index.get(target)["category"], "file")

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
