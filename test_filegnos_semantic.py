import json
import os
from pathlib import Path
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from filegnos.semantic import enrich_file, quick_classify


class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def write(self, name, content):
        path = self.root / name
        path.write_bytes(content if isinstance(content, (bytes, bytearray)) else content.encode())
        return str(path)

    def test_repository_is_context_and_git_file_is_marker(self):
        repository = quick_classify("work", "directory", stat.S_IFDIR, 0, {".git", "photo.jpg"})
        self.assertEqual(repository["category"], "repository")
        self.assertEqual(quick_classify("work/photo.jpg", "file", stat.S_IFREG, 50)["category"], "image")

    def test_size_and_safetensors_do_not_prove_model_or_mlx(self):
        self.assertEqual(quick_classify("data.bin", "file", stat.S_IFREG, 10**12)["category"], "file")
        label = quick_classify("model.safetensors", "file", stat.S_IFREG, 100)
        self.assertEqual(label["category"], "model_candidate")
        self.assertEqual(label["format"], "safetensors")
        self.assertNotIn("mlx", str(label))

    def test_python_symbols_imports_without_execution_or_body(self):
        path = self.write("work.py", "import requests\nfrom .local import value\nclass Runner:\n    async def run(self):\n        return 'private body'\nraise RuntimeError('must never run')\n")
        result = enrich_file(path)
        self.assertEqual(result["status"], "ready")
        self.assertEqual({s["name"] for s in result["symbols"]}, {"Runner", "run"})
        self.assertEqual({r["target"] for r in result["relations"]}, {"python:requests", "python:.local"})
        self.assertNotIn("private body", str(result))

    def test_oversized_source_is_skipped_without_read(self):
        result = enrich_file(self.write("huge.py", "x = 0\n" * 500), 64)
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["bytes_read"], 0)
        self.assertEqual(result["symbols"], [])

    def test_syntax_error_does_not_store_source(self):
        result = enrich_file(self.write("broken.py", "secret phrase !!!"))
        self.assertEqual(result["status"], "error")
        self.assertNotIn("secret phrase", str(result))

    def test_credentials_not_read(self):
        for name in (".env", ".env.production", "credentials.json", "private.pem"):
            result = enrich_file(self.write(name, "private secret"))
            self.assertEqual(result["status"], "skipped")
            self.assertEqual(result["bytes_read"], 0)

    def test_manifests_report_dependencies(self):
        pyproject = self.write("pyproject.toml", '[project]\nname="sample"\ndependencies=["Requests>=2", "Foo_Bar[extra]; python_version > \'3.11\'"]\n')
        result = enrich_file(pyproject)
        self.assertEqual({r["target"] for r in result["relations"]}, {"pypi:requests", "pypi:foo-bar"})
        package = self.write("package.json", json.dumps({"name": "demo", "devDependencies": {"typescript": "*"}}))
        self.assertEqual(enrich_file(package)["relations"][0]["target"], "npm:typescript")

    def test_generic_model_config_is_not_mlx(self):
        path = self.write("config.json", json.dumps({"model_type": "llama", "quantization": {"bits": 4}}))
        result = enrich_file(path)
        self.assertEqual(result["category"], "model_configuration")
        self.assertEqual(result["metadata"]["architecture"], "llama")
        self.assertNotIn("framework_claim", result["metadata"])
        self.write("config.json", json.dumps({"model_type": "llama", "framework": "mlx"}))
        self.assertEqual(enrich_file(path)["metadata"]["framework_claim"], "mlx")

    def test_explicit_mlx_declaration_preserves_the_safetensors_format(self):
        for key in ("framework", "format"):
            with self.subTest(key=key):
                header = json.dumps({"__metadata__": {key: "mlx", "unused": "private"},
                                     "w": {"dtype": "U8", "shape": [1], "data_offsets": [0, 1]}}).encode()
                path = self.write("part.safetensors", struct.pack("<Q", len(header)) + header + b"x")
                result = enrich_file(path)
                self.assertEqual(result["format"], "safetensors")
                self.assertEqual(result["metadata"]["framework_claim"], "mlx")
                self.assertIn("header:explicit_mlx_claim:not_runtime_verified", result["evidence"])
                self.assertEqual(result["bytes_read"], 8 + len(header))
                self.assertNotIn("private", str(result))
        # MATLAB also uses this suffix for its binary live scripts.
        self.assertNotIn(quick_classify("notes.mlx", "file", stat.S_IFREG, 1024)["category"],
                         {"model", "model_candidate"})

    def test_gguf_only_reads_header_and_metadata(self):
        key, value = b"general.architecture", b"llama"
        header = b"GGUF" + struct.pack("<IQQ", 3, 1, 1)
        header += struct.pack("<Q", len(key)) + key + struct.pack("<IQ", 8, len(value)) + value
        result = enrich_file(self.write("weights.gguf", header + b"tensor" * 1000))
        self.assertEqual(result["category"], "model")
        self.assertEqual(result["metadata"]["architecture"], "llama")
        self.assertEqual(result["bytes_read"], len(header))
        self.assertFalse(result["metadata"]["tensors_read"])

    def test_safetensors_only_reads_json_header(self):
        metadata = {"weight": {"dtype": "F32", "shape": [2], "data_offsets": [0, 8]}}
        header = json.dumps(metadata).encode()
        result = enrich_file(self.write("weights.safetensors", struct.pack("<Q", len(header)) + header + b"12345678"))
        self.assertEqual(result["format"], "safetensors")
        self.assertEqual(result["bytes_read"], 8 + len(header))
        self.assertNotIn("mlx", str(result))

    def test_safetensors_header_budget_is_strict(self):
        path = self.write("weights.safetensors", struct.pack("<Q", 1000) + b" " * 1000)
        result = enrich_file(path, 64)
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["bytes_read"], 8)

    def test_invalid_safetensors_is_not_promoted(self):
        path = self.write("weights.safetensors", struct.pack("<Q", 2) + b"[]")
        result = enrich_file(path)
        self.assertEqual(result["status"], "error")
        self.assertNotIn("category", result)

    def test_symlink_is_not_followed(self):
        target = self.write("target.py", "class Hidden: pass")
        link = self.root / "linked.py"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unavailable")
        result = enrich_file(str(link))
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["bytes_read"], 0)

    def test_changes_during_read_discard_facts(self):
        path = self.write("changing.py", "class Old: pass\n")
        original_read = os.read

        def mutate(fd, size):
            data = original_read(fd, size)
            Path(path).write_text("class Changed: pass\n")
            return data

        with patch("filegnos.semantic.os.read", side_effect=mutate):
            result = enrich_file(path)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["symbols"], [])

    def test_reparse_point_is_rejected_before_open(self):
        path = self.write("reparse.py", "class Hidden: pass")
        info = SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
        with patch("filegnos.semantic.Path.lstat", return_value=info), patch("filegnos.semantic.os.open") as opened:
            result = enrich_file(path)
        self.assertEqual(result["status"], "skipped")
        opened.assert_not_called()

    def test_replacement_before_open_discards_facts(self):
        path = self.write("replaced.py", "import json\nclass Old: pass\n")
        replacement = self.write("replacement.py", "import os\nclass New: pass\n")
        original_open = os.open

        def replace_then_open(name, flags, *args, **kwargs):
            os.replace(replacement, path)
            return original_open(name, flags, *args, **kwargs)

        with patch("filegnos.semantic.os.open", side_effect=replace_then_open):
            result = enrich_file(path)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["bytes_read"], 0)
        self.assertEqual(result["symbols"], [])
        self.assertEqual(result["relations"], [])

    def test_known_engine_remains_only_a_candidate(self):
        result = enrich_file(self.write("ollama", b"\x7fELF\x02\x01\x01\x00"))
        self.assertEqual(result["category"], "inference_engine_candidate")
        self.assertEqual(result["format"], "elf")
        self.assertIn("filename:known_engine_name:not_runtime_verified", result["evidence"])

    def test_symbol_and_relation_output_is_bounded(self):
        result = enrich_file(self.write("many.py", "\n".join("def f%d(): pass\nimport m%d" % (i, i) for i in range(600))))
        self.assertEqual(len(result["symbols"]), 512)
        self.assertEqual(len(result["relations"]), 512)
        self.assertTrue(result["metadata"]["truncated"])

    def test_pe_signature_is_checked(self):
        raw = bytearray(132)
        raw[:2] = b"MZ"
        raw[60:64] = struct.pack("<I", 128)
        raw[128:] = b"PE\0\0"
        result = enrich_file(self.write("tool.exe", raw))
        self.assertEqual(result["format"], "pe")
        self.assertEqual(result["bytes_read"], 16)

    def test_budget_argument_validation(self):
        for value in (0, 7, True, 2**30):
            with self.assertRaises(ValueError):
                enrich_file("missing", value)


if __name__ == "__main__":
    unittest.main()
