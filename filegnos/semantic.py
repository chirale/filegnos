"""Bounded, offline evidence extractors for the filesystem index.

Labels are observations, not proofs that a file is safe, executable, compatible
with an engine, or a complete model. No inspected module or executable is run.
Only Python has symbol extraction in this prototype.
"""

from __future__ import annotations

import ast
import io
import json
import mimetypes
import os
from pathlib import Path
import re
import stat
import struct
import tokenize
import tomllib


VERSION = 1
MAX_ITEMS = 512
MAX_PARSE_BYTES = 1024 * 1024
_SOURCE = {
    ".py": "python", ".pyi": "python", ".js": "javascript", ".jsx": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".rs": "rust", ".go": "go",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".java": "java",
    ".cs": "csharp", ".rb": "ruby", ".swift": "swift", ".sh": "shell",
    ".zsh": "shell", ".ps1": "powershell", ".lua": "lua", ".sql": "sql",
}
_MODELS = {".gguf": "gguf", ".safetensors": "safetensors", ".onnx": "onnx",
           ".pt": "pytorch", ".pth": "pytorch", ".ckpt": "checkpoint"}
_ENGINES = {"llama-server", "llama-cli", "ollama", "omlx", "vllm", "mlx_lm", "dwarfstar"}
_MANIFESTS = {"pyproject.toml", "package.json", "cargo.toml", "go.mod", "pom.xml"}
_MIME = mimetypes.MimeTypes(filenames=())
_REQUIREMENT = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _label(category, format=None, confidence=0.5, evidence=()):
    return {"category": category, "format": format, "confidence": confidence,
            "evidence": list(evidence)}


def quick_classify(path: str, kind: str, mode: int, size: int,
                   children: set[str] | None = None) -> dict:
    """Use metadata only. File size deliberately does not imply semantic type."""
    item = Path(path)
    name, suffix = item.name.lower(), item.suffix.lower()
    if kind == "symlink":
        return _label("symlink", confidence=1.0, evidence=["filesystem:symlink_or_reparse"])
    if kind == "directory":
        names = {name.lower() for name in children or ()}
        if ".git" in names:
            return _label("repository", "git", .9, ["child:.git", "context:not_all_files_are_source"])
        if names & _MANIFESTS:
            return _label("project", confidence=.8,
                          evidence=["child:" + name for name in sorted(names & _MANIFESTS)])
        if "config.json" in names and any(n.endswith((".safetensors", ".gguf")) for n in names):
            return _label("model_directory_candidate", confidence=.75,
                          evidence=["child:config.json", "child:weight_extension"])
        return _label("directory", confidence=1.0, evidence=["filesystem:directory"])
    if kind != "file":
        return _label("special", confidence=1.0, evidence=["filesystem:non_regular"])
    if suffix in _MODELS:
        return _label("model_candidate", _MODELS[suffix], .6, ["extension:" + suffix])
    if name in _MANIFESTS:
        return _label("manifest", suffix.lstrip(".") or name, .85, ["filename:" + name])
    if suffix in _SOURCE:
        return _label("source", _SOURCE[suffix], .8, ["extension:" + suffix])
    executable = bool(mode & 0o111) if os.name != "nt" else False
    if executable or suffix in {".exe", ".com", ".app", ".bat", ".cmd"}:
        evidence = ["mode:execute"] if executable else ["extension:" + suffix]
        if item.stem.lower() in _ENGINES:
            return _label("inference_engine_candidate", confidence=.7,
                          evidence=evidence + ["filename:known_engine_name"])
        return _label("program_candidate", suffix.lstrip(".") or None, .65, evidence)
    mime, _ = _MIME.guess_type(name)
    if suffix in {".zip", ".gz", ".tar", ".xz", ".bz2", ".7z", ".rar", ".zst"}:
        category = "archive"
    elif mime and mime.split("/")[0] in {"image", "audio", "video"}:
        category = mime.split("/")[0]
    elif suffix in {".md", ".txt", ".pdf", ".rst", ".doc", ".docx", ".odt"}:
        category = "document"
    elif suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".xml"}:
        category = "configuration"
    else:
        category = "file"
    return _label(category, suffix.lstrip(".") or None, .6 if suffix else .2,
                  ["extension:" + suffix] if suffix else [])


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _fingerprint(info):
    # CPython/Windows path stat and fd stat can expose different ctime semantics.
    # Device/inode, length and nanosecond mtime remain comparable across both.
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns if os.name != "nt" else None)


