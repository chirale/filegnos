"""Inference components linked by checkpoint evidence, without loading a runtime."""

from pathlib import Path
import re

from .tensor_layout import quantization_name


_PROGRAMS = {"ollama": ("ollama",), "llama.cpp": ("llama-server", "llama-cli")}
_LIBRARY = re.compile(r"\.(?:so(?:\.\d+)*|dylib|dll|a|lib)$")
_LLAMA_LIBRARY = re.compile(r"^(?:lib)?(?:ggml|llama)(?:[._-])")
_MAX_REFS = 8
_LAYER_ROLES = {"model": "weights", "projector": "projector", "adapter": "adapter"}


def _executables(db, root, prefix, engine):
    """Look up exact filenames only. A second installation may share the root."""
    paths = [str(directory / (name + suffix))
             for directory in (prefix, prefix / "bin")
             for name in _PROGRAMS[engine] for suffix in ("", ".exe")]
    placeholders = ",".join("?" for _ in paths)
    return [row[0] for row in db.execute(f"""
        SELECT path FROM nodes WHERE path IN ({placeholders}) AND root=?
        AND category='inference_engine_candidate' ORDER BY path""", (*paths, root))]


def _component(engine, role, evidence, prefix=None, executables=(), **extra):
    return dict(engine=engine, role=role, evidence=evidence,
                installation=str(prefix) if prefix and executables else None,
                executables=list(executables), runtime_compatibility="unknown", **extra)


def _store(db, node, path):
    metadata = node["details"].get("metadata", {})
    if metadata.get("parser") == "ollama-json":
        store = path.parents[4]
        role, evidence = "manifest", ["parser:ollama-json"]
        extra = {}
    else:
        # The partial expression index on ollama_blob makes this a reverse
        # lookup by exact path. Never match an arbitrary copy by basename.
        refs = db.execute("""
            SELECT e.source, e.target AS digest, json_extract(e.evidence,'$.role') AS role
            FROM edges e JOIN nodes m ON m.path=e.source
            WHERE e.relation='ollama_blob' AND json_extract(e.evidence,'$.blob_path')=?
              AND m.root=? AND m.semantic_status='ready' ORDER BY e.source,e.rowid LIMIT ?
            """, (str(path), node["root"], _MAX_REFS + 1)).fetchall()
        if not refs:
            return None
        store = path.parent.parent
        role, evidence = "layer", ["manifest:ollama_blob"]
        if metadata.get("role") == "weights_candidate":
            role = "weights_candidate"
            evidence.append("header:tensors")
        extra = dict(manifest_references=[dict(r) for r in refs[:_MAX_REFS]],
                     references_truncated=len(refs) > _MAX_REFS)
    prefix = store.parent
    programs = _executables(db, node["root"], prefix, "ollama")
    if programs:
        evidence.append("path:adjacent_executable")
    return _component("ollama", role, evidence, prefix, programs, store=str(store), **extra)


def _one(values):
    distinct = {value for value in values if value}
    return distinct.pop() if len(distinct) == 1 else None


def _config(db, root, manifests):
    """Only indexed config blobs belonging to these exact manifests may fill gaps."""
    placeholders = ",".join("?" for _ in manifests)
    rows = db.execute(f"""
        SELECT json_extract(c.details, '$.metadata.model_family') AS architecture,
               json_extract(c.details, '$.metadata.model_type') AS size_label,
               json_extract(c.details, '$.metadata.file_type') AS quantization
        FROM edges e JOIN nodes c ON c.path=json_extract(e.evidence,'$.blob_path')
        WHERE e.source IN ({placeholders}) AND e.relation='ollama_blob'
          AND json_extract(e.evidence,'$.role')='config' AND c.root=?
          AND c.kind='file' AND c.semantic_status='ready'
          AND json_extract(c.details,'$.metadata.parser')='ollama-config'
        """, (*manifests, root)).fetchall()
    # Shared blobs can have many tags with different configuration claims.
    return {key: _one(row[key] for row in rows) for key in rows[0].keys()} if rows else {}


def _origin(path):
    folders = {part.lower() for part in path.parent.parts}
    name = path.name.lower()
    if ".cache" in folders or "huggingface" in folders and "hub" in folders:
        return "cache"
    if (folders & {"working_copy", "working-copy", "local_models"}
            or "models" in folders and folders & {"fooocus", "comfyui"}
            or re.search(r"\.(?:repaired|converted|copy)\.(?:gguf|safetensors)$", name)):
        return "working_copy"
    if (folders & {"download", "downloads", "ollama-download", "ollama-downloads"}
            or name.endswith((".partial", ".part", ".incomplete")) or re.search(r"-partial-\d+$", name)):
        return "download"
    return "local"


def _snapshot_name(db, node):
    """Resolve current Hugging Face snapshot links, never a saved, possibly removed alias."""
    links = db.execute("""
        SELECT e.source FROM edges e JOIN nodes l ON l.path=e.source
        WHERE e.relation='safetensors_alias' AND e.target=? AND l.root=?
          AND l.kind='symlink' AND l.semantic_status='ready' ORDER BY e.source LIMIT ?
        """, (node["path"], node["root"], _MAX_REFS + 1)).fetchall()
    if len(links) > _MAX_REFS:
        return None
    names = set()
    for (alias,) in links:
        for folder in Path(alias).parents:
            if folder.name == "snapshots":
                match = re.fullmatch(r"models--([\w.-]+)--([\w.-]+)", folder.parent.name)
                if match:
                    names.add("/".join(match.groups()))
                break
    return _one(names)


