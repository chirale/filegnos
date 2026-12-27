"""Small binary fixtures for bounded analysis of local model containers."""
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from filegnos.semantic import enrich_file, quick_classify


def string(value):
    return struct.pack("<Q", len(value)) + value


def gguf(tensors, *fields):
    return b"GGUF" + struct.pack("<IQQ", 3, tensors, len(fields)) + b"".join(fields)


class ModelFormatTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_large_array_preserves_fields_before_limit_in_tiny_extensionless_blob(self):
        architecture = string(b"general.architecture") + struct.pack("<I", 8) + string(b"llama")
        array = string(b"tokenizer.ggml.scores") + struct.pack("<IIQ", 9, 6, 100001)
        data = gguf(8, architecture, array)
        result = enrich_file(self.write("models/blobs/sha256-test", data), max_bytes=128)
        self.assertEqual(result["status"], "skipped")
        self.assertIn("limit:metadata_array_budget_exceeded", result["evidence"])
        self.assertEqual(result["format"], "gguf")
        self.assertEqual(result["bytes_read"], len(data))
        metadata = result["metadata"]
        self.assertEqual(metadata["architecture"], "llama")
        self.assertEqual(metadata["role"], "weights_candidate")
        self.assertEqual(metadata["metadata_parsed"], 1)
        self.assertEqual(metadata["parser_status"], "partial")
        self.assertEqual(metadata["download_status"], "unknown")

    def test_vocabulary_without_tensors_and_read_budget(self):
        tokens = string(b"tokenizer.ggml.tokens") + struct.pack("<IIQ", 9, 8, 2)
        data = gguf(0, tokens + string(b"hello") + string(b"world"))
        path = self.write("vocabulary.gguf", data)
        partial = enrich_file(path, max_bytes=len(data) - 1)
        self.assertEqual(partial["status"], "skipped")
        self.assertEqual(partial["metadata"]["parser_status"], "partial")
        self.assertLess(partial["bytes_read"], len(data))
        result = enrich_file(path)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["metadata"]["role"], "vocabulary")
        self.assertEqual(result["metadata"]["parser_status"], "complete")
        self.assertNotIn("hello", str(result))
        empty = enrich_file(self.write("empty.gguf", gguf(0)))
        self.assertEqual(empty["metadata"]["role"], "metadata_only")

    def test_download_marker_and_incomplete_header_are_independent(self):
        result = enrich_file(self.write("weights.gguf.partial", gguf(2)))
        self.assertEqual(result["metadata"]["parser_status"], "complete")
        self.assertEqual(result["metadata"]["download_status"], "incomplete")
        self.assertFalse(result["metadata"]["tensors_read"])
        key = string(b"general.architecture") + struct.pack("<I", 8)
        data = gguf(2, key + string(b"llama")[:-2])
        result = enrich_file(self.write("broken.gguf", data))
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["metadata"]["parser_status"], "partial")
        self.assertEqual(result["metadata"]["download_status"], "unknown")
        self.assertEqual(result["metadata"]["tensor_count"], 2)
        self.assertNotIn("architecture", result["metadata"])
        short = enrich_file(self.write("tiny.partial", b"GGUF"))
        self.assertEqual(short["status"], "error")
        self.assertEqual(short["category"], "model_candidate")
        self.assertEqual(short["metadata"]["download_status"], "incomplete")
        incomplete = enrich_file(self.write("weights.part", gguf(8)[:16]))
        self.assertEqual(incomplete["metadata"]["tensor_count"], 8)
        self.assertNotIn("metadata_count", incomplete["metadata"])

    def test_partial_header_does_not_bypass_identity_checks(self):
        path = self.write("changing.gguf", gguf(2, string(b"oversized" * 100)))
        original_read = os.read

        def mutate(fd, size):
            data = original_read(fd, size)
            if size == 8 and data == struct.pack("<Q", 900):
                path.write_bytes(b"replaced")
            return data

        with patch("filegnos.semantic.os.read", side_effect=mutate):
            result = enrich_file(path, max_bytes=64)
        self.assertEqual(result["status"], "error")
        self.assertNotIn("format", result)
        self.assertEqual(result["metadata"], {})

    def test_alias_hint_never_opens_alias_or_skips_validation(self):
        header = json.dumps({"w": {"dtype": "I8", "data_offsets": [0, 1], "shape": [1]}}).encode()
        target = self.write("blobs/weights", string(header) + b"x")
        alias = self.root / "sample.safetensors"
        self.assertNotIn("category", enrich_file(target))
        result = enrich_file(target, safetensors_alias=str(alias))
        self.assertEqual(result["format"], "safetensors")
        self.assertEqual(result["bytes_read"], 8 + len(header))
        self.assertEqual(result["metadata"]["safetensors_alias"], str(alias))
        target.write_bytes(b"bad")
        result = enrich_file(target, safetensors_alias=str(alias))
        self.assertEqual(result["status"], "error")
        self.assertNotIn("category", result)
        self.assertIn("alias:extension:.safetensors", result["evidence"])
        target.write_bytes(b"\x7fELF\x02\x01\x01\x00")
        result = enrich_file(target, safetensors_alias=str(alias))
        self.assertEqual(result["format"], "elf")
        self.assertEqual(result["category"], "program")

    def test_onnx_test_context_preserves_extension_candidate(self):
        for folder, expected in (("TEST", True), ("tests/models", True), ("contest", False)):
            path = self.write(folder + "/fixture.onnx", b"\0")
            quick = quick_classify(path, "file", 0, 1)
            self.assertEqual("context:test" in quick["evidence"], expected)
            result = enrich_file(path)
            self.assertEqual(result["category"], "model_candidate")
            self.assertEqual(result["format"], "onnx")
            self.assertEqual(result["metadata"]["test_context"], expected)

    def test_pth_is_never_executed_and_binary_remains_a_candidate(self):
        path = self.write("site-packages/project.pth", b"import os; raise Exception('sensitive')\n../src\n")
        self.assertEqual(quick_classify(path, "file", 0, 0)["category"], "file")
        result = enrich_file(path)
        self.assertEqual(result["category"], "configuration")
        self.assertEqual(result["format"], "python-pth")
        self.assertNotIn("sensitive", str(result))
        for prefix in (b"\x80\x04", b"PK\x03\x04"):
            path.write_bytes(prefix + b"x" * 1024)
            result = enrich_file(path, max_bytes=64)
            self.assertEqual(result["category"], "model_candidate")
            self.assertEqual(result["metadata"]["role"], "checkpoint_candidate")
            self.assertEqual(result["bytes_read"], 8)
        path.write_bytes(b"a" * 65)
        result = enrich_file(path, max_bytes=64)
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["bytes_read"], 8)
        self.assertEqual(quick_classify("model.pth", "file", 0, 0)["category"], "model_candidate")


if __name__ == "__main__":
    unittest.main()
