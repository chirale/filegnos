"""Persistent checkpoints; the portable backend enumerates metadata on refresh."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import stat
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from . import ai, code_context, engines, source_groups, usage
from .paths import canonical, resolve_exclusions, within
from .semantic import MAX_PARSE_BYTES, VERSION, enrich_file, quick_classify
from .state import prepare_database, state_directory, validate_database


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def fingerprint(info):
    return (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_dev,
            info.st_ino, info.st_mode, info.st_nlink)


class Index:
    """One SQLite database, many nonoverlapping roots. Queries never read contents."""

    def __init__(self, db_path=None, *, read_only=False, existing=False):
        self.read_only = read_only
        self.path = canonical(state_directory() / "index.sqlite" if db_path is None else db_path)
        self.lock = threading.RLock()
        if read_only or existing:
            # The service has initialized the index. Neither a reader nor a
            # user-triggered scan should create, repair or migrate its files.
            validate_database(Path(self.path))
            mode = "ro" if read_only else "rw"
            uri = Path(self.path).as_uri() + "?mode=" + mode
            self.db = sqlite3.connect(uri, uri=True, isolation_level=None if read_only else "",
                                      check_same_thread=False)
            self.db.row_factory = sqlite3.Row
            if read_only:
                return
            try:
                self.db.execute("PRAGMA foreign_keys=ON")
                schema = self.db.execute("PRAGMA user_version").fetchone()[0]
                version = self.db.execute("SELECT value FROM settings WHERE key='extractor_version'").fetchone()
                if schema != 1 or not version or version[0] != str(VERSION):
                    raise ValueError("Incompatible index. Restart the service with this version of Filegnos.")
            except BaseException:
                self.db.close()
                raise
            return
        prepare_database(Path(self.path))
        self.db = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        try:
            self._initialize_writer()
        except BaseException:
            self.db.close()
            raise

    def _initialize_writer(self):
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=30000")
        self.db.execute("PRAGMA foreign_keys=ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
            raise ValueError(f"Unsupported index schema {version}")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS roots (
            path TEXT PRIMARY KEY, generation INTEGER NOT NULL DEFAULT 0,
            scanned_ns INTEGER, complete INTEGER NOT NULL DEFAULT 0,
            errors TEXT NOT NULL DEFAULT '[]', stats TEXT NOT NULL DEFAULT '{}');
          CREATE TABLE IF NOT EXISTS nodes (
            path TEXT PRIMARY KEY, root TEXT NOT NULL REFERENCES roots(path),
            parent TEXT, name TEXT NOT NULL, kind TEXT NOT NULL,
            size INTEGER NOT NULL, allocated INTEGER, tree_size INTEGER NOT NULL,
            mtime_ns INTEGER, ctime_ns INTEGER, atime_ns INTEGER, birth_ns INTEGER,
            dev TEXT, ino TEXT, mode INTEGER, nlink INTEGER,
            category TEXT, format TEXT, confidence REAL, evidence TEXT,
            quick TEXT NOT NULL, details TEXT NOT NULL DEFAULT '{}',
            semantic_status TEXT NOT NULL DEFAULT 'pending', generation INTEGER,
            interest_ns INTEGER NOT NULL DEFAULT 0);
          CREATE INDEX IF NOT EXISTS node_parent ON nodes(parent);
          CREATE INDEX IF NOT EXISTS node_root ON nodes(root);
          CREATE INDEX IF NOT EXISTS node_category ON nodes(category);
          CREATE INDEX IF NOT EXISTS node_program_names ON nodes(lower(name), path)
            WHERE kind='file' AND category IN ('inference_engine_candidate','program','program_candidate');
          CREATE INDEX IF NOT EXISTS node_code_markers ON nodes(parent, path)
            WHERE kind='file' AND (category='manifest' OR lower(name)='pyvenv.cfg');
          CREATE INDEX IF NOT EXISTS node_pending ON nodes(semantic_status,kind);
          CREATE TABLE IF NOT EXISTS edges (
            source TEXT NOT NULL REFERENCES nodes(path) ON DELETE CASCADE,
            relation TEXT NOT NULL, target TEXT NOT NULL, evidence TEXT);
          CREATE INDEX IF NOT EXISTS edge_source ON edges(source);
          CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        # Opening an existing index for a CLI query must not wait for a writer.
        if version == 0:
            self.db.execute("PRAGMA user_version=1")
        # During prototype development older v1 checkpoints may lack this column.
        if "interest_ns" not in {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}:
            self.db.execute("ALTER TABLE nodes ADD COLUMN interest_ns INTEGER NOT NULL DEFAULT 0")
        ai.initialize(self.db)
        with self.db:
            version_row = self.db.execute("SELECT value FROM settings WHERE key='extractor_version'").fetchone()
            if version_row is None or version_row[0] != str(VERSION):
                # The inventory survives extractor upgrades; derived facts do not.
                if version_row is not None and version_row[0] == "1":
                    # Recompute the two changed filename rules from saved metadata.
                    candidates = self.db.execute("""SELECT path,mode,size FROM nodes WHERE kind='file'
                        AND (name LIKE '%.onnx' OR name LIKE '%.pth')""").fetchall()
                    self.db.executemany("UPDATE nodes SET quick=? WHERE path=?", (
                        (json.dumps(quick_classify(path, "file", mode, size)), path)
                        for path, mode, size in candidates))
                self.db.execute("UPDATE nodes SET semantic_status='pending',details='{}', "
                                "category=json_extract(quick,'$.category'),format=json_extract(quick,'$.format'), "
                                "confidence=json_extract(quick,'$.confidence'),evidence=json_extract(quick,'$.evidence') "
                                "WHERE kind='file'")
                self.db.execute("DELETE FROM edges WHERE relation!='safetensors_alias'")
                self.db.execute("INSERT OR REPLACE INTO settings VALUES('extractor_version',?)", (str(VERSION),))

            engines.refresh_catalog(self.db)

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextmanager
    def _snapshot(self):
        """Pin related SELECTs to one checkpoint, even with another SQLite writer."""
        with self.lock:
            self.db.execute("SAVEPOINT checkpoint_read")
            try:
                yield
            finally:
                self.db.execute("RELEASE checkpoint_read")

    def _excluded(self, path):
        state = os.path.dirname(self.path)
        return (path in {self.path, self.path + "-wal", self.path + "-shm", self.path + "-journal"}
                or (os.path.basename(state) == ".filegnos" and within(path, state)))

    def _no_link_ancestors(self, path, root):
        current = path
        while within(current, root):
            try:
                if linked(os.lstat(current)):
                    return False
            except FileNotFoundError:
                pass
            if current == root:
                break
            current = os.path.dirname(current)
        return True

    def _remove_tree(self, path):
        # Parent links avoid SQL LIKE wildcard mistakes in real filenames.
        self.db.execute("""WITH RECURSIVE doomed(path) AS (
          SELECT path FROM nodes WHERE path=? UNION ALL
          SELECT n.path FROM nodes n JOIN doomed d ON n.parent=d.path)
          DELETE FROM nodes WHERE path IN (SELECT path FROM doomed)""", (path,))
        return self.db.execute("SELECT changes()").fetchone()[0]

    def _put(self, path, root, info, generation, children=None):
        old = self.db.execute("SELECT * FROM nodes WHERE path=?", (path,)).fetchone()
        kind = ("symlink" if linked(info) else "directory" if stat.S_ISDIR(info.st_mode)
                else "file" if stat.S_ISREG(info.st_mode) else "other")
        old_fp = None if old is None else (
            old["size"], old["mtime_ns"], old["ctime_ns"], int(old["dev"]),
            int(old["ino"]), old["mode"], old["nlink"])
        size = info.st_size if kind == "file" else 0
        changed = old is None or old_fp != (size, *fingerprint(info)[1:]) or old["kind"] != kind
        if children is None and old and old["kind"] == kind == "directory":
            # A shallow observation cannot disprove a saved project marker.
            quick = json.loads(old["quick"])
        else:
            quick = quick_classify(path, kind, info.st_mode, size, children)
        if changed:
            self.db.execute("DELETE FROM edges WHERE source=?", (path,))
        details = "{}" if changed else old["details"]
        state = ("pending" if kind == "file" else "ready") if changed else old["semantic_status"]
        # A failed identity check (including an alias change) can be transient.
        # Only a fresh observation, not another queue pass, permits a retry.
        if state == "stale":
            state = "pending"
        effective = dict(quick)
        if not changed and kind == "file":
            effective.update({k: v for k, v in json.loads(details).items()
                              if k in {"category", "format", "confidence", "evidence"}})
        allocated = getattr(info, "st_blocks", None)
        allocated = allocated * 512 if allocated is not None and kind == "file" else None
        values = (path, root, None if path == root else os.path.dirname(path),
                  os.path.basename(path) or path, kind, size, allocated,
                  old["tree_size"] if old and old["kind"] == kind == "directory" else size,
                  info.st_mtime_ns, info.st_ctime_ns, info.st_atime_ns, getattr(info, "st_birthtime_ns", 0),
                  str(info.st_dev), str(info.st_ino), info.st_mode, info.st_nlink,
                  effective["category"], effective.get("format"), effective["confidence"],
                  json.dumps(effective["evidence"]), json.dumps(quick), details, state, generation)
        columns = ("path root parent name kind size allocated tree_size mtime_ns ctime_ns "
                   "atime_ns birth_ns dev ino mode nlink category format confidence evidence "
                   "quick details semantic_status generation").split()
        self.db.execute("INSERT INTO nodes (" + ",".join(columns) + ") VALUES ("
                        + ",".join("?" for _ in columns) + ") ON CONFLICT(path) DO UPDATE SET "
                        + ",".join(f"{c}=excluded.{c}" for c in columns[1:]), values)
        return "added" if old is None else "changed" if changed else "unchanged"

    def _totals(self, root, visited=None):
        if visited is None:
            dirs = self.db.execute("SELECT path FROM nodes WHERE root=? AND kind='directory' "
                                   "ORDER BY length(path) DESC", (root,)).fetchall()
            paths = (row[0] for row in dirs)
        else:
            # Include each ancestor once, even when several starts share it.
            paths = sorted(visited, key=len, reverse=True)
        self.db.executemany("UPDATE nodes SET tree_size=(SELECT COALESCE(SUM(tree_size),0) "
                            "FROM nodes WHERE parent=?) WHERE path=? AND kind='directory'",
                            ((path, path) for path in paths))

    def _scan_scope(self, path, requested, exclude, exclude_mount_types, counters, recursive):
        """Resolve a subtree view or adopt smaller checkpoints in this transaction."""
        roots = self.db.execute("SELECT * FROM roots").fetchall()
        previous = next((r for r in roots if within(path, r["path"])), None)
        if requested and previous is None:
            raise ValueError("A full checkpoint is required before targeted refresh")
        root = previous["path"] if previous else path
        adopted = [r for r in roots if r["path"] != root and within(r["path"], root)]
        if adopted and not recursive:
            raise ValueError("Include subdirectories to combine existing scan roots")
        if root != path:
            if ".filegnos" in Path(path).relative_to(root).parts:
                raise ValueError("Cannot scan an index state directory")
            if exclude is not None or exclude_mount_types is not None:
                raise ValueError(f"Change exclusions on the owning root: {root}")
            counters["view"] = path
            counters["mode"] = "targeted"
            requested = requested or [path]
        saved = json.loads(previous["stats"]).get("exclusions", {}) if previous else {}
        if adopted:
            policies = [json.loads(r["stats"]).get("exclusions", {}) for r in adopted]
            saved = {k: sorted({p for policy in policies for p in policy.get(k, [])})
                     for k in ("paths", "mount_types")}
        policy = resolve_exclusions(root, saved, exclude, exclude_mount_types)
        blocked = set(policy["paths"] + policy["mount_paths"])
        if any(within(path, base) for base in blocked):
            raise ValueError(f"Subtree is excluded by the owning root: {root}")
        counters["exclusions"] = policy
        if previous and any(policy[key] != saved.get(key, []) for key in policy):
            # A changed mount table or policy can affect unrelated subtrees.
            if not recursive:
                raise ValueError("Include subdirectories to refresh changed exclusions")
            requested = None
            counters["mode"] = "full"
        generation = 1 + max((r["generation"] for r in adopted),
                             default=previous["generation"] if previous else 0)
        self.db.execute("INSERT OR IGNORE INTO roots(path) VALUES(?)", (root,))
        for child in adopted:
            # Keep cached evidence and links. Enumeration reattaches the old
            # root (parent NULL) when its new parent is visited.
            self.db.execute("UPDATE nodes SET root=? WHERE root=?", (root, child["path"]))
            self.db.execute("DELETE FROM roots WHERE path=?", (child["path"],))
        return root, previous, generation, requested, blocked, {r["path"] for r in adopted}

    def scan(self, root, paths=None, *, exclude=None, exclude_mount_types=None, recursive=True, progress=None):
        """Atomic refresh; unreadable subtrees retain their previous records.

        paths is a caller-supplied change set, not proof of journal completeness.
        Missing directories are reconciled via their closest surviving ancestor.
        A shallow scan lists just one directory and retains saved descendants.
        The optional progress callback receives snapshots of traversal counts.
        Raising a cancellation exception from it rolls back the transaction.
        """
        root = canonical(root)
        started = time.perf_counter()
        root_info = os.lstat(root)
        if linked(root_info) or not stat.S_ISDIR(root_info.st_mode):
            raise ValueError("Scan root must be a real directory, not a link/reparse point")
        if os.path.basename(root) == ".filegnos" or self._excluded(root):
            raise ValueError("Cannot scan the index state directory")
        requested = None if paths is None else [canonical(p) for p in paths]
        if requested is not None and not requested:
            raise ValueError("Changed-path list must not be empty")
        if requested and any(not within(p, root) for p in requested):
            raise ValueError("Changed paths must be within the registered root")
        if requested and not recursive:
            raise ValueError("Changed paths require a recursive scan")
        counters = dict(added=0, changed=0, unchanged=0, deleted=0, enumerated=0,
                        directories=0, errors=[], backend="scandir", mode="targeted" if requested else "full")

        def report():
            progress({"directories": counters["directories"], "enumerated": counters["enumerated"]})

        if progress is not None:
            report()
        with self.lock, self.db:
            # Serialize CLI and background writers before reading root ownership.
            self.db.execute("BEGIN IMMEDIATE")
            root, previous, generation, requested, blocked, adopted_paths = self._scan_scope(
                root, requested, exclude, exclude_mount_types, counters, recursive)
            skipped = set()
            if not recursive:
                counters["mode"] = "shallow"
            if not requested:
                previous_count = self.db.execute("SELECT COUNT(*) FROM nodes WHERE root=?", (root,)).fetchone()[0]
                # Even if an ancestor is now unreadable, honor explicit exclusions.
                for path in blocked:
                    self._remove_tree(path)
            starts = [root]
            if requested:
                starts = []
                for path in requested:
                    if (self._excluded(path) or ".filegnos" in Path(path).relative_to(root).parts[:-1]
                            or any(within(path, base) for base in blocked)):
                        continue
                    # The parent reveals new/deleted entries and directory markers.
                    parent = path if path in (root, counters.get("view")) else os.path.dirname(path)
                    while parent != root and not os.path.isdir(parent):
                        parent = os.path.dirname(parent)
                    if not self._no_link_ancestors(parent, root):
                        raise ValueError("Changed path traverses a link/reparse point")
                    if not recursive:
                        if not self.db.execute("SELECT 1 FROM nodes WHERE path=? AND kind='directory'",
                                               (os.path.dirname(path),)).fetchone():
                            raise ValueError("Scan the parent first or include subdirectories")
                        starts.append(path)
                        continue
                    # Attach a newly created chain to its first indexed ancestor.
                    while parent != root and not self.db.execute(
                            "SELECT 1 FROM nodes WHERE path=? AND kind='directory'", (parent,)).fetchone():
                        parent = os.path.dirname(parent)
                    starts.append(parent)
                starts = [p for p in sorted(set(starts), key=len)
                          if not any(p != q and within(p, q) for q in set(starts))]
            visited = set()
            if requested:
                for start in starts:
                    ancestor = start
                    while ancestor != root:
                        ancestor = os.path.dirname(ancestor)
                        if ancestor in visited:
                            break
                        visited.add(ancestor)
            stack = starts[:]
            counted = set()
            while stack:
                directory = stack.pop()
                if requested or not recursive:
                    visited.add(directory)
                if progress is not None:
                    report()
                try:
                    if not self._no_link_ancestors(directory, root):
                        raise OSError("Directory became a link/reparse point")
                    info = os.lstat(directory)
                    if not stat.S_ISDIR(info.st_mode):
                        raise OSError("Directory changed during enumeration")
                    with os.scandir(directory) as stream:
                        if progress is None:
                            entries = list(stream)
                        else:
                            entries = []
                            for entry in stream:
                                entries.append(entry)
                                if len(entries) % 128 == 0:
                                    report()
                except OSError as exc:
                    if not requested and directory == root and not previous_count:
                        self._put(root, root, root_info, generation)
                        counters["added"] += 1
                    counters["errors"].append({"path": directory, "error": str(exc)})
                    continue
                names = {e.name for e in entries if not blocked or os.path.normcase(e.path) not in blocked}
                result = self._put(directory, root, info, generation, names)
                if directory not in counted:
                    counters[result] += 1
                counters["directories"] += 1
                seen = set()
                old_children = dict(self.db.execute("SELECT path,kind FROM nodes WHERE parent=?", (directory,)))
                for entry in entries:
                    if progress is not None and counters["enumerated"] % 128 == 0:
                        report()
                    path = canonical(entry.path)
                    if path in blocked or self._excluded(path):
                        continue
                    try:
                        # Windows DirEntry's cached find data omits volume/file
                        # identity and nlink; lstat is required for hard links and
                        # consistent content-cache fingerprints.
                        child_info = os.lstat(path) if os.name == "nt" else entry.stat(follow_symlinks=False)
                        is_directory = stat.S_ISDIR(child_info.st_mode) and not linked(child_info)
                        if is_directory and os.path.normcase(entry.name) == ".filegnos":
                            continue
                        seen.add(path)
                        counters["enumerated"] += 1
                        if is_directory:
                            # Insert before traversal so inaccessible directories are visible.
                            if not recursive or old_children.get(path) != "directory":
                                result = self._put(path, root, child_info, generation)
                                counters[result] += 1
                                counted.add(path)
                            if recursive:
                                stack.append(path)
                            else:
                                skipped.add(path)
                        else:
                            # A directory replaced by a file loses its descendants,
                            # but the replacement itself is a change, not a deletion.
                            # An adopted root has no parent in the previous checkpoint.
                            if old_children.get(path) == "directory" or path in adopted_paths:
                                children = self.db.execute("SELECT path FROM nodes WHERE parent=?",
                                                           (path,)).fetchall()
                                for child in children:
                                    counters["deleted"] += self._remove_tree(child[0])
                            result = self._put(path, root, child_info, generation)
                            counters[result] += 1
                    except OSError as exc:
                        seen.add(path)  # Keep the last observation if stat failed.
                        counters["errors"].append({"path": path, "error": str(exc)})
                for missing in old_children.keys() - seen:
                    counters["deleted"] += self._remove_tree(missing)
            for path in adopted_paths:
                if self.db.execute("SELECT 1 FROM nodes WHERE path=? AND parent IS NULL", (path,)).fetchone():
                    if any(within(path, err["path"]) for err in counters["errors"]):
                        raise PermissionError(f"Cannot attach previously indexed subtree: {path}")
                    self._remove_tree(path)  # No longer present, or explicitly excluded.
            ai.refresh_aliases(self.db, root)
            engines.prioritize_metadata(self.db, root)
            if requested or not recursive:
                self._totals(root, visited)
            else:
                self._totals(root)
                final_count = self.db.execute("SELECT COUNT(*) FROM nodes WHERE root=?", (root,)).fetchone()[0]
                counters["deleted"] = previous_count + counters["added"] - final_count
            counters.update(generation=generation, seconds=round(time.perf_counter() - started, 6),
                            root=root, content_reads=0)
            errors = counters["errors"]
            if not recursive:
                counters["skipped_directories"] = len(skipped)
                directory = starts[0]
                if previous and not previous["complete"]:
                    # Preserve gaps in untouched branches, including earlier
                    # access failures below directories we did not enter.
                    def unresolved(path):
                        if path == directory:
                            return False
                        if not within(path, directory) or not counters["directories"]:
                            return True
                        child = os.path.relpath(path, directory).split(os.sep, 1)[0]
                        return os.path.join(directory, child) in skipped

                    errors = [e for e in json.loads(previous["errors"]) if unresolved(e["path"])] + errors
                if skipped:
                    # One gap per listing keeps status bounded on wide trees.
                    errors = errors + [{"path": directory, "shallow": True, "generation": generation,
                                        "error": "Subdirectories omitted by shallow scan"}]
            elif requested and previous and not previous["complete"]:
                errors = [e for e in json.loads(previous["errors"])
                          if not any(within(e["path"], start) for start in starts)] + errors
            complete = not errors
            self.db.execute("UPDATE roots SET generation=?,scanned_ns=?,complete=?,errors=?,stats=? WHERE path=?",
                            (generation, time.time_ns(), complete, json.dumps(errors), json.dumps(counters), root))
            if progress is not None:
                report()
        return counters

    def prioritize(self, path):
        """Promote pending work for a subtree selected by the terminal user."""
        with self.lock, self.db:
            self.db.execute("""WITH RECURSIVE selected(path) AS (
                SELECT path FROM nodes WHERE path=? UNION ALL
                SELECT n.path FROM nodes n JOIN selected s ON n.parent=s.path)
                UPDATE nodes SET interest_ns=? WHERE path IN (SELECT path FROM selected)""",
                (canonical(path), time.time_ns()))

    def _extract(self, row, max_bytes):
        expected = (row["size"], row["mtime_ns"], row["ctime_ns"], int(row["dev"]),
                    int(row["ino"]), row["mode"], row["nlink"])
        result = None
        try:
            alias = None
            if row["safetensors_chain"]:
                alias, via = json.loads(row["safetensors_chain"])
                chain = [alias, *(via or [])]
                links = ai.alias_state(chain, row["path"], row["root"])
                if not links:
                    return None, 0
            before = os.lstat(row["path"])
            if fingerprint(before) != expected or linked(before):
                return None, 0
            # The extractor checks all path components itself. Repeating that
            # check here made metadata I/O dominate bounded content analysis.
            result = enrich_file(row["path"], max_bytes=max_bytes, safetensors_alias=alias,
                                 ollama_config=bool(row["ollama_config"]))
            if (fingerprint(os.lstat(row["path"])) != expected
                    or alias and ai.alias_state(chain, row["path"], row["root"]) != links):
                return None, result.get("bytes_read", 0)
        except OSError:
            return None, result.get("bytes_read", 0) if result else 0
        return result, result.get("bytes_read", 0)

    def enrich(self, limit=100, max_bytes=262144, retry=False, *, progress=None):
        if type(limit) is not int or not 0 <= limit <= 100000:
            raise ValueError("limit must be between 0 and 100000")
        if type(max_bytes) is not int or not 64 <= max_bytes <= MAX_PARSE_BYTES:
            raise ValueError(f"max_bytes must be between 64 and {MAX_PARSE_BYTES}")
        stats = dict(processed=0, bytes_read=0, ready=0, skipped=0, error=0, stale=0)
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if retry:
                self.db.execute("UPDATE nodes SET semantic_status='pending' "
                                "WHERE kind='file' AND semantic_status IN ('skipped','error')")
            def extracted():
                # Bound in-flight reads and preserve selected priority order.
                with ThreadPoolExecutor(max_workers=4, thread_name_prefix="filegnos") as pool:
                    for rows in ai.pending_batches(self.db, limit):
                        for start in range(0, len(rows), 32):
                            batch = rows[start:start + 32]
                            yield from zip(batch, pool.map(lambda row: self._extract(row, max_bytes), batch))
            for row, (result, bytes_read) in extracted():
                if progress is not None:
                    progress(stats["processed"] + stats["stale"])
                stats["bytes_read"] += bytes_read
                if result is None:
                    stats["stale"] += 1
                    self.db.execute("UPDATE nodes SET semantic_status='stale' WHERE path=?", (row["path"],))
                    continue
                state = result.get("status", "ready")
                result["extractor_version"] = VERSION
                result["observed_ns"] = time.time_ns()
                if state not in {"ready", "skipped", "error"}:
                    state = "error"
                effective = json.loads(row["quick"])
                effective.update({k: v for k, v in result.items()
                                  if k in {"category", "format", "confidence", "evidence"}})
                # Retrying bounded metadata extraction on an unchanged, large
                # GGUF must not discard a separate, expensive model comparison.
                if (row["category"] == effective["category"] == "model"
                        and row["format"] == effective.get("format")):
                    prior = json.loads(row["details"]).get("metadata", {})
                    for field in ("layout", "storage", "comparison"):
                        if field in prior:
                            result["metadata"][field] = prior[field]
                    if prior.get("layout", {}).get("layout_status") == "incomplete":
                        result["metadata"]["download_status"] = "incomplete"
                self.db.execute("UPDATE nodes SET details=?,semantic_status=?,category=?,format=?,confidence=?,evidence=? WHERE path=?",
                                (json.dumps(result), state, effective["category"], effective.get("format"),
                                 effective["confidence"], json.dumps(effective["evidence"]), row["path"]))
                self.db.execute("DELETE FROM edges WHERE source=?", (row["path"],))
                for edge in result.get("relations", []):
                    self.db.execute("INSERT INTO edges VALUES(?,?,?,?)", (row["path"], edge["relation"],
                                    edge["target"], json.dumps(edge.get("evidence"))))
                    ai.queue_config(self.db, row["root"], edge)
                stats["processed"] += 1
                stats[state] += 1
            if progress is not None:
                progress(stats["processed"] + stats["stale"])
        return stats

    def _row(self, row):
        if row is None:
            return None
        result = dict(row)
        for key in ("evidence", "quick", "details"):
            result[key] = json.loads(result[key])
        return result

    @staticmethod
    def _page(limit, offset):
        if type(limit) is not int or not 1 <= limit <= 1000 or type(offset) is not int or offset < 0:
            raise ValueError("limit must be 1..1000 and offset nonnegative")

    def engines(self, limit=100, offset=0, *, grouped=False):
        """List indexed inference commands and related tools without querying the host."""
        self._page(limit, offset)
        with self._snapshot():
            return engines.commands(self.db, limit, offset, grouped=grouped)

    def models(self, path=None):
        """Return model identity and saved comparisons without opening any weights."""
        from .models import report
        return report(self, path)

    def verify_models(self, path=None, *, compare=False, hash_all=False):
        """Check model layouts and storage, optionally hashing potential duplicates or all models."""
        from .models import verify
        return verify(self, path, compare, hash_all=hash_all)

    def status(self):
        with self._snapshot():
            roots = []
            for row in self.db.execute("SELECT * FROM roots ORDER BY path"):
                r = dict(row)
                r["errors"], r["stats"] = json.loads(r["errors"]), json.loads(r["stats"])
                r["exclusions"] = r["stats"].get("exclusions", {})
                r["complete"] = bool(r["complete"])
                roots.append(r)
            counts = {r[0]: r[1] for r in self.db.execute("SELECT semantic_status,COUNT(*) FROM nodes GROUP BY semantic_status")}
            apparent = self.db.execute("SELECT COALESCE(SUM(size),0) FROM nodes WHERE kind='file'").fetchone()[0]
            unique, allocated, unavailable, unknown = self.db.execute("""
                SELECT COALESCE(SUM(size),0), COALESCE(SUM(allocated),0),
                       COUNT(*)-COUNT(allocated), COUNT(fallback)
                FROM (SELECT MAX(size) AS size, MAX(allocated) AS allocated,
                        CASE WHEN ino IS NULL OR ino IN ('','0') OR dev IS NULL OR dev=''
                             THEN path END AS fallback
                      FROM nodes WHERE kind='file' GROUP BY dev,ino,fallback)""").fetchone()
            return dict(schema_version=1, backend="scandir", native_journal=False, roots=roots,
                        nodes=sum(counts.values()), semantic=counts, apparent_bytes=apparent,
                        unique_file_bytes=unique, unique_allocated_bytes=allocated,
                        unavailable_blocks=unavailable, unknown_identities=unknown,
                        ollama=ai.ollama_summary(self.db),
                        freshness="checkpoint; reconcile to observe external changes")

    def get(self, path):
        with self._snapshot():
            result = self._row(self.db.execute("SELECT * FROM nodes WHERE path=?", (canonical(path),)).fetchone())
            if not result:
                return None
            errors = self.db.execute("SELECT errors FROM roots WHERE path=?", (result["root"],)).fetchone()[0]
            result.update(usage.coverage(result["path"], json.loads(errors), result["kind"], result["generation"])[0])
            return code_context.CodeContext(self.db).annotate(result)

    def usage(self, path, metric="logical-paths", *, limit=None, offset=0):
        """Measure all regular files. Only branch, alias and gap details are paged."""
        self._page(1 if limit is None else limit, offset)
        with self._snapshot():
            return usage.aggregate(self.db, canonical(path), metric, limit, offset)

    def children(self, path, limit=100, offset=0, *, metric="logical-paths"):
        self._page(limit, offset)
        path = canonical(path)
        with self._snapshot():
            if metric == "logical-paths":
                # Preserve the fast path for the default browser view.
                rows = [self._row(r) for r in self.db.execute("SELECT * FROM nodes WHERE parent=? "
                        "ORDER BY tree_size DESC,name LIMIT ? OFFSET ?", (path, limit, offset))]
                if rows:
                    errors = json.loads(self.db.execute("SELECT errors FROM roots WHERE path=?",
                                                        (rows[0]["root"],)).fetchone()[0])
                    for row in rows:
                        row.update(metric=metric, usage_bytes=row["tree_size"],
                                   **usage.coverage(row["path"], errors, row["kind"], row["generation"])[0])
                return rows
            rows = []
            for branch in usage.aggregate(self.db, path, metric, limit, offset, children_only=True):
                row = self._row(self.db.execute("SELECT * FROM nodes WHERE path=?", (branch["path"],)).fetchone())
                row.update(metric=metric, usage_bytes=branch.pop("bytes"), **branch)
                rows.append(row)
            return rows

    def search(self, query="", category=None, limit=100, offset=0, *,
               language=None, repository=None, manifest=None, venv=None,
               cache=None, dependency=None, summary=False, model_order=False):
        self._page(limit, offset)
        if not isinstance(query, str) or len(query) > 4096:
            raise ValueError("query must be a string of at most 4096 characters")
        with self._snapshot():
            return code_context.search(
                self, query, category, limit, offset, language, summary, model_order,
                repository=canonical(repository) if repository is not None else None,
                manifest=canonical(manifest) if manifest is not None else None,
                venv=venv, cache=cache, dependency=dependency)

    def source_groups(self, limit=100, offset=0, *, kind=None, group=None):
        """Page source owners or the files belonging to one returned group."""
        self._page(limit, offset)
        with self._snapshot():
            return source_groups.browse(self.db, limit, offset, kind, group)

    def relations(self, path, limit=100, offset=0):
        self._page(limit, offset)
        with self.lock:
            rows = self.db.execute("""
                SELECT e.*, b.path AS file FROM edges e JOIN nodes m ON m.path=e.source
                LEFT JOIN nodes b ON b.path=CASE WHEN e.relation='ollama_blob'
                    THEN json_extract(e.evidence,'$.blob_path') END AND b.root=m.root AND b.kind='file'
                WHERE e.source=? ORDER BY e.relation,e.target,e.rowid LIMIT ? OFFSET ?
                """, (canonical(path), limit, offset))
            result = []
            for row in rows:
                edge = dict(row, evidence=json.loads(row["evidence"]))
                if edge["relation"] != "ollama_blob":
                    del edge["file"]
                result.append(edge)
            return result

    def context(self, path, max_bytes=8192, limit=100):
        """A bounded context map, with symbolic imports rather than resolved calls.

        Selection favors manifests, models and source; this is not PageRank.
        The byte budget applies to this result's compact ASCII JSON encoding.
        """
        self._page(limit, 0)
        if type(max_bytes) is not int or not 512 <= max_bytes <= 1024 * 1024:
            raise ValueError("max_bytes must be between 512 and 1048576")
        path = canonical(path)
        with self._snapshot():
            node = self.db.execute("SELECT root FROM nodes WHERE path=?", (path,)).fetchone()
            if node is None:
                raise ValueError("Path is not indexed")
            checkpoint = self.db.execute("SELECT generation,complete FROM roots WHERE path=?", (node[0],)).fetchone()
            # Keep the selected subtree in the outer loop. Otherwise SQLite
            # can scan the entire path index even for a single-file map.
            rows = self.db.execute("""WITH RECURSIVE selected(path) AS (
                SELECT path FROM nodes WHERE path=? UNION ALL
                SELECT n.path FROM nodes n JOIN selected s ON n.parent=s.path)
                SELECT n.* FROM selected s CROSS JOIN nodes n ON n.path=s.path
                ORDER BY CASE category WHEN 'repository' THEN 0 WHEN 'project' THEN 0
                    WHEN 'manifest' THEN 1 WHEN 'model' THEN 2 WHEN 'model_candidate' THEN 2
                    WHEN 'inference_engine_candidate' THEN 2 WHEN 'source' THEN 3 ELSE 4 END,
                    tree_size DESC,n.path LIMIT ?""", (path, limit + 1)).fetchall()
            result = dict(schema_version=1, path=path, generation=checkpoint[0],
                          coverage_complete=bool(checkpoint[1]), truncated=len(rows) > limit,
                          selection="category then apparent size; imports are symbolic", nodes=[])
            def encoded_size():
                return len(json.dumps(result, ensure_ascii=True, separators=(",", ":")).encode("ascii"))
            if encoded_size() > max_bytes:
                raise ValueError("Byte budget is too small for the context header")
            for row in rows[:limit]:
                details = json.loads(row["details"])
                symbols, edges = details.get("symbols", []), details.get("relations", [])
                item = dict(path=os.path.relpath(row["path"], path), kind=row["kind"],
                            category=row["category"], format=row["format"], bytes=row["tree_size"],
                            semantic_status=row["semantic_status"], confidence=row["confidence"],
                            evidence=json.loads(row["evidence"]))
                if symbols:
                    item["symbols"] = symbols[:8]
                if edges:
                    item["relations"] = edges[:8]
                if len(symbols) > 8 or len(edges) > 8:
                    item["details_truncated"] = True
                result["nodes"].append(item)
                if encoded_size() > max_bytes:
                    result["nodes"].pop()
                    result["truncated"] = True
            return result
