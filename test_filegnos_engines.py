"""Inference components are checkpoint context, never a compatibility test."""

import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.core import canonical


class EngineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base / "root"
        self.index = Index(base / "index.sqlite")
        self.addCleanup(self.index.close)

    def write(self, name, data=b"\x7fELF\x02\x01\x01\x00"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_installations_and_libraries_remain_distinct_from_programs(self):
        ollama = self.write("usr/bin/ollama")
        backend = self.write("usr/lib/ollama/cuda/libbackend.so.12.2")
        unrelated = self.write("usr/lib/ollama/helper")
        generic = self.write("usr/lib/libbackend.so")
        server = self.write("llama.cpp/build/bin/llama-server")
        self.write("other/build/bin/llama-server")
        library = self.write("llama.cpp/build/bin/libggml.so.0")
        self.index.scan(self.root)
        self.index.enrich()
        with patch("os.lstat", side_effect=AssertionError("query read the filesystem")):
            for program, component, directory, engine in (
                (ollama, backend, self.root / "usr/lib/ollama", "ollama"),
                (server, library, self.root / "llama.cpp/build", "llama.cpp"),
            ):
                executable = self.index.get(program)["engine_context"]
                installation = self.index.get(directory)["engine_context"]
                lib = self.index.get(component)
                self.assertEqual(lib["category"], "program")
                self.assertEqual(executable["role"], "executable")
                self.assertEqual(installation["role"], "installation")
                self.assertEqual(lib["engine_context"]["role"], "library")
                for context in (executable, installation, lib["engine_context"]):
                    self.assertEqual(context["engine"], engine)
                    self.assertEqual(context["installation"], canonical(program.parent.parent))
                    self.assertEqual(context["executables"], [canonical(program)])
                    self.assertEqual(context["runtime_compatibility"], "unknown")
                    self.assertTrue(context["evidence"])
            for item in (generic, unrelated, self.root / "usr"):
                self.assertNotIn("engine_context", self.index.get(item))
            found = self.index.search("libggml.so")[0]
            self.assertEqual(found["engine_context"], self.index.get(library)["engine_context"])

    def test_manifest_links_weights_to_store_without_assuming_runtime(self):
        data = b"GGUF" + struct.pack("<IQQ", 3, 10, 0)
        program = self.write("ollama/bin/ollama")
        store = self.root / "ollama/models"
        model = self.write("ollama/models/blobs/sha256-" + "a" * 64, data)
        other = self.write("elsewhere/blobs/sha256-" + "a" * 64, data)
        config = self.write("ollama/models/blobs/sha256-" + "b" * 64, b"{}")
        doc = {"config": {"digest": "sha256:" + "b" * 64},
               "layers": [{"mediaType": "application/vnd.ollama.image.model",
                           "digest": "sha256:" + "a" * 64}]}
        manifest = self.write("ollama/models/manifests/registry.example/team/pkg/tag",
                              json.dumps(doc).encode())
        self.index.scan(self.root)
        self.index.enrich()
        blob = self.index.get(model)["engine_context"]
        self.assertEqual(blob["role"], "weights_candidate")
        self.assertEqual(blob["engine"], "ollama")
        self.assertEqual(blob["store"], canonical(store))
        self.assertEqual(blob["executables"], [canonical(program)])
        self.assertEqual(blob["manifest_references"], [
            {"source": canonical(manifest), "role": "model", "digest": "sha256:" + "a" * 64}])
        self.assertEqual(blob["runtime_compatibility"], "unknown")
        self.assertEqual(self.index.get(manifest)["engine_context"]["role"], "manifest")
        self.assertEqual(self.index.get(config)["engine_context"]["role"], "layer")
        self.assertIsNone(self.index.get(other)["engine_context"]["engine"])
        manifest.unlink()
        self.index.scan(self.root, paths=[manifest])
        self.assertIsNone(self.index.get(model)["engine_context"]["engine"])

    def test_many_references_are_bounded_and_do_not_override_zero_tensors(self):
        data = b"GGUF" + struct.pack("<IQQ", 3, 0, 0)
        model = self.write("models/blobs/sha256-" + "a" * 64, data)
        doc = {"layers": [{"mediaType": "application/vnd.ollama.image.model",
                           "digest": "sha256:" + "a" * 64}]}
        for suffix in range(10):
            self.write(f"models/manifests/registry.example/team/pkg/tag{suffix}",
                       json.dumps(doc).encode())
        self.index.scan(self.root)
        self.index.enrich()
        context = self.index.get(model)["engine_context"]
        self.assertEqual(context["role"], "layer")
        self.assertIsNone(context["installation"])
        self.assertEqual(context["executables"], [])
        self.assertTrue(context["references_truncated"])
        self.assertEqual(len(context["manifest_references"]), 8)
