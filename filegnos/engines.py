"""Inference components linked by checkpoint evidence, without loading a runtime."""

import json
import os
from pathlib import Path
import re

from .engine_catalog import FILENAMES, identify, is_engine, names_for, package_engine
from .semantic import classify_program, quick_classify
from .tensor_layout import quantization_name


_NAME_PARAMS = ",".join("?" for _ in FILENAMES)
_COMMANDS = f"""FROM nodes WHERE kind='file'
    AND category IN ('inference_engine_candidate','program','program_candidate')
    AND lower(name) IN ({_NAME_PARAMS})"""
_LIBRARY = re.compile(r"\.(?:so(?:\.\d+)*|dylib|dll|a|lib)$")
_LLAMA_LIBRARY = re.compile(r"^(?:lib)?(?:ggml|llama)(?:[._-])")
_MAX_REFS = 8
_LAYER_ROLES = {"model": "weights", "projector": "projector", "adapter": "adapter"}


def _package_paths(db, path, engine):
    """Only immediate package layouts, never a search up to an enclosing checkout."""
    directory = path.parent
    prefix = directory.parent if directory.name.lower() in {"bin", "scripts"} else directory
    yield prefix / "package.json"
    yield prefix / "pyproject.toml"
    if prefix == directory or engine not in {"unsloth", "vllm", "mlx_lm", "omlx"}:
        return
    # A Python console script sits next to lib/pythonX.Y/site-packages
    # or, on Windows, Scripts and Lib/site-packages share a prefix.
    lib = prefix / "lib"
    bases = [lib]
    bases.extend(Path(row[0]) for row in db.execute("""
        SELECT path FROM nodes WHERE parent=? AND kind='directory'
        AND name GLOB 'python[0-9]*'""", (str(lib),)))
    for base in bases:
        for (folder,) in db.execute("""
                SELECT path FROM nodes WHERE parent=? AND kind='directory'
                AND lower(name) GLOB ?""", (str(base / "site-packages"), engine + "-*.dist-info")):
            yield Path(folder) / os.path.normcase("METADATA")


def _publication(db, path, root, engine, evidence):
    """Use a single matching package for the producer and version."""
    matches = []
    for candidate in _package_paths(db, path, engine):
        source = db.execute("""
            SELECT json_extract(details,'$.metadata') FROM nodes
            WHERE path=? AND root=? AND kind='file' AND semantic_status='ready'
            """, (str(candidate), root)).fetchone()
        if source and source[0]:
            metadata = json.loads(source[0])
            if package_engine(metadata.get("project_name")) == engine:
                matches.append((candidate, metadata))
    if len(matches) != 1:
        return {}
    source, metadata = matches[0]
    fields = {k: metadata[k] for k in ("producer", "version") if metadata.get(k)}
    if fields:
        evidence.append("package:" + source.name)
        fields["metadata_path"] = str(source)
    return fields


def prioritize_metadata(db, root=None):
    """Queue matching package records below explicit user interest, without reading files."""
    for path, owner in db.execute("SELECT path, root " + _COMMANDS, FILENAMES):
        if root is not None and owner != root:
            continue
        engine, _ = identify(path)
        for package in _package_paths(db, Path(path), engine):
            if root is None:
                # Upgrade only the old package observations for these commands.
                # A global extractor bump would discard unrelated saved analysis.
                old = db.execute("""SELECT details FROM nodes WHERE path=? AND root=?
                    AND kind='file' AND semantic_status='ready'""", (str(package), owner)).fetchone()
                if old:
                    metadata = json.loads(old[0]).get("metadata", {})
                    if (package.name.lower() == "metadata"
                            or package_engine(metadata.get("project_name")) == engine):
                        db.execute("UPDATE nodes SET semantic_status='pending' WHERE path=?", (str(package),))
            db.execute("""UPDATE nodes SET interest_ns=1
                WHERE path=? AND root=? AND kind='file' AND semantic_status='pending'
                AND interest_ns=0""", (str(package), owner))


