"""Model store hints and bounded, local Ollama manifest evidence."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat

from .paths import within


MAX_ALIAS_HOPS = 40
MAX_CONFIG_BYTES = 64 * 1024


def initialize(db):
    db.execute("""CREATE INDEX IF NOT EXISTS safetensors_links ON nodes(root, path)
                  WHERE kind='symlink' AND lower(name) GLOB '*.safetensors'""")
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
            if match and match[1] != "config":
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


def _link_info(path, root):
    """Check directories from the top down before inspecting a link itself."""
    if not within(path, root):
        return None
    for parent in reversed(Path(path).parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            return None
    info = os.lstat(path)
    return info if stat.S_ISLNK(info.st_mode) else None


def _resolve_alias(db, alias, root):
    """Resolve only indexed links in this root. Never open a link or its referent."""
    path, links = alias, []
    while path and within(path, root) and path not in links:
        # A link-only refresh cannot establish that a stale blob is safe to retry.
        node = db.execute("""SELECT kind,dev,ino,mtime_ns,ctime_ns FROM nodes
                             WHERE path=? AND root=? AND semantic_status!='stale'""", (path, root)).fetchone()
        if not node:
            return None
        if node["kind"] == "file":
            return (path, links[1:]) if not Path(path).suffix else None
        if node["kind"] != "symlink" or len(links) >= MAX_ALIAS_HOPS:
            return None
        info = _link_info(path, root)
        if not info or (str(info.st_dev), str(info.st_ino), info.st_mtime_ns, info.st_ctime_ns) != tuple(node)[1:]:
            return None
        links.append(path)
        path = _link_target(path, info)
    return None


def refresh_aliases(db, root):
    """An intermediate can change in a different subtree from both endpoints."""
    aliases = db.execute("""SELECT path FROM nodes WHERE root=? AND kind='symlink'
                            AND lower(name) GLOB '*.safetensors'""", (root,))
    for (alias,) in aliases:
        try:
            resolved = _resolve_alias(db, alias, root)
        except (OSError, ValueError):
            resolved = None
        old = db.execute("SELECT target,evidence FROM edges WHERE source=? AND relation='safetensors_alias'",
                         (alias,)).fetchone()
        if resolved:
            target, via = resolved
            hint = "alias:extension:.safetensors"
            evidence = json.dumps(dict(hint=hint, via=via) if via else hint)
            if old and tuple(old) == (target, evidence):
                continue
        if old:
            db.execute("DELETE FROM edges WHERE source=? AND relation='safetensors_alias'", (alias,))
        if resolved:
            db.execute("INSERT INTO edges VALUES(?, 'safetensors_alias', ?, ?)", (alias, target, evidence))
            # The target may have already passed a generic signature check.
            db.execute("""UPDATE nodes SET semantic_status='pending'
                          WHERE path=? AND root=? AND kind='file' AND format IS NOT 'safetensors'""",
                       (target, root))


def alias_state(chain, target, root):
    """Verify every recorded hop and return identities for a before/after comparison."""
    if not within(target, root) or not 1 <= len(chain) <= MAX_ALIAS_HOPS:
        return None
    identities = []
    for path, expected in zip(chain, chain[1:] + [target]):
        info = _link_info(path, root)
        if not info or _link_target(path, info) != expected:
            return None
        identities.append((info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns))
    return identities


def queue_config(db, root, edge):
    """A later manifest can identify a blob previously checked only for magic bytes."""
    if edge["relation"] == "ollama_blob" and edge["evidence"]["role"] == "config":
        db.execute("""UPDATE nodes SET semantic_status='pending'
                      WHERE path=? AND root=? AND kind='file' AND size<=?
                      AND semantic_status='ready' AND category='file'
                      AND json_extract(details,'$.metadata.parser') IS NULL""",
                   (edge["evidence"]["blob_path"], root, MAX_CONFIG_BYTES))


def pending_batches(db, limit):
    """Let newly read manifests affect the same batch, keeping explicit interest first."""
    def select():
        return db.execute("""
            SELECT n.*, (SELECT json_array(source, json_extract(evidence, '$.via')) FROM edges
                         WHERE relation='safetensors_alias' AND target=n.path
                         ORDER BY source LIMIT 1) AS safetensors_chain,
                -- Drop column affinity with unary + so SQLite can use the
                -- ollama_target expression index before looking up the manifest.
                EXISTS (SELECT 1 FROM edges e CROSS JOIN nodes m ON m.path=e.source
                        WHERE e.relation='ollama_blob' AND json_extract(e.evidence,'$.blob_path')=+n.path
                        AND json_extract(e.evidence,'$.role')='config' AND m.root=n.root
                        AND m.semantic_status='ready') AS ollama_config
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
    if manifests and len(manifests) < limit:
        del rows
        yield manifests
        # All attempted manifests, including stale ones, have left pending.
        rows = select()[:limit - len(manifests)]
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
