"""Inference components linked by checkpoint evidence, without loading a runtime."""

from pathlib import Path
import re


_PROGRAMS = {"ollama": ("ollama",), "llama.cpp": ("llama-server", "llama-cli")}
_LIBRARY = re.compile(r"\.(?:so(?:\.\d+)*|dylib|dll|a|lib)$")
_LLAMA_LIBRARY = re.compile(r"^(?:lib)?(?:ggml|llama)(?:[._-])")
_MAX_REFS = 8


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
              AND m.root=? ORDER BY e.source,e.rowid LIMIT ?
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
