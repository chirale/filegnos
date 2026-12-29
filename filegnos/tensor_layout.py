"""Bounded model header inspection. No tensor bytes are needed to check ranges."""

import json
from math import prod
import struct


MAX_HEADER_BYTES = 32 * 1024 * 1024
_MAX_TENSORS = 100_000
_MAX_INT = (1 << 63) - 1

# GGUF general.file_type describes the whole file (llama_ftype in llama.h).
# It is a different numbering scheme from the type of an individual tensor.
_FILE_TYPES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 7: "Q8_0", 8: "Q5_0", 9: "Q5_1",
    10: "Q2_K", 11: "Q3_K_S", 12: "Q3_K_M", 13: "Q3_K_L", 14: "Q4_K_S", 15: "Q4_K_M",
    16: "Q5_K_S", 17: "Q5_K_M", 18: "Q6_K", 19: "IQ2_XXS", 20: "IQ2_XS", 21: "Q2_K_S",
    22: "IQ3_XS", 23: "IQ3_XXS", 24: "IQ1_S", 25: "IQ4_NL", 26: "IQ3_S", 27: "IQ3_M",
    28: "IQ2_S", 29: "IQ2_M", 30: "IQ4_XS", 31: "IQ1_M", 32: "BF16",
    36: "TQ1_0", 37: "TQ2_0", 38: "MXFP4_MOE", 39: "NVFP4", 40: "Q1_0", 41: "Q2_0",
    42: "F8_E4M3",
}
# ggml_type -> elements per block, encoded bytes per block (including scales).
# Do not infer the final tensor's length from the remaining file size.
_GGML_BLOCKS = {
    0: (1, 4), 1: (1, 2), 2: (32, 18), 3: (32, 20), 6: (32, 22), 7: (32, 24),
    8: (32, 34), 9: (32, 36), 10: (256, 84), 11: (256, 110), 12: (256, 144),
    13: (256, 176), 14: (256, 210), 15: (256, 292), 16: (256, 66), 17: (256, 74),
    18: (256, 98), 19: (256, 50), 20: (32, 18), 21: (256, 110), 22: (256, 82),
    23: (256, 136), 24: (1, 1), 25: (1, 2), 26: (1, 4), 27: (1, 8), 28: (1, 8),
    29: (256, 56), 30: (1, 2), 34: (256, 54), 35: (256, 66), 39: (32, 17),
    40: (64, 36), 41: (128, 18), 42: (64, 18),
}
_SCALAR_BYTES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
_STRING_FIELDS = {"general.architecture": "architecture", "general.name": "model_name",
                  "general.basename": "basename", "general.finetune": "finetune",
                  "general.size_label": "size_label"}
_SAFE_BYTES = {
    "BOOL": 1, "U8": 1, "I8": 1, "F8_E4M3": 1, "F8_E5M2": 1, "F8_E8M0": 1,
    "I16": 2, "U16": 2, "F16": 2, "BF16": 2, "I32": 4, "U32": 4, "F32": 4,
    "I64": 8, "U64": 8, "F64": 8, "C64": 8,
}


def quantization_name(code):
    return _FILE_TYPES.get(code) if type(code) is int else None


class _Unsupported(ValueError):
    pass


class _Header:
    def __init__(self, stream, size):
        self.stream, self.size, self.pos = stream, size, 0

    def take(self, n):
        if self.pos + n > MAX_HEADER_BYTES:
            raise _Unsupported("header_budget_exceeded")
        if self.pos + n > self.size:
            raise EOFError
        data = self.stream.read(n)
        self.pos += len(data)
        if len(data) != n:
            raise EOFError
        return data

    def u32(self):
        return struct.unpack("<I", self.take(4))[0]

    def u64(self):
        return struct.unpack("<Q", self.take(8))[0]

    def string(self):
        return self.take(self.u64())


def _gguf_metadata(reader, meta):
    fields = reader.u64()
    if fields > 4096:
        raise _Unsupported("metadata_count_limit")
    alignment = 32
    seen = set()
    for _ in range(fields):
        key = reader.string().decode("utf-8")
        if not key or key in seen:
            raise ValueError("invalid_metadata_key")
        seen.add(key)
        kind = reader.u32()
        if key == "general.alignment":
            if kind != 4:
                raise ValueError("invalid_alignment")
            alignment = reader.u32()
            if not alignment or alignment & (alignment - 1):
                raise ValueError("invalid_alignment")
        elif key == "general.file_type" and kind == 4:
            code = reader.u32()
            meta.update(quantization_code=code, quantization=quantization_name(code))
        elif kind in _SCALAR_BYTES:
            reader.take(_SCALAR_BYTES[kind])
        elif kind == 8:
            value = reader.string()
            if key in _STRING_FIELDS and len(value) <= 1024:
                meta[_STRING_FIELDS[key]] = value.decode("utf-8")[:256]
        elif kind == 9:
            subtype, count = reader.u32(), reader.u64()
            if subtype in _SCALAR_BYTES:
                reader.take(count * _SCALAR_BYTES[subtype])
            elif subtype == 8:
                if count > 1_000_000:
                    raise _Unsupported("metadata_array_limit")
                for _ in range(count):
                    reader.string()
            else:
                raise _Unsupported("unsupported_array_type")
        else:
            raise _Unsupported("unsupported_metadata_type")
    return alignment


