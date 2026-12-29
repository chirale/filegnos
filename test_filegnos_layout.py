"""Binary fixtures for explicit, header-only tensor range verification."""

from io import BytesIO
import json
import struct
import unittest

from filegnos.tensor_layout import MAX_HEADER_BYTES, quantization_name, read_layout


def string(value):
    return struct.pack("<Q", len(value)) + value


def descriptor(name, shape, kind=0, offset=0):
    dimensions = b"".join(struct.pack("<Q", n) for n in shape)
    return (string(name.encode()) + struct.pack("<I", len(shape)) + dimensions
            + struct.pack("<IQ", kind, offset))


def gguf(tensors, fields=(), alignment=32):
    fields = [*fields, string(b"general.alignment") + struct.pack("<II", 4, alignment)]
    header = (b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(fields))
              + b"".join(fields) + b"".join(tensors))
    return header + bytes(-len(header) % alignment) if tensors and alignment else header


def safetensors(header):
    return string(json.dumps(header).encode())


class LayoutTests(unittest.TestCase):
    def inspect(self, data, fmt="gguf", status="checked", *, size=None):
        stream = BytesIO(data)
        meta, tensors = read_layout(stream, fmt, len(data) if size is None else size)
        self.assertEqual(meta["layout_status"], status, meta)
        self.assertEqual(stream.tell(), meta["header_bytes"])
        self.assertLessEqual(stream.tell(), MAX_HEADER_BYTES)
        if status != "checked":
            self.assertTrue(meta["reason"])
            self.assertEqual(tensors, [])
        return meta, tensors

    def test_realistic_gguf_arrays_alignment_and_quantized_size(self):
        fields = [
            string(b"tokenizer.ggml.scores") + struct.pack("<IIQ", 9, 6, 100001) + bytes(400004),
            string(b"general.file_type") + struct.pack("<II", 4, 15),
            string(b"general.architecture") + struct.pack("<I", 8) + string(b"example"),
            string(b"general.name") + struct.pack("<I", 8) + string(b"Atlas"),
        ]
        header = gguf([descriptor("b", (256, 2), 12, 64), descriptor("a", (1,))], fields, 64)
        base = len(header)
        meta, tensors = self.inspect(header, size=base + 64 + 288)
        self.assertEqual(meta["data_offset"], base)
        self.assertEqual(meta["quantization_code"], 15)
        self.assertEqual(meta["quantization"], "Q4_K_M")
        self.assertEqual(meta["architecture"], "example")
        self.assertEqual(meta["model_name"], "Atlas")
        self.assertEqual(tensors, [("a", "ggml:0", (1,), base, 4),
                                   ("b", "ggml:12", (256, 2), base + 64, 288)])
        self.assertEqual(quantization_name(26), "IQ3_S")
        self.assertIsNone(quantization_name(999))

    def test_padding_and_trailing_content_are_not_tensor_bytes(self):
        header = gguf([descriptor("a", (1,)), descriptor("b", (2,), offset=32)])
        meta, _ = self.inspect(header, size=len(header) + 32 + 8 + 188)
        self.assertEqual(meta["tensor_bytes"], 12)
        self.assertEqual(meta["trailing_bytes"], 188)

    def test_truncation_inside_last_tensor_and_before_its_start(self):
        header = gguf([descriptor("a", (16,)), descriptor("b", (256,), 21, 64)])
        expected = len(header) + 64 + 110
        for size, starts, ends in [(expected - 1, 0, 1), (len(header) + 16, 1, 2)]:
            with self.subTest(size=size):
                meta, _ = self.inspect(header, status="incomplete", size=size)
                self.assertEqual(meta["expected_min_bytes"], expected)
                self.assertEqual(meta["tensors_beyond_eof"], starts)
                self.assertEqual(meta["tensors_out_of_bounds"], ends)

    def test_declared_but_missing_table_is_not_a_vocabulary(self):
        meta, _ = self.inspect(b"GGUF" + struct.pack("<IQQ", 3, 1, 0), status="incomplete")
        self.assertEqual(meta["reason"], "truncated_header")
        tokens = string(b"tokenizer.ggml.tokens") + struct.pack("<IIQ", 9, 8, 1) + string(b"hey")
        meta, tensors = self.inspect(gguf([], [tokens]))
        self.assertEqual(meta["tensor_count"], 0)
        self.assertEqual(tensors, [])

    def test_damaged_and_unsupported_gguf_tables(self):
        a = descriptor("a", (16,))
        for header in [gguf([a, descriptor("a", (1,), offset=64)]),
                       gguf([a, descriptor("b", (1,), offset=32)]),
                       gguf([descriptor("b", (1,), offset=1)]),
                       gguf([descriptor("b", (1,), offset=2048)]),
                       gguf([descriptor("b", (1 << 60, 8), 10)]),
                       gguf([descriptor("b", (128, 2), 12)]),
                       gguf([a], alignment=9)]:
            with self.subTest(header=header):
                self.inspect(header, status="invalid", size=1024)
        self.inspect(gguf([descriptor("b", (128,), 999)]), status="unsupported", size=1024)

    def test_budget_is_checked_before_requesting_the_header(self):
        length = struct.pack("<Q", MAX_HEADER_BYTES)
        for fmt, data in [("safetensors", length),
                          ("gguf", b"GGUF" + struct.pack("<IQQ", 3, 1, 0) + length)]:
            meta, _ = self.inspect(data, fmt, "unsupported", size=MAX_HEADER_BYTES * 2)
            self.assertEqual(meta["reason"], "header_budget_exceeded")

    def test_safetensors_scalar_empty_tensor_and_truncated_body(self):
        header = safetensors({
            "__metadata__": {"modelspec.title": "Some model"},
            "last": {"shape": [2], "dtype": "F16", "data_offsets": [1, 5]},
            "first": {"shape": [], "dtype": "U8", "data_offsets": [0, 1]},
            "empty": {"shape": [0], "dtype": "F32", "data_offsets": [1, 1]},
        })
        base = len(header)
        meta, tensors = self.inspect(header, "safetensors", size=base + 5)
        self.assertEqual(meta["model_name"], "Some model")
        self.assertEqual(tensors, [("first", "U8", (), base, 1), ("empty", "F32", (0,), base + 1, 0),
                                   ("last", "F16", (2,), base + 1, 4)])
        meta, _ = self.inspect(header, "safetensors", "incomplete", size=base + 4)
        self.assertEqual(meta["expected_min_bytes"], base + 5)
        self.inspect(header, "safetensors", "invalid", size=base + 6)

    def test_safetensors_invalid_entries_never_return_partial_results(self):
        a = {"shape": [1], "dtype": "U8", "data_offsets": [0, 1]}
        for bad in [{"shape": [True]}, {"data_offsets": [1, 3]}, {"data_offsets": [2, 3]},
                    {"data_offsets": [0, 1]}, {"data_offsets": [False, 1]}]:
            data = safetensors({"a": a, "b": {**a, **bad}})
            self.inspect(data + bytes(3), "safetensors", "invalid")
        self.inspect(string(b'{"x": {}, "x": {}}'), "safetensors", "invalid")
        self.inspect(string(b"{"), "safetensors", "invalid")
        self.inspect(safetensors({"__metadata__": {"modelspec.title": "\ud800"}}), "safetensors", "invalid")
        self.inspect(safetensors({"a": {**a, "dtype": "?"}}), "safetensors", "unsupported")
        self.inspect(safetensors({"a": a})[:-1], "safetensors", "incomplete")


if __name__ == "__main__":
    unittest.main()
