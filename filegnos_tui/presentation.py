"""Presentation helpers; all classifications come from API responses."""

import json
from pathlib import PurePath
import re
import unicodedata

from .library import producer_for


def clean(value):
    """Keep terminal controls and directional overrides out of labels."""
    return "".join(char if not unicodedata.category(char).startswith("C") else "�"
                   for char in str(value))


def size(value):
    if value is None:
        return "unknown"
    amount = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if abs(amount) < 1024 or unit == "PiB":
            return f"{amount:,.0f} {unit}" if unit == "B" else f"{amount:,.1f} {unit}"
        amount /= 1024


def model_label(row):
    """Keep filename hints distinct from names recorded in the index."""
    identity = row.get("model_identity") or {}
    hints = identity.get("evidence", ())
    name = identity.get("model_name")
    if "filename:stem" in hints and identity.get("display_name"):
        label = identity["display_name"]
        return label, "Filename" if label == name else "Path"
    # Older servers omit model_identity for model candidates. Generic
    # exports like "model.onnx" are only useful alongside their folder.
    if "filename:stem" in hints or (not name and not identity.get("tags")
                                    and row.get("category") == "model_candidate"):
        path = PurePath(row["path"])
        if path.stem.lower() in {"model", "weights", "checkpoint", "pytorch_model"}:
            return str(PurePath(path.parent.name) / path.name), "Path"
        return path.stem, "Filename"
    if name:
        if "path:huggingface_snapshot" in hints:
            return name, "HF path"
        if "alias:huggingface_snapshot" in hints:
            return name, "HF alias"
        return name, "Metadata"
    if identity.get("tags"):
        return ", ".join(identity["tags"]), "Manifest"
    return "—", "—"


def model_hash(row):
    """Only show a verified whole-file digest, never a blob name or a tensor hash."""
    if row.get("semantic_status") in {"pending", "stale"}:
        return ""
    digest = row.get("details", {}).get("metadata", {}).get("comparison", {}).get("sha256")
    return digest.lower() if isinstance(digest, str) and re.fullmatch(r"[a-fA-F0-9]{64}", digest) else ""


def mlx_source(row):
    """Keep the saved framework declaration distinct from the container format."""
    if row.get("semantic_status") in {"pending", "stale"}:
        return ""
    identity = row.get("model_identity") or {}
    if identity.get("framework_claim") == "mlx":
        return "config.json" if "config:framework_claim:mlx" in identity.get("evidence", ()) else "header"
    if row.get("details", {}).get("metadata", {}).get("framework_claim") == "mlx":
        return "config.json" if row.get("format") == "json" else "header"
    return ""


def source_kind(row):
    """Several kinds of third-party context can apply to the same file."""
    if "group" in row and row.get("dependency"):
        environment = "Cache" if row["cache"] else "Venv" if row["venv"] else "Dep"
        return f"{environment} › {folder(row['path'])}"
    flags = [label for key, label in (("dependency", "Dependency"), ("venv", "Venv"),
                                     ("cache", "Cache")) if row.get(key)]
    if flags:
        return " + ".join(flags)
    if row.get("repository"):
        return "Git + app" if row.get("manifest") else "Git"
    return "Application" if row.get("manifest") else "Other"


def folder(path):
    return (PurePath(path).name or path) if path else "—"


def source_table(groups):
    labels = ("Size", "Files", "Type", "Git repository", "Application", "Location")
    cells = [(size(g["bytes"]), f"{g['files']:,}", source_kind(g), folder(g["repository"]),
              g["application"] or "—", g["path"]) for g in groups]
    return labels, cells


def source_files(rows, group):
    labels = ("Size", "Language", "File in group")
    cells = [(size(r["size"]), r.get("language") or "—", str(PurePath(r["path"]).relative_to(group["path"])))
             for r in rows]
    return labels, cells


def search_table(rows, category):
    """Put identifying fields ahead of the unbounded path column."""
    if category in {"model", "model_candidate"}:
        fields = [(key, title) for key, title in (("quantization", "Quant."), ("variant", "Variant"))
                  if any((row.get("model_identity") or {}).get(key) for row in rows)]
        hashes = ("Hash",) if category == "model" or any(map(model_hash, rows)) else ()
        labels = ("Size", "Model", *hashes, "Format", *(title for _, title in fields), "Name from", "State", "Path")
        cells = []
        for row in rows:
            identity = row.get("model_identity") or {}
            name, origin = model_label(row)
            digest = (model_hash(row)[:12] or "—",) if hashes else ()
            fmt = row.get("format") or "—"
            if mlx_source(row) and fmt.lower() != "mlx":
                fmt = "MLX · " + fmt
            cells.append((size(row.get("size")), name, *digest, fmt,
                          *(identity.get(key) or "—" for key, _ in fields),
                          origin, row.get("semantic_status", "—"), row["path"]))
        return labels, cells
    if category == "source":
        labels = ("Size", "File", "Type", "Git repository", "Application", "Language", "Path")
        cells = []
        for row in rows:
            manifest = row.get("manifest")
            installed = row.get("dependency") or row.get("venv") or row.get("cache")
            app = folder(PurePath(manifest).parent) if manifest and not installed else "—"
            cells.append((size(row.get("size")), row["name"], source_kind(row),
                          folder(row.get("repository")), app, row.get("language") or "—", row["path"]))
        return labels, cells
    labels = ("Size", "Name", "Category", "Kind", "Path")
    return labels, [(size(row.get("size")) if row["kind"] == "file" else "—",
                     row["name"], row.get("category") or "—",
                     row["kind"], row["path"]) for row in rows]


def engine_table(rows, article_by_id):
    labels = ("Size", "Engine", "Role", "Producer", "Version", "Path")
    cells = []
    for row in rows:
        producer, origin = producer_for(row, article_by_id)
        credit = ("* " if origin == "Library" else "") + producer
        cells.append((size(row.get("size")), row["engine"], row["role"],
                      credit, row.get("version") or "—", row["path"]))
    return labels, cells


def dump(value):
    # Escaped controls also make the raw evidence safe to render in a terminal.
    return json.dumps(value, indent=2, ensure_ascii=True, sort_keys=True)


def accounting_note(report):
    flags = []
    if not report.get("coverage_complete", False):
        flags.append(f"PARTIAL COVERAGE ({report.get('gap_count', '?')} gaps)")
    if not report.get("measurement_complete", False):
        flags.append("INCOMPLETE MEASUREMENT")
    for field, label in (("unknown_identities", "unknown identities"),
                         ("inconsistent_identities", "inconsistent identities"),
                         ("unavailable_blocks", "files with unavailable allocation")):
        if report.get(field):
            flags.append(f"{report[field]} {label}")
    if report.get("shared_bytes"):
        flags.append(f"{size(report['shared_bytes'])} shared across branches (not extra bytes)")
    return " · ".join(flags) or "Coverage and measurement complete for the saved checkpoint"