def _gguf(reader, meta):
    if reader.take(4) != b"GGUF":
        raise ValueError("invalid_magic")
    if reader.u32() not in (2, 3):
        raise _Unsupported("unsupported_gguf_version")
    count = meta["tensor_count"] = reader.u64()
    if count > _MAX_TENSORS:
        raise _Unsupported("tensor_count_limit")
    alignment = _gguf_metadata(reader, meta)
    tensors = []
    names = set()
    for _ in range(count):
        name = reader.string().decode("utf-8")
        if not name or "\0" in name or name in names:
            raise ValueError("invalid_tensor_name")
        names.add(name)
        rank = reader.u32()
        if rank > 4:
            raise ValueError("invalid_tensor_rank")
        shape = tuple(reader.u64() for _ in range(rank))
        kind, offset = reader.u32(), reader.u64()
        if kind not in _GGML_BLOCKS:
            raise _Unsupported("unsupported_tensor_type")
        block, width = _GGML_BLOCKS[kind]
        elements = prod(shape)
        if ((shape[0] if shape else 1) % block or any(n > _MAX_INT for n in shape)
                or elements > _MAX_INT):
            raise ValueError("invalid_tensor_shape")
        length = elements // block * width
        tensors.append((name, f"ggml:{kind}", shape, offset, length))
    return tensors, alignment


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate_key")
    return result


def declares_mlx(fields):
    """Only explicit declarations count, independent of the quantization scheme."""
    claim = fields.get("framework") or fields.get("format")
    return isinstance(claim, str) and claim.casefold() == "mlx"


def _safetensors(reader, meta):
    header = json.loads(reader.take(reader.u64()).decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(header, dict):
        raise ValueError("invalid_header")
    properties = header.pop("__metadata__", {})
    if not isinstance(properties, dict) or not all(isinstance(v, str) for v in properties.values()):
        raise ValueError("invalid_metadata")
    for key, value in properties.items():
        key.encode("utf-8")
        value.encode("utf-8")
    for key, field in (("modelspec.architecture", "architecture"), ("modelspec.title", "model_name")):
        if key in properties:
            meta[field] = properties[key][:256]
    if declares_mlx(properties):
        meta["framework_claim"] = "mlx"
    meta["tensor_count"] = len(header)
    if len(header) > _MAX_TENSORS:
        raise _Unsupported("tensor_count_limit")
    tensors = []
    for name, entry in header.items():
        name.encode("utf-8")  # Reject unpaired surrogates in escaped JSON strings.
        if not isinstance(entry, dict):
            raise ValueError("invalid_tensor_descriptor")
        shape, dtype, offsets = entry.get("shape"), entry.get("dtype"), entry.get("data_offsets")
        if (not isinstance(shape, list) or len(shape) > 64
                or not all(type(n) is int and 0 <= n <= _MAX_INT for n in shape)
                or not isinstance(dtype, str) or not isinstance(offsets, list) or len(offsets) != 2
                or not all(type(n) is int and 0 <= n <= _MAX_INT for n in offsets)):
            raise ValueError("invalid_tensor_descriptor")
        if dtype not in _SAFE_BYTES:
            raise _Unsupported("unsupported_tensor_type")
        start, end = offsets
        if end - start != prod(shape) * _SAFE_BYTES[dtype]:
            raise ValueError("tensor_length_mismatch")
        tensors.append((name, dtype, tuple(shape), start, end - start))
    return tensors, 1


def read_layout(stream, format, size):
    """Return layout evidence and validated (name, dtype, shape, absolute start, length) tuples.

    The caller owns the stream and identity checks. Offsets in both formats are
    relative to the data section. GGUF padding is not tensor content.
    """
    meta = {}
    reader = _Header(stream, size)
    try:
        if format == "gguf":
            tensors, alignment = _gguf(reader, meta)
        elif format == "safetensors":
            tensors, alignment = _safetensors(reader, meta)
        else:
            raise _Unsupported("unsupported_format")
        base = (reader.pos + alignment - 1) // alignment * alignment if tensors else reader.pos
        tensors.sort(key=lambda t: (t[3], t[4]))
        end = base
        for i, (name, dtype, shape, offset, length) in enumerate(tensors):
            start = base + offset
            if start + length > _MAX_INT or offset % alignment or start < end:
                raise ValueError("invalid_tensor_range")
            # Only alignment padding may separate tensors. An impossible
            # offset is a damaged descriptor, not evidence of a short download.
            if start != (end + alignment - 1) // alignment * alignment:
                raise ValueError("gap_in_tensor_data")
            tensors[i] = (name, dtype, shape, start, length)
            end = start + length
        meta.update(data_offset=base, expected_min_bytes=end,
                    tensors_beyond_eof=sum(t[3] >= size and t[4] > 0 for t in tensors),
                    tensors_out_of_bounds=sum(t[3] + t[4] > size for t in tensors))
        if end > size:
            meta.update(layout_status="incomplete", reason="tensor_data_past_eof")
        elif format == "safetensors" and end != size:
            raise ValueError("unreferenced_data")
        else:
            meta.update(layout_status="checked", reason=None, trailing_bytes=size - end,
                        tensor_bytes=sum(t[4] for t in tensors))
    except _Unsupported as exc:
        meta.update(layout_status="unsupported", reason=str(exc))
    except EOFError:
        meta.update(layout_status="incomplete", reason="truncated_header")
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        meta.update(layout_status="invalid", reason="malformed_header")
    except ValueError as exc:
        meta.update(layout_status="invalid", reason=str(exc))
    meta["header_bytes"] = reader.pos
    return meta, tensors if meta["layout_status"] == "checked" else []