def _private_name(path):
    name = path.name.lower()
    return (name == ".env" or name.startswith(".env.") or name in {
        "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", "credentials", "credentials.json",
        "secrets.json", "secrets.toml", ".netrc", ".npmrc", ".pypirc",
    } or path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}
        or any(p.lower() in {".ssh", ".aws", ".gnupg"} for p in path.parts))


class _BudgetExceeded(ValueError):
    pass


class _Reader:
    def __init__(self, fd, budget):
        self.fd, self.budget, self.used = fd, budget, 0

    def read(self, size):
        if size < 0 or self.used + size > self.budget:
            raise _BudgetExceeded("read_budget_exceeded")
        chunks = []
        remaining = size
        while remaining:
            block = os.read(self.fd, remaining)
            if not block:
                break
            self.used += len(block)
            remaining -= len(block)
            chunks.append(block)
        return b"".join(chunks)

    def exact(self, size):
        value = self.read(size)
        if len(value) != size:
            raise ValueError("truncated_header")
        return value

    def number(self, code):
        return struct.unpack("<" + code, self.exact(struct.calcsize("<" + code)))[0]


def _python(data, result):
    encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    tree = ast.parse(data.decode(encoding))
    symbols, relations = result["symbols"], result["relations"]
    # ast.walk is iterative. Cap both output size and nodes visited.
    for count, node in enumerate(ast.walk(tree)):
        if count >= 100_000:
            result["metadata"]["truncated"] = True
            break
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if len(symbols) < MAX_ITEMS:
                symbols.append({"name": node.name[:256], "kind": "class" if isinstance(node, ast.ClassDef)
                                else "function", "line": node.lineno})
            else:
                result["metadata"]["truncated"] = True
        if isinstance(node, ast.Import):
            imports = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imports = ["." * node.level + (node.module or "")]
        else:
            continue
        for module in imports:
            if len(relations) < MAX_ITEMS:
                relations.append({"relation": "imports", "target": "python:" + module[:512],
                                  "evidence": "ast:line:" + str(node.lineno)})
            else:
                result["metadata"]["truncated"] = True
    result["metadata"]["parser"] = "python-ast"


def _dependency(result, name, evidence, ecosystem):
    if len(result["relations"]) >= MAX_ITEMS:
        result["metadata"]["truncated"] = True
        return
    if isinstance(name, str) and len(name) <= 512:
        result["relations"].append({"relation": "declares_dependency", "target": ecosystem + ":" + name,
                                    "evidence": evidence})


def _pyproject(data, result):
    value = tomllib.loads(data.decode("utf-8-sig"))
    project = value.get("project", {})
    if not isinstance(project, dict):
        raise ValueError("invalid_project_table")
    if isinstance(project.get("name"), str):
        result["metadata"]["project_name"] = project["name"][:256]
    groups = [("project.dependencies", project.get("dependencies", []))]
    optional = project.get("optional-dependencies", {})
    if isinstance(optional, dict):
        groups.extend(("project.optional-dependencies." + str(group), items)
                      for group, items in optional.items())
    for evidence, dependencies in groups:
        if isinstance(dependencies, list):
            for requirement in dependencies:
                match = _REQUIREMENT.match(requirement) if isinstance(requirement, str) else None
                if match:
                    name = re.sub(r"[-_.]+", "-", match[1]).lower()
                    _dependency(result, name, evidence, "pypi")
    result["metadata"]["parser"] = "tomllib"