def model_identity(db, node):
    """Keep provenance, layer role and download state independent of one another."""
    path = Path(node["path"])
    metadata = node["details"].get("metadata", {})
    engine = node.get("engine_context") or context(db, node) or {}
    if node["semantic_status"] in {"pending", "stale"}:
        metadata, engine = {}, {}
    layout = metadata.get("layout", {})
    header = {**metadata, **layout}
    evidence = ["header:" + node["format"]] if metadata else []
    evidence.extend(hint for hint in node.get("evidence", []) if metadata and
                    hint in {"header:tensor_data_past_eof", "filename:partial_download"})
    refs = [ref for ref in engine.get("manifest_references", []) if ref["role"] in _LAYER_ROLES]
    manifests = sorted({ref["source"] for ref in refs})
    names = [Path(source).parts[-4:] for source in manifests]
    tags = ["/".join(parts[:-1]) + ":" + parts[-1] for parts in names]
    role = metadata.get("role", "unknown")
    if role == "weights_candidate":
        role = "weights"
        if refs:
            role = _one(_LAYER_ROLES[ref["role"]] for ref in refs) or "unknown"
    config = {}
    source = _origin(path)
    if refs:
        evidence.append("manifest:ollama_blob")
        if role in _LAYER_ROLES.values():
            source = "installed"
        if role == "weights" and not engine.get("references_truncated"):
            config = _config(db, node["root"], manifests)
            if config:
                evidence.append("manifest:ollama_config")
    if source not in {"installed", "local"}:
        evidence.append("path:" + source)
    model_name = header.get("model_name") or header.get("basename") or _one(p[-2] for p in names)
    if not model_name and metadata.get("safetensors_alias"):
        model_name = _snapshot_name(db, node)
        if model_name:
            evidence.append("alias:huggingface_snapshot")
    if not model_name and path.suffix.lower() in {".gguf", ".safetensors"}:
        model_name = path.stem
        evidence.append("filename:stem")
    variant = header.get("finetune") or header.get("size_label") or config.get("size_label")
    if not variant and role == "weights":
        variant = _one(p[-1] for p in names if p[-1] != "latest")
    code = header.get("quantization_code")
    quantization = header.get("quantization") or quantization_name(code) or config.get("quantization")
    status = metadata.get("download_status", "unknown")
    if layout.get("layout_status") == "incomplete":
        status = "incomplete"
        evidence.append("layout:incomplete")
    return dict(model_name=model_name, architecture=header.get("architecture") or config.get("architecture"),
                variant=variant, quantization=quantization, quantization_code=code, source=source, role=role,
                tags=tags, tags_truncated=engine.get("references_truncated", False),
                download_status=status, evidence=evidence)


def _library(db, node, path):
    # Include bundled backend libraries, while leaving unrelated programs in
    # the very same tree untouched. Never infer ownership from a generic .so.
    for folder in path.parents:
        name = folder.name.lower()
        if name == "ollama" and folder.parent.name.lower() in {"lib", "lib64"}:
            engine, prefix = "ollama", folder.parent.parent
        elif name in {"lib", "lib64"} and folder.parent.name.lower() == "ollama":
            engine, prefix = "ollama", folder.parent
        elif name == "build" and folder.parent.name.lower() == "llama.cpp":
            engine, prefix = "llama.cpp", folder
        elif folder == Path(node["root"]):
            break
        else:
            continue
        programs = _executables(db, node["root"], prefix, engine)
        return _component(engine, "library", ["path:engine_library_directory"], prefix, programs)
    if _LLAMA_LIBRARY.match(path.name.lower()):
        prefix = path.parent
        if prefix.name.lower() in {"bin", "lib", "lib64"}:
            prefix = prefix.parent
        programs = _executables(db, node["root"], prefix, "llama.cpp")
        if programs:
            return _component("llama.cpp", "library", ["filename:llama_or_ggml",
                              "path:adjacent_executable"], prefix, programs)
    return None


def context(db, node):
    """Describe candidate links separately from the node's primary category."""
    if node["kind"] not in {"directory", "file"}:
        return None
    path = Path(node["path"])
    if node["kind"] == "directory":
        # Only dedicated installation/build directories, never a whole system
        # prefix merely because it contains an engine in its bin directory.
        name = path.name.lower()
        if name not in {"ollama", "llama.cpp", "build"}:
            return None
        engine = "ollama" if name == "ollama" else "llama.cpp"
        prefix = path
        if name == "ollama" and path.parent.name.lower() in {"lib", "lib64"}:
            prefix = path.parent.parent
        programs = _executables(db, node["root"], prefix, engine)
        if programs:
            return _component(engine, "installation", ["path:indexed_executable"], prefix, programs)
        return None
    if node["format"] == "ollama" or (path.parent.name == "blobs" and path.name.startswith("sha256-")):
        store = _store(db, node, path)
        if store:
            return store
    if _LIBRARY.search(path.name.lower()):
        return _library(db, node, path)
    if node["category"] == "inference_engine_candidate":
        name = path.stem.lower()
        engine = "llama.cpp" if name in _PROGRAMS["llama.cpp"] else name
        prefix = path.parent
        if prefix.name.lower() == "bin" and str(prefix) != node["root"]:
            prefix = prefix.parent
        return _component(engine, "executable", ["filename:known_engine_name",
                          "path:executable_directory"], prefix, [str(path)])
    if node["details"].get("metadata", {}).get("role") == "weights_candidate":
        return _component(None, "weights_candidate", ["header:tensors"])
    return None
