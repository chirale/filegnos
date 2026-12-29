"""Model names, store provenance and incomplete downloads are independent evidence."""

import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.ai import MAX_CONFIG_BYTES
from filegnos.semantic import enrich_file


def string(data):
    return struct.pack("<Q", len(data)) + data


def gguf(count=1, **fields):
    data = struct.pack("<4sIQQ", b"GGUF", 3, count, len(fields))
    for key, value in fields.items():
        data += string(("general." + key).encode())
        if isinstance(value, int):
            data += struct.pack("<II", 4, value)
        else:
            data += struct.pack("<I", 8) + string(value.encode())
    return data


class ModelIdentityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base / "root"
        self.index = Index(base / "index.sqlite")
        self.addCleanup(self.index.close)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def blob(self, digit, data):
        return self.write("models/blobs/sha256-" + digit * 64, data)

    def manifest(self, tag="latest", config="b"):
        doc = {"config": {"digest": "sha256:" + config * 64},
               "layers": [{"mediaType": "application/vnd.ollama.image." + role,
                           "digest": "sha256:" + digit * 64}
                          for digit, role in (("a", "model"), ("c", "projector"), ("d", "template"))]}
        return self.write("models/manifests/registry.example/team/pkg/" + tag, json.dumps(doc).encode())

    def identity(self, path):
        return self.index.get(path)["model_identity"]

    def test_order_by_display_name_digest_and_path_precedes_paging(self):
        copies = {"b.gguf": gguf(name="Atlas", file_type=15), "z.gguf": gguf(name="Atlas", file_type=15),
                  "q.gguf": gguf(name="atlas", file_type=10)}
        for name, data in copies.items():
            self.write(name, data)
        self.write("last.gguf", gguf(name="Alpha"))
        self.write("first.gguf", gguf(name="zulu") + b"\0" * 1024)
        self.write("other/model.onnx", b"x")
        self.write("next.onnx", b"xx")
        self.index.scan(self.root)
        self.index.enrich()
        self.index.verify_models(hash_all=True)
        expected = ["last.gguf", *sorted(copies, key=lambda n: (hashlib.sha256(copies[n]).digest(), n)),
                    "first.gguf"]
        with patch("os.lstat", side_effect=AssertionError("query read filesystem")):
            page = self.index.search(category="model", model_order=True, limit=2, offset=1,
                                     summary=True, dependency=False)
            self.assertEqual(page["summary"]["matches"], 5)
            self.assertEqual([r["name"] for r in page["nodes"]], expected[1:3])
            rows = self.index.search(category="model", model_order=True)
            self.assertEqual([r["name"] for r in rows], expected)
            self.assertEqual(self.index.search(category="model")[0]["name"], "first.gguf")
            rows = self.index.search(category="model_candidate", model_order=True)
            self.assertEqual([r["name"] for r in rows], ["next.onnx", "model.onnx"])
        with self.assertRaises(ValueError):
            self.index.search(model_order=True)

    def test_candidate_names_are_explicit_hints_before_and_after_enrichment(self):
        names = ("sample.onnx", "sample.pt", "sample.pth", "sample.ckpt",
                 "sample.safetensors", "sample.gguf")
        for name in names:
            self.write(name, b"")
        self.index.scan(self.root)
        for phase in ("pending", "processed"):
            if phase == "processed":
                self.index.enrich()
            with self.subTest(phase=phase), patch("os.lstat", side_effect=AssertionError("query read filesystem")):
                nodes = self.index.search(category="model_candidate")
                self.assertEqual({n["name"] for n in nodes}, set(names))
                for node in nodes:
                    identity = node["model_identity"]
                    self.assertEqual(identity, self.identity(node["path"]))
                    self.assertEqual(identity["model_name"], "sample")
                    self.assertEqual(identity["evidence"], ["filename:stem"])
                    self.assertEqual(identity["role"], "unknown")

    def test_snapshot_hint_yields_to_declared_safetensors_identity(self):
        properties = {"modelspec.title": "Test Model", "modelspec.architecture": "vision",
                      "other": "unindexed-header-value"}
        data = string(json.dumps({"__metadata__": properties}).encode())
        model = self.write("models--team--example/snapshots/rev/model.safetensors", data)
        unrelated = self.write("models--team--example/download/model.pt", b"")
        self.index.scan(self.root)
        candidate = self.identity(model)
        self.assertEqual(candidate["model_name"], "team/example")
        self.assertIn("path:huggingface_snapshot", candidate["evidence"])
        self.assertEqual(self.identity(unrelated)["model_name"], "model")
        self.index.enrich()
        result = self.identity(model)
        self.assertEqual((result["model_name"], result["architecture"]), ("Test Model", "vision"))
        self.assertEqual(result["evidence"], ["header:safetensors"])
        self.assertNotIn(properties["other"], str(self.index.get(model)))

    def test_mlx_claim_requires_current_explicit_local_evidence(self):
        def tensor(**properties):
            return string(json.dumps({"__metadata__": properties,
                                      "w": {"dtype": "U8", "shape": [1], "data_offsets": [0, 1]}}).encode()) + b"x"

        model = self.write("bundle/part.safetensors", tensor())
        config = self.write("bundle/config.json", b'{"framework":"mlx"}')
        other = self.write("bundle/other.safetensors", tensor(format="pt"))
        nested = self.write("bundle/sub/model.safetensors", tensor())
        direct = self.write("example/model.safetensors", tensor(format="mlx"))
        generic = self.write("mlx/weights.safetensors", tensor())
        self.write("mlx/config.json", b'{"model_type":"demo","quantization":{"bits":4}}')
        self.index.scan(self.root)
        self.index.enrich()
        config.unlink()
        with patch("os.lstat", side_effect=AssertionError("query read filesystem")):
            identity = self.identity(model)
            self.assertEqual(identity["framework_claim"], "mlx")
            self.assertIn("config:framework_claim:mlx", identity["evidence"])
            self.assertEqual(self.index.search(str(model))[0]["model_identity"], identity)
            self.assertEqual(self.identity(direct)["framework_claim"], "mlx")
            self.assertIn("header:framework_claim:mlx", self.identity(direct)["evidence"])
            for path in (other, nested, generic):
                self.assertNotIn("framework_claim", self.identity(path))
        self.index.scan(self.root, paths=[config])
        self.assertNotIn("framework_claim", self.identity(model))
        self.write("bundle/config.json", b'{"format":"MLX"}')
        self.index.scan(self.root, paths=[config])
        self.assertNotIn("framework_claim", self.identity(model))
        self.index.enrich()
        self.assertEqual(self.identity(model)["framework_claim"], "mlx")

    def test_verify_recovers_mlx_from_old_safetensors_headers_only_when_declared(self):
        def tensor(fmt):
            return string(json.dumps({"__metadata__": {"format": fmt},
                                      "w": {"dtype": "U8", "shape": [1], "data_offsets": [0, 1]}}).encode()) + b"x"

        model = self.write("bundle/model.safetensors", tensor("mlx"))
        other = self.write("other/model.safetensors", tensor("pt"))
        self.index.scan(self.root)
        self.index.enrich()
        # Older checkpoints saved the tensor descriptors but omitted the framework.
        with self.index.db:
            self.index.db.execute("""UPDATE nodes SET details=json_remove(details, '$.metadata.framework_claim')
                                    WHERE category='model'""")
        self.assertNotIn("framework_claim", self.identity(model))
        self.index.verify_models()
        self.assertEqual(self.identity(model)["framework_claim"], "mlx")
        layout = self.index.get(other)["details"]["metadata"]["layout"]
        self.assertNotIn("framework_claim", layout)
        self.assertNotIn("other_framework_declared", layout)
        self.assertNotIn("framework_claim", self.identity(other))

    def test_exact_store_links_and_role_specific_config_are_checkpoint_only(self):
        model = self.blob("a", gguf())
        projector = self.blob("c", gguf(architecture="clip", file_type=32))
        copy = self.write("downloads/blobs/" + model.name, gguf())
        data = b'{"model_family":"abc","model_type":"8B","file_type":"Q4_0","extra":"unindexed-config-value"}'
        config = self.blob("b", data)
        template = self.blob("d", data)
        self.manifest()
        self.manifest("small")
        self.index.scan(self.root)
        self.index.enrich()
        config.unlink()
        with patch("os.lstat", side_effect=AssertionError("query read filesystem")):
            result = self.identity(model)
            self.assertEqual((result["source"], result["role"]), ("installed", "weights"))
            self.assertEqual(result["tags"], ["registry.example/team/pkg:latest", "registry.example/team/pkg:small"])
            self.assertEqual((result["architecture"], result["model_name"]), ("abc", "pkg"))
            self.assertEqual((result["variant"], result["quantization"]), ("8B", "Q4_0"))
            self.assertEqual(result, self.index.search(str(model))[0]["model_identity"])
            self.assertNotIn(json.loads(data)["extra"], str(self.index.get(config)))
            self.assertEqual(self.index.get(template)["details"]["bytes_read"], 8)
            vision = self.identity(projector)
            self.assertEqual((vision["source"], vision["role"]), ("installed", "projector"))
            self.assertEqual((vision["architecture"], vision["quantization"]), ("clip", "BF16"))
            self.assertNotIn("manifest:ollama_config", vision["evidence"])
            self.assertEqual(self.identity(copy)["source"], "download")
            self.assertFalse(self.identity(copy)["tags"])
        self.index.scan(self.root, paths=[config])
        self.assertIsNone(self.identity(model)["quantization"])

    def test_late_manifest_requeues_checked_config_and_invalidation_removes_claims(self):
        model = self.blob("a", gguf())
        config = self.blob("b", b'{"file_type":"Q5_1"}')
        self.index.scan(self.root)
        self.index.enrich()
        self.assertEqual(self.index.get(config)["details"]["bytes_read"], 8)
        self.assertEqual(self.identity(model)["source"], "local")
        manifest = self.manifest()
        self.index.scan(self.root, paths=[manifest])
        self.assertEqual(self.index.enrich()["processed"], 2)
        self.assertEqual(self.identity(model)["quantization"], "Q5_1")
        config.write_bytes(b'{"file_type":"Q4_K_M"}')
        self.index.scan(self.root, paths=[config])
        self.assertIsNone(self.identity(model)["quantization"])
        config.write_bytes(b"changed again")
        self.assertEqual(self.index.enrich()["stale"], 1)
        self.assertIsNone(self.identity(model)["quantization"])
        manifest.unlink()
        self.index.scan(self.root, paths=[manifest])
        self.assertEqual(self.identity(model)["source"], "local")
        self.assertFalse(self.identity(model)["tags"])

    def test_oversized_and_disagreeing_configuration_do_not_invent_identity(self):
        model = self.blob("a", gguf())
        config = self.blob("b", b'{"file_type":"Q4_K_M"}'.ljust(MAX_CONFIG_BYTES + 1))
        self.manifest()
        self.index.scan(self.root)
        self.index.enrich()
        self.assertEqual(self.index.get(config)["details"]["bytes_read"], 8)
        self.assertIsNone(self.identity(model)["quantization"])
        self.blob("b", b'{"file_type":"Q4_K_M","model_family":"abc"}')
        self.blob("e", b'{"file_type":"Q5_0","model_family":"abc"}')
        self.manifest("other", "e")
        self.index.scan(self.root)
        self.index.enrich()
        self.assertIsNone(self.identity(model)["quantization"])
        self.assertEqual(self.identity(model)["architecture"], "abc")

    def test_header_identity_precedes_config_and_metadata_is_not_installed_weights(self):
        model = self.blob("a", gguf(name="Full Name", basename="Short", size_label="12B",
                                    architecture="backend", file_type=15, finetune="Instruct"))
        self.blob("b", b'{"model_family":"wrong","model_type":"3B","file_type":"F16"}')
        metadata = self.blob("c", gguf(0))
        self.manifest()
        self.index.scan(self.root)
        self.index.enrich()
        result = self.identity(model)
        self.assertEqual((result["model_name"], result["architecture"]), ("Full Name", "backend"))
        self.assertEqual((result["variant"], result["quantization"]), ("Instruct", "Q4_K_M"))
        self.assertEqual(self.identity(metadata)["role"], "metadata_only")
        self.assertNotEqual(self.identity(metadata)["source"], "installed")

    def test_path_hints_are_independent_of_completeness(self):
        # Keep both spellings in separate trees on case-insensitive volumes.
        cases = (("Downloads/m.gguf", "download"), ("other/downloads/m.repaired.gguf", "working_copy"),
                 (".cache/huggingface/hub/m.gguf", "cache"), ("misc/m.gguf", "local"),
                 ("misc/m.gguf.part", "download"))
        for name, _ in cases:
            self.write(name, gguf())
        self.index.scan(self.root)
        self.index.enrich()
        for name, origin in cases:
            identity = self.identity(self.root / name)
            self.assertEqual(identity["source"], origin)
            self.assertEqual(identity["download_status"], "incomplete" if name.endswith(".part") else "unknown")

    def test_snapshot_identity_requires_current_unambiguous_links(self):
        header = {"t": {"shape": [1], "data_offsets": [0, 4], "dtype": "F32"}}
        target = self.write(".cache/huggingface/hub/blobs/abc", string(json.dumps(header).encode()) + b"1234")

        def link(repo):
            alias = target.parents[1] / ("models--team--" + repo) / "snapshots" / "rev" / "w.safetensors"
            alias.parent.mkdir(parents=True, exist_ok=True)
            try:
                alias.symlink_to(target)
            except (NotImplementedError, OSError):
                self.skipTest("symlink creation unavailable")
            return alias

        first = link("original")
        self.index.scan(self.root)
        self.index.enrich()
        self.assertEqual(self.identity(target)["model_name"], "team/original")
        second = link("another")
        self.index.scan(self.root)
        self.assertIsNone(self.identity(target)["model_name"])
        first.unlink()
        self.index.scan(self.root, paths=[first])
        self.assertEqual(self.identity(target)["model_name"], "team/another")
        second.unlink()
        self.index.scan(self.root, paths=[second])
        self.assertIsNone(self.identity(target)["model_name"])

    def test_safetensors_past_eof_only_with_consistent_descriptors(self):
        def tensor(shape, start=0, end=8):
            header = {"t": {"shape": shape, "data_offsets": [start, end], "dtype": "F32"}}
            return string(json.dumps(header).encode())

        header = tensor([2])
        model = self.write("model.safetensors", header + b"1234")
        self.index.scan(self.root)
        self.index.enrich()
        self.assertEqual(self.identity(model)["download_status"], "incomplete")
        self.assertEqual(self.identity(model)["source"], "local")
        self.assertEqual(self.index.get(model)["details"]["bytes_read"], len(header))
        for malformed in (tensor([-2]), tensor([1]), tensor([2], 4, 12), tensor([2], 8, 0), string(b"{")):
            result = enrich_file(self.write("bad.safetensors", malformed))
            self.assertEqual(result["status"], "error")
            self.assertNotIn("category", result)