def _json_metadata(name, data, result):
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("expected_json_object")
    if name == "package.json":
        if isinstance(value.get("name"), str):
            result["metadata"]["project_name"] = value["name"][:256]
        for group in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            dependencies = value.get(group, {})
            if isinstance(dependencies, dict):
                for dependency in dependencies:
                    _dependency(result, dependency, "package.json:" + group, "npm")
    elif name == "config.json":
        model_type = value.get("model_type")
        architectures = value.get("architectures")
        if isinstance(model_type, str) and 0 < len(model_type) <= 256:
            result["metadata"]["architecture"] = model_type
        elif isinstance(architectures, list) and all(isinstance(s, str) for s in architectures[:16]):
            result["metadata"]["architectures"] = [s[:256] for s in architectures[:16]]
        if "architecture" in result["metadata"] or result["metadata"].get("architectures"):
            result.update(_label("model_configuration", "json", .85, ["json:model_architecture"]))
        # Generic quantization fields and safetensors do not prove MLX compatibility.
        if value.get("framework") == "mlx" or value.get("format") == "mlx":
            result["metadata"]["framework_claim"] = "mlx"
            result["evidence"].append("json:explicit_mlx_claim:not_runtime_verified")
        quant = value.get("quantization_config", value.get("quantization"))
        if isinstance(quant, dict):
            result["metadata"]["quantization"] = {
                key: item for key, item in quant.items()
                if key in {"bits", "group_size", "quant_method", "mode"}
                and (type(item) is int or isinstance(item, str) and len(item) <= 128)}
    result["metadata"]["parser"] = "json"


def _gguf(reader, prefix, result):
    if len(prefix) < 8:
        raise ValueError("truncated_gguf_header")
    version = struct.unpack("<I", prefix[4:8])[0]
    if version not in (2, 3):
        raise ValueError("unsupported_gguf_version")
    tensor_count, metadata_count = reader.number("Q"), reader.number("Q")
    result.update(_label("model", "gguf", .95, ["magic:GGUF", "header:version:" + str(version)]))
    result["metadata"].update(gguf_version=version, tensor_count=tensor_count,
                              validation="header_only", tensors_read=False)
    if metadata_count > 4096:
        raise _BudgetExceeded("metadata_item_budget_exceeded")
    scalar = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?",
              10: "Q", 11: "q", 12: "d"}

    def string(capture=True):
        length = reader.number("Q")
        raw = reader.exact(length)
        return raw.decode("utf-8") if capture else None

    def value(kind, capture=False, in_array=False):
        if kind in scalar:
            item = reader.number(scalar[kind])
            return item if capture else None
        if kind == 8:
            return string(capture)
        if kind == 9 and not in_array:
            subtype, count = reader.number("I"), reader.number("Q")
            if count > 100_000:
                raise _BudgetExceeded("metadata_array_budget_exceeded")
            if subtype in scalar:
                reader.exact(count * struct.calcsize("<" + scalar[subtype]))
            elif subtype == 8:
                for _ in range(count):
                    string(False)
            else:
                raise ValueError("unsupported_gguf_array_type")
            return None
        raise ValueError("unsupported_gguf_value_type")

    fields = {"general.architecture": "architecture", "general.file_type": "quantization_code",
              "general.name": "model_name"}
    for _ in range(metadata_count):
        key = string()
        if len(key) > 512:
            raise ValueError("oversized_gguf_key")
        item = value(reader.number("I"), key in fields)
        if key in fields and (type(item) is int or isinstance(item, str) and len(item) <= 256):
            result["metadata"][fields[key]] = item


def _safetensors(reader, size, result):
    length = reader.number("Q")
    if length < 2 or length > size - 8:
        raise ValueError("invalid_safetensors_header_length")
    header = json.loads(reader.exact(length))
    if not isinstance(header, dict):
        raise ValueError("invalid_safetensors_header")
    tensors = 0
    for name, entry in header.items():
        if name == "__metadata__":
            if not isinstance(entry, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                                     for k, v in entry.items()):
                raise ValueError("invalid_safetensors_metadata")
            continue
        if not isinstance(entry, dict):
            raise ValueError("invalid_tensor_descriptor")
        offsets, shape = entry.get("data_offsets"), entry.get("shape")
        if (not isinstance(offsets, list) or len(offsets) != 2 or
                not all(type(v) is int for v in offsets) or
                not 0 <= offsets[0] <= offsets[1] <= size - 8 - length or
                not isinstance(shape, list) or not all(type(v) is int and v >= 0 for v in shape) or
                not isinstance(entry.get("dtype"), str)):
            raise ValueError("invalid_tensor_descriptor")
        tensors += 1
    result.update(_label("model", "safetensors", .9, ["header:safetensors_json",
                        "format:tensors_not_necessarily_language_model"]))
    result["metadata"].update(tensor_count=tensors, validation="header_only", tensors_read=False)
    # Deliberately do not infer MLX from tensor format or quantization.