def refresh_catalog(db):
    """Refresh old filename rules and schedule the package metadata upgrade once."""
    if not db.execute("SELECT 1 FROM settings WHERE key='engine_package_priority'").fetchone():
        prioritize_metadata(db)
        db.execute("INSERT OR IGNORE INTO settings VALUES('engine_package_priority','1')")
    version = db.execute("SELECT value FROM settings WHERE key='engine_catalog_version'").fetchone()
    if version and version[0] == "2":
        return
    db.execute("INSERT OR REPLACE INTO settings VALUES('engine_catalog_version','2')")
    # Earlier versions matched Path.stem, so e.g. ollama.old could appear as
    # a runtime. Other names were indexed as generic binaries or scripts.
    # Version 2 also recognizes Inco's splash CLI as an inference candidate.
    rows = db.execute(f"""
        SELECT path, mode, size, details FROM nodes WHERE kind='file' AND
          (category='inference_engine_candidate' OR
           (category IN ('program','program_candidate') AND lower(name) IN ({_NAME_PARAMS})))
        """, FILENAMES).fetchall()
    for row in rows:
        path = row["path"]
        quick = quick_classify(path, "file", row["mode"], row["size"])
        details = json.loads(row["details"])
        if details.get("category") == "inference_engine_candidate" and not is_engine(path):
            binary = details.get("format") in {"elf", "pe"}
            details.update(category="program" if binary else "program_candidate",
                           confidence=.9 if binary else .8)
            details["evidence"] = [s for s in details["evidence"]
                                   if not s.startswith("filename:known_engine_name")]
        classify_program(path, details)
        effective = {**quick, **details}
        db.execute("""UPDATE nodes SET quick=?, details=?, category=?, format=?,
                      confidence=?, evidence=? WHERE path=?""",
                   (json.dumps(quick), json.dumps(details), effective["category"],
                    effective.get("format"), effective["confidence"],
                    json.dumps(effective["evidence"]), path))


def _command_order():
    """Keep clients from crowding runtimes out of the first page."""
    groups = {}
    for name in FILENAMES:
        engine, role = identify(name)
        groups[name] = (role in {"client", "agent"}, engine, role)
    ranks = {group: rank for rank, group in enumerate(sorted(set(groups.values())))}
    cases = " ".join(f"WHEN ? THEN {ranks[group]}" for group in groups.values())
    return f"CASE lower(name) {cases} END, path"


_GROUP_ORDER = _command_order()


def commands(db, limit, offset, *, grouped=False):
    """Filter before paging, including generic program rows from older checkpoints."""
    if type(grouped) is not bool:
        raise ValueError("grouped must be a boolean")
    order, params = (_GROUP_ORDER, FILENAMES) if grouped else ("path", ())
    rows = db.execute(f"""
        SELECT path, root, kind, dev, ino, mode, size, mtime_ns, ctime_ns, evidence
        {_COMMANDS}
        ORDER BY {order} LIMIT ? OFFSET ?
        """, (*FILENAMES, *params, limit, offset))
    result = []
    for row in rows:
        engine, role = identify(row["path"])
        evidence = json.loads(row["evidence"])
        if not any(s.startswith("filename:known_engine_name") for s in evidence):
            evidence.append("filename:known_command_name")
        if role == "gui":
            evidence.append("path:app_bundle_launcher")
        publication = _publication(db, Path(row["path"]), row["root"], engine, evidence)
        result.append(dict(row, engine=engine, role=role, evidence=evidence,
                           runtime_compatibility="unknown", **publication))
    return result


def _executables(db, root, prefix, engine):
    """Look up exact filenames only. A second installation may share the root."""
    paths = [str(directory / (name + suffix))
             for directory in (prefix, prefix / "bin")
             for name in names_for(engine) for suffix in ("", ".exe")]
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


