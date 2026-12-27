"""Model store hints and bounded, local Ollama manifest evidence."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat


def initialize(db):
    db.execute("""CREATE INDEX IF NOT EXISTS alias_target ON edges(target, source)
                  WHERE relation='safetensors_alias'""")
    db.execute("""CREATE INDEX IF NOT EXISTS ollama_target
                  ON edges(json_extract(evidence,'$.blob_path')) WHERE relation='ollama_blob'""")


def is_manifest(path: Path):
    # The model store can be relocated. Recognize both the default layout
    # and a custom store with the registry/namespace/model/tag structure.
    parts = path.parts
    return (len(parts) >= 5 and parts[-5] == "manifests"
            and ("." in parts[-4] or len(parts) >= 6 and parts[-6] == "models"))


def parse_manifest(path: Path, data: bytes, result: dict, max_items: int):
    """Retain declared references only. Digest strings are not verified hashes."""
    value = json.loads(data)
    if not isinstance(value, dict) or not isinstance(value.get("layers"), list):
        raise ValueError("invalid_ollama_manifest")
    layers = value["layers"]
    config = [value["config"]] if "config" in value else []
    result.update(category="manifest", format="ollama", confidence=.9,
                  evidence=["path:ollama_manifest", "json:layers"])
    info = result["metadata"]
    info.update(parser="ollama-json", digests_verified=False)
    if len(config) + len(layers) > max_items:
        info["truncated"] = True
    for i, layer in enumerate(config + layers[:max_items - len(config)]):
        digest = layer.get("digest") if isinstance(layer, dict) else None
        if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            info["invalid_references"] = info.get("invalid_references", 0) + 1
            continue
        media_type = layer.get("mediaType")
        role = "config" if i < len(config) else "layer"
        if role == "layer" and isinstance(media_type, str):
            match = re.fullmatch(r"application/vnd\.ollama\.image\.([a-z0-9_-]{1,64})", media_type)
            if match:
                role = match[1]
        # Only a validated digest contributes to the filename, never an
        # arbitrary tag, URL or path read from the manifest.
        blob = path.parents[4] / "blobs" / digest.replace(":", "-")
        result["relations"].append(dict(relation="ollama_blob", target=digest,
                                        evidence=dict(role=role, blob_path=str(blob))))


def _link_target(path, info):
    if not stat.S_ISLNK(info.st_mode):
        return None
    target = os.readlink(path)
    if os.name == "nt":
        # readlink returns the Win32 substitution path for absolute links.
        if target.startswith("\\\\?\\UNC\\"):
            target = "\\\\" + target[8:]
        else:
            target = target.removeprefix("\\\\?\\")
    # ../../blobs/<digest> is normal. Collapsing a/../b could point to a
    # different file when a is itself a symlink, so ignore ambiguous hints.
    seen_name = False
    for part in Path(target).parts:
        if part == "..":
            if seen_name:
                return None
        else:
            seen_name = True
    return os.path.normcase(os.path.abspath(os.path.join(os.path.dirname(path), target)))


def observe_link(db, path, root, info):
    """Save an in-root name hint, without traversing the link or opening files."""
    try:
        target = _link_target(path, info)
        if not target or os.path.commonpath((root, target)) != root or Path(target).suffix:
            return
    except (OSError, ValueError):
        return
    if db.execute("SELECT 1 FROM edges WHERE source=? AND relation='safetensors_alias' AND target=?",
                  (path, target)).fetchone():
        return
    db.execute("INSERT INTO edges VALUES(?, 'safetensors_alias', ?, ?)",
               (path, target, json.dumps("alias:extension:.safetensors")))
    # An alias may be discovered in a later, targeted scan after the generic
    # signature check of this same extensionless regular file already ran.
    db.execute("""UPDATE nodes SET semantic_status='pending'
                  WHERE path=? AND root=? AND kind='file' AND format IS NOT 'safetensors'""",
               (target, root))


def matches_alias(alias, target):
    return _link_target(alias, os.lstat(alias)) == target


def pending_batches(db, limit):
    """Let newly read manifests affect the same batch, keeping explicit interest first."""
    def select():
        return db.execute("""
            SELECT n.*, (SELECT MIN(source) FROM edges
                         WHERE relation='safetensors_alias' AND target=n.path) AS safetensors_alias
            FROM nodes n WHERE kind='file' AND semantic_status='pending'
            ORDER BY interest_ns DESC,
              CASE WHEN instr(path, ?) THEN 0
                   WHEN path IN (SELECT json_extract(evidence,'$.blob_path') FROM edges
                                 WHERE relation='ollama_blob')
                     OR path IN (SELECT target FROM edges WHERE relation='safetensors_alias') THEN 1
                   WHEN instr(path, ?) OR category IN ('model_candidate','inference_engine_candidate')
                        OR name='config.json' THEN 2
                   WHEN size >= 67108864 THEN 3 ELSE 4 END,
              max(atime_ns,birth_ns,mtime_ns) DESC,path LIMIT ?
            """, (os.sep + "manifests" + os.sep, os.sep + "blobs" + os.sep, limit)).fetchall()

    rows = select()
    manifests = [row for row in rows if "manifests" in row["path"] and is_manifest(Path(row["path"]))]
    if manifests and len(manifests) < len(rows):
        del rows
        yield manifests
        attempted = {row["path"] for row in manifests}
        # A stale manifest remains pending; do not retry it in this call.
        rows = [row for row in select() if row["path"] not in attempted][:limit - len(attempted)]
    yield rows


def ollama_summary(db):
    """Account for indexed regular files, never for unverified manifest sizes."""
    row = db.execute("""
        WITH refs AS (
            SELECT e.source,b.path,b.dev,b.ino,b.size
            FROM edges e JOIN nodes m ON m.path=e.source
            LEFT JOIN nodes b ON b.path=json_extract(e.evidence,'$.blob_path')
                AND b.root=m.root AND b.kind='file'
            WHERE e.relation='ollama_blob'
        ), blobs AS (
            SELECT MAX(size) AS bytes FROM refs WHERE path IS NOT NULL
            GROUP BY dev, CASE WHEN dev IS NULL OR dev='' OR ino IS NULL OR ino IN ('','0')
                THEN path ELSE ino END
        )
        SELECT COUNT(DISTINCT source) AS manifests, COUNT(*) AS references_count,
               COUNT(*)-COUNT(path) AS unresolved_references,
               (SELECT COUNT(*) FROM blobs) AS unique_blobs,
               (SELECT COALESCE(SUM(bytes),0) FROM blobs) AS unique_file_bytes
        FROM refs
        """).fetchone()
    return dict(row)