def enrich_file(path: str, max_bytes: int = 262144) -> dict:
    """Extract bounded metadata. Return errors as evidence without storing bodies.

    Reads refuse link/reparse components and check the opened file's identity and
    metadata before and after. These checks are best effort under concurrent path
    replacement; this prototype is not a sandbox for adversarial filesystems.
    """
    if type(max_bytes) is not int or not 8 <= max_bytes <= MAX_PARSE_BYTES:
        raise ValueError("max_bytes must be between 8 and 1048576")
    item = Path(os.path.abspath(path))
    result = {"status": "ready", "symbols": [], "relations": [], "metadata": {},
              "evidence": [], "bytes_read": 0}
    if _private_name(item):
        result.update(status="skipped", evidence=["policy:sensitive_path"])
        return result
    fd, reader = None, None
    try:
        for component in (item, *item.parents):
            if _linked(component.lstat()):
                result.update(status="skipped", evidence=["policy:symlink_or_reparse"])
                return result
        before = item.lstat()
        if not stat.S_ISREG(before.st_mode):
            result.update(status="skipped", evidence=["policy:non_regular"])
            return result
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        flags |= getattr(os, "O_NONBLOCK", 0)
        fd = os.open(item, flags)
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or _fingerprint(before) != _fingerprint(opened):
            raise ValueError("file_changed_before_read")
        reader = _Reader(fd, max_bytes)
        name, suffix = item.name.lower(), item.suffix.lower()
        mime, _ = _MIME.guess_type(name)
        if mime:
            result["metadata"]["mime_hint"] = mime
        if suffix == ".safetensors":
            _safetensors(reader, opened.st_size, result)
        elif suffix in {".py", ".pyi"} or name in {"pyproject.toml", "package.json", "config.json"}:
            if opened.st_size > max_bytes:
                raise _BudgetExceeded("complete_parse_exceeds_budget")
            data = reader.exact(opened.st_size)
            if suffix in {".py", ".pyi"}:
                _python(data, result)
            elif name == "pyproject.toml":
                _pyproject(data, result)
            else:
                _json_metadata(name, data, result)
        else:
            prefix = reader.read(min(8, opened.st_size))
            if prefix[:4] == b"GGUF":
                _gguf(reader, prefix, result)
            elif prefix[:4] == b"\x7fELF":
                result.update(_label("program", "elf", .9, ["magic:ELF", "not_runtime_verified"]))
            elif prefix[:4] in {b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xcf",
                                 b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"}:
                result.update(_label("program_candidate", "mach-o", .8,
                                     ["magic:Mach-O_or_fat_binary", "not_runtime_verified"]))
            elif prefix[:2] == b"MZ":
                os.lseek(fd, 0x3c, os.SEEK_SET)
                offset = reader.number("I")
                if not 64 <= offset <= opened.st_size - 4:
                    raise ValueError("invalid_pe_offset")
                os.lseek(fd, offset, os.SEEK_SET)
                if reader.exact(4) == b"PE\0\0":
                    result.update(_label("program", "pe", .9, ["header:PE", "not_runtime_verified"]))
            elif prefix[:2] == b"#!":
                result.update(_label("program_candidate", "script", .8, ["magic:shebang"]))
        after = os.fstat(fd)
        if _fingerprint(opened) != _fingerprint(after) or _fingerprint(after) != _fingerprint(item.lstat()):
            raise ValueError("file_changed_during_read")
        if _linked(item.lstat()):
            raise ValueError("path_became_link")
        if result.get("category") in {"program", "program_candidate"} and item.stem.lower() in _ENGINES:
            result["category"] = "inference_engine_candidate"
            result["confidence"] = min(result["confidence"], .8)
            result["evidence"].append("filename:known_engine_name:not_runtime_verified")
    except _BudgetExceeded as exc:
        result.update(status="skipped")
        result["evidence"].append("limit:" + str(exc))
    except (OSError, ValueError, UnicodeError, SyntaxError, RecursionError, struct.error) as exc:
        # Parser messages can embed source text. Preserve only exception class.
        result = {"status": "error", "symbols": [], "relations": [], "metadata": {},
                  "evidence": ["parse_or_read_error:" + type(exc).__name__], "bytes_read": 0}
    finally:
        if reader is not None:
            result["bytes_read"] = reader.used
        if fd is not None:
            os.close(fd)
    return result
