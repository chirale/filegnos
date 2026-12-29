"""Explicit model inspection and comparisons, separate from bounded enrichment."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import time

from . import engines
from .core import fingerprint, linked
from .extents import extent_info
from .paths import canonical, within
from .semantic import _fingerprint, _private_name
from .tensor_layout import read_layout


def _rows(index, path):
    root = canonical(path) if path is not None else None
    if root and not index.db.execute("SELECT 1 FROM nodes WHERE path=?", (root,)).fetchone():
        raise ValueError("Path is not indexed. Run scan first.")
    rows = index.db.execute("SELECT * FROM nodes WHERE category='model' AND kind='file' ORDER BY path")
    return [r for r in rows if not root or within(r["path"], root)]


def _identity(row):
    if row["dev"] and row["ino"] and row["ino"] != "0":
        return row["dev"], row["ino"]
    return row["path"]


def _check_path(row):
    path = Path(row["path"])
    if not row["dev"] or not row["ino"] or row["ino"] == "0":
        raise OSError("Unverifiable file identity")
    if _private_name(path) or any(linked(os.lstat(p)) for p in reversed(path.parents)):
        raise OSError("Unsafe path")
    info = os.lstat(path)
    expected = (row["size"], row["mtime_ns"], row["ctime_ns"], int(row["dev"]),
                int(row["ino"]), row["mode"], row["nlink"])
    if not stat.S_ISREG(info.st_mode) or linked(info) or fingerprint(info) != expected:
        raise OSError("File changed")
    return info


@contextmanager
def _open(row):
    before = _check_path(row)
    flags = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
             | getattr(os, "O_BINARY", 0))
    with os.fdopen(os.open(row["path"], flags), "rb") as stream:
        if _fingerprint(os.fstat(stream.fileno())) != _fingerprint(before):
            raise OSError("File replaced")
        yield stream
        if _fingerprint(os.fstat(stream.fileno())) != _fingerprint(before):
            raise OSError("File changed")
    _check_path(row)


def _digest(records):
    # The encoded structure includes name, type, shape and length, never the
    # address, serialization order, alignment padding or metadata.
    return hashlib.sha256(json.dumps(sorted(records), separators=(",", ":")).encode()).hexdigest()


def _hash_stream(stream, size, tensors):
    """Hash the container and each validated tensor in a single forward pass."""
    stream.seek(0)
    whole = hashlib.sha256()
    block = memoryview(bytearray(4 * 1024 * 1024))
    records = []
    position = 0

    def consume(end, tensor=None):
        nonlocal position
        while position < end:
            n = stream.readinto(block[:min(len(block), end - position)])
            if not n:
                raise OSError("Unexpected end of file")
            whole.update(block[:n])
            if tensor is not None:
                tensor.update(block[:n])
            position += n

    for name, dtype, shape, start, length in tensors:
        consume(start)
        payload = hashlib.sha256()
        consume(start + length, payload)
        records.append((name, dtype, shape, length, payload.hexdigest()))
    consume(size)
    return dict(sha256=whole.hexdigest(), tensor_sha256=_digest(records) if records else None)


def _inspect(row, observed_ns):
    with _open(row) as stream:
        layout, tensors = read_layout(stream, row["format"], row["size"])
        storage = extent_info(stream.fileno(), row["size"])
        storage["observed_ns"] = observed_ns
    if layout.get("tensor_bytes"):
        layout["schema_sha256"] = _digest((n, d, s, length) for n, d, s, _, length in tensors)
    return dict(layout=layout, storage=storage)


def _compare(item):
    row, evidence = item
    try:
        # Keep only compact schemas between passes, even for large collections.
        with _open(row) as stream:
            layout, tensors = read_layout(stream, row["format"], row["size"])
            if layout["layout_status"] != evidence["layout"]["layout_status"]:
                raise OSError("Layout changed")
            evidence["comparison"] = _hash_stream(
                stream, row["size"], tensors if layout.get("tensor_bytes") else [])
    except OSError:
        return None
    return row["size"]


def _prepare(rows, stats, compare, hash_all):
    observations = {}
    observed_ns = time.time_ns()
    sizes, schemas = Counter(), Counter()
    for row in rows:
        key = _identity(row)
        if key in observations or row["semantic_status"] == "stale":
            continue
        try:
            evidence = _inspect(row, observed_ns)
        except OSError:
            observations[key] = None
            continue
        layout = evidence["layout"]
        stats["header_bytes"] += layout["header_bytes"]
        saved = json.loads(row["details"]).get("metadata", {})
        # A newly reported framework declaration does not change any tensor
        # ranges. Preserve existing file and tensor digests across that upgrade.
        previous = saved.get("layout", {})
        if "framework_claim" in layout and "framework_claim" not in previous:
            previous = dict(previous, framework_claim=layout["framework_claim"])
        if saved.get("comparison") and previous == layout:
            evidence["comparison"] = saved["comparison"]
        observations[key] = (row, evidence)
        sizes[row["size"]] += 1
        schemas[layout.get("schema_sha256")] += 1
    if compare or hash_all:
        candidates = []
        for item in observations.values():
            if item is None:
                continue
            row, evidence = item
            schema = evidence["layout"].get("schema_sha256")
            if hash_all or sizes[row["size"]] > 1 or (schema and schemas[schema] > 1):
                if "comparison" in evidence:
                    stats["hashes_reused"] += 1
                else:
                    candidates.append(item)
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="model-hash") as pool:
            for (row, evidence), size in zip(candidates, pool.map(_compare, candidates)):
                stats["header_bytes"] += evidence["layout"]["header_bytes"]
                if size is None:
                    observations[_identity(row)] = None
                else:
                    stats["hashed_files"] += 1
                    stats["hashed_bytes"] += size
    return observations


def verify(index, path, compare, *, hash_all=False):
    if index.read_only:
        raise ValueError("Model verification requires a writable index")
    stats = dict(verified_paths=0, stale=0, concurrent_updates=0, header_bytes=0,
                 hashed_files=0, hashed_bytes=0, hashes_reused=0)
    with index._snapshot():
        rows = _rows(index, path)
    # Never hold a SQLite transaction open while streaming large weights.
    observations = _prepare(rows, stats, compare, hash_all)
    with index.lock, index.db:
        index.db.execute("BEGIN IMMEDIATE")
        for row in rows:
            current = index.db.execute("SELECT * FROM nodes WHERE path=?", (row["path"],)).fetchone()
            if current != row:
                stats["concurrent_updates"] += 1
                continue
            result = observations.get(_identity(row))
            try:
                if result and row["semantic_status"] != "stale":
                    _check_path(row)
                else:
                    result = None
            except OSError:
                result = None
            details = json.loads(row["details"])
            meta = details.setdefault("metadata", {})
            for field in ("layout", "comparison", "storage"):
                meta.pop(field, None)
            state = row["semantic_status"]
            if result:
                meta.update(result[1])
                if meta["layout"]["layout_status"] == "incomplete":
                    meta["download_status"] = "incomplete"
                stats["verified_paths"] += 1
            else:
                state = "stale"
                stats["stale"] += 1
            index.db.execute("UPDATE nodes SET details=?,semantic_status=? WHERE path=?",
                             (json.dumps(details), state, row["path"]))
    return dict(report(index, path), verification=stats)


def _files(index, rows):
    identities = defaultdict(list)
    for row in rows:
        node = index._row(row)
        meta = node["details"].get("metadata", {}) if row["semantic_status"] not in {"pending", "stale"} else {}
        identities[_identity(row)].append(dict(
            path=row["path"], size=row["size"], format=row["format"], semantic_status=row["semantic_status"],
            layout=meta.get("layout", {}), storage=meta.get("storage", {}), comparison=meta.get("comparison", {}),
            **engines.model_identity(index.db, node)))
    for entries in identities.values():
        entries.sort(key=lambda f: (f["semantic_status"] in {"stale", "pending"}, f["source"] != "installed",
                                   not f["comparison"], not f["layout"]))
        yield dict(entries[0], hard_links=[f["path"] for f in entries[1:]])


def _installed_tags(group):
    return sorted({tag for f in group if f["source"] == "installed" for tag in f["tags"]})


def _installed_weight(file):
    return (file["source"] == "installed" and file["role"] == "weights"
            and file["download_status"] != "incomplete"
            and file["layout"].get("layout_status") != "invalid")


def _architecture_totals(files):
    totals = {}
    for file in files:
        group = totals.setdefault(file["architecture"] or "unknown", dict(
            files=0, logical_bytes=0, installed_weights=0, installed_weight_bytes=0,
            incomplete=0, incomplete_bytes=0))
        group["files"] += 1
        group["logical_bytes"] += file["size"]
        if _installed_weight(file):
            group["installed_weights"] += 1
            group["installed_weight_bytes"] += file["size"]
        if file["download_status"] == "incomplete":
            group["incomplete"] += 1
            group["incomplete_bytes"] += file["size"]
    return totals


def report(index, path):
    with index._snapshot():
        rows = _rows(index, path)
        files = list(_files(index, rows))
    binaries, tensors, extents = defaultdict(list), defaultdict(list), defaultdict(list)
    for file in files:
        hashes = file["comparison"]
        storage = file["storage"]
        if hashes.get("sha256"):
            binaries[hashes["sha256"]].append(file)
        if hashes.get("tensor_sha256") and file["download_status"] != "incomplete":
            tensors[hashes["tensor_sha256"]].append(file)
        if storage.get("layout_id"):
            extents[storage["observed_ns"], storage["layout_id"]].append(file["path"])
    duplicates = [dict(sha256=digest, paths=[f["path"] for f in group], installed_tags=_installed_tags(group),
                       logical_extra_bytes=(len(group) - 1) * group[0]["size"])
                  for digest, group in binaries.items() if len(group) > 1]
    equivalent = [dict(tensor_sha256=digest, paths=[f["path"] for f in group], installed_tags=_installed_tags(group))
                  for digest, group in tensors.items() if len({f["comparison"]["sha256"] for f in group}) > 1]
    shared = [dict(paths=paths, observed_ns=key[0]) for key, paths in extents.items() if len(paths) > 1]
    installed = [f for f in files if _installed_weight(f)]
    summary = dict(path_count=len(rows), unique_files=len(files), logical_bytes=sum(f["size"] for f in files),
                   unknown_identities=sum(isinstance(_identity(row), str) for row in rows),
                   source_counts=Counter(f["source"] for f in files), role_counts=Counter(f["role"] for f in files),
                   layout_counts=Counter(f["layout"].get("layout_status", "unchecked") for f in files),
                   installed_weights=len(installed), installed_weight_bytes=sum(f["size"] for f in installed),
                   by_architecture=_architecture_totals(files),
                   compared_files=sum(len(group) for group in binaries.values()),
                   incomplete=sum(f["download_status"] == "incomplete" for f in files),
                   binary_duplicate_groups=len(duplicates), equivalent_weight_groups=len(equivalent),
                   shared_extent_groups=len(shared), reclaimable_bytes=None,
                   logical_duplicate_bytes=sum(g["logical_extra_bytes"] for g in duplicates))
    return dict(summary=summary, files=files, binary_duplicates=duplicates,
                equivalent_weights=equivalent, shared_extents=shared)
