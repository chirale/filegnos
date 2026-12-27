"""Model names, store provenance and incomplete downloads are independent evidence."""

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

    def test_exact_store_links_and_role_specific_config_are_checkpoint_only(self):
        model = self.blob("a", gguf())
        projector = self.blob("c", gguf(architecture="clip", file_type=32))
        copy = self.write("downloads/blobs/" + model.name, gguf())
        data = b'{"model_family":"abc","model_type":"8B","file_type":"Q4_0","extra":"private"}'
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
            self.assertNotIn("private", str(self.index.get(config)))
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
        for name in ("Downloads/m.gguf", "downloads/m.repaired.gguf", ".cache/huggingface/hub/m.gguf",
                     "misc/m.gguf", "misc/m.gguf.part"):
            self.write(name, gguf())
        self.index.scan(self.root)
        self.index.enrich()
        for name, origin in (("Downloads/m.gguf", "download"), ("downloads/m.repaired.gguf", "working_copy"),
                             (".cache/huggingface/hub/m.gguf", "cache"), ("misc/m.gguf", "local"),
                             ("misc/m.gguf.part", "download")):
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