def _snapshot_repository(path):
    # A snapshot contains a revision directory before the model file.
    for folder in path.parents[1:]:
        if folder.name == "snapshots":
            match = re.fullmatch(r"models--([\w.-]+)--([\w.-]+)", folder.parent.name)
            return "/".join(match.groups()) if match else None
    return None


def _snapshot_name(db, node):
    """Resolve current Hugging Face snapshot links, never a saved, possibly removed alias."""
    links = db.execute("""
        SELECT e.source FROM edges e JOIN nodes l ON l.path=e.source
        WHERE e.relation='safetensors_alias' AND e.target=? AND l.root=?
          AND l.kind='symlink' AND l.semantic_status='ready' ORDER BY e.source LIMIT ?
        """, (node["path"], node["root"], _MAX_REFS + 1)).fetchall()
    if len(links) > _MAX_REFS:
        return None
    return _one(_snapshot_repository(Path(alias)) for (alias,) in links)


def model_identity(db, node):
    """Keep provenance, layer role and download state independent of one another."""
    path = Path(node["path"])
    metadata = node["details"].get("metadata", {})
    engine = node.get("engine_context") or context(db, node) or {}
    if node["semantic_status"] in {"pending", "stale"}:
        metadata, engine = {}, {}
    layout = metadata.get("layout", {})
    header = {**metadata, **layout}
    # A candidate may have only a MIME hint or ONNX test-directory flag.
    # Neither is evidence that a model header was parsed.
    evidence = ["header:" + node["format"]] if metadata.get("parser") in {"gguf", "safetensors"} else []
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
    if not model_name and not metadata.get("safetensors_alias"):
        model_name = _snapshot_repository(path)
        if model_name:
            evidence.append("path:huggingface_snapshot")
    if not model_name and path.suffix.lower() in {".gguf", ".safetensors", ".onnx", ".pt", ".pth", ".ckpt"}:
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
    display_name = model_name or ", ".join(tags) or "—"
    if "filename:stem" in evidence and path.stem.lower() in {"model", "weights", "checkpoint", "pytorch_model"}:
        display_name = str(Path(path.parent.name) / path.name)
    identity = dict(model_name=model_name, display_name=display_name,
                    architecture=header.get("architecture") or config.get("architecture"),
                    variant=variant, quantization=quantization, quantization_code=code, source=source, role=role,
                    tags=tags, tags_truncated=engine.get("references_truncated", False),
                    download_status=status, evidence=evidence)
    if header.get("framework_claim") == "mlx":
        identity["framework_claim"] = "mlx"
        evidence.append("header:framework_claim:mlx")
    elif (node["category"] == "model" and metadata.get("parser") in {"safetensors", "gguf"}
          and not metadata.get("other_framework_declared") and db.execute("""
              SELECT 1 FROM nodes WHERE path=? AND root=? AND kind='file' AND semantic_status='ready'
                  AND json_extract(details,'$.metadata.parser')='json'
                  AND json_extract(details,'$.metadata.framework_claim')='mlx'
              """, (str(path.with_name("config.json")), node["root"])).fetchone()):
        identity["framework_claim"] = "mlx"
        evidence.append("config:framework_claim:mlx")
    return identity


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
    if node["category"] in {"inference_engine_candidate", "program", "program_candidate"}:
        command = identify(path)
        if command:
            engine, role = command
            prefix = path.parent
            if prefix.name.lower() == "bin" and str(prefix) != node["root"]:
                prefix = prefix.parent
            name_hint = "filename:known_engine_name" if is_engine(path) else "filename:known_command_name"
            evidence = [name_hint, "path:executable_directory"]
            publication = _publication(db, path, node["root"], engine, evidence)
            return _component(engine, "executable", evidence,
                              prefix, [str(path)], command_role=role, **publication)
    if node["details"].get("metadata", {}).get("role") == "weights_candidate":
        return _component(None, "weights_candidate", ["header:tensors"])
    return None
