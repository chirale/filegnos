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

from .semantic import MAX_PARSE_BYTES, VERSION, enrich_file, quick_classify


def canonical(path):
    return os.path.normcase(os.path.abspath(os.path.expanduser(os.fspath(path))))


def within(path, root):
    try:
        return os.path.commonpath((path, root)) == root
    except ValueError:
        return False


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def fingerprint(info):
    return (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_dev,
            info.st_ino, info.st_mode, info.st_nlink)


class Index:
    """One SQLite database, many nonoverlapping roots. Queries never read contents."""

    def __init__(self, db_path):
        self.path = canonical(db_path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=30000")
        self.db.execute("PRAGMA foreign_keys=ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
            self.db.close()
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
          CREATE INDEX IF NOT EXISTS node_pending ON nodes(semantic_status,kind);
          CREATE TABLE IF NOT EXISTS edges (
            source TEXT NOT NULL REFERENCES nodes(path) ON DELETE CASCADE,
            relation TEXT NOT NULL, target TEXT NOT NULL, evidence TEXT);
          CREATE INDEX IF NOT EXISTS edge_source ON edges(source);
          CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
          PRAGMA user_version=1;
        """)
        # During prototype development older v1 checkpoints may lack this column.
        if "interest_ns" not in {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}:
            self.db.execute("ALTER TABLE nodes ADD COLUMN interest_ns INTEGER NOT NULL DEFAULT 0")
        with self.db:
            version_row = self.db.execute("SELECT value FROM settings WHERE key='extractor_version'").fetchone()
            if version_row is None or version_row[0] != str(VERSION):
                # The inventory survives extractor upgrades; derived facts do not.
                self.db.execute("UPDATE nodes SET semantic_status='pending',details='{}', "
                                "category=json_extract(quick,'$.category'),format=json_extract(quick,'$.format'), "
                                "confidence=json_extract(quick,'$.confidence'),evidence=json_extract(quick,'$.evidence') "
                                "WHERE kind='file'")
                self.db.execute("DELETE FROM edges")
                self.db.execute("INSERT OR REPLACE INTO settings VALUES('extractor_version',?)", (str(VERSION),))

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _excluded(self, path):
        state = os.path.dirname(self.path)
        return (path in {self.path, self.path + "-wal", self.path + "-shm",
                         self.path + "-journal"}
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
        quick = quick_classify(path, kind, info.st_mode, size, children)
        if old is not None and old["kind"] == "directory" and kind != "directory":
            for child in self.db.execute("SELECT path FROM nodes WHERE parent=?", (path,)).fetchall():
                self._remove_tree(child[0])
        if changed:
            self.db.execute("DELETE FROM edges WHERE source=?", (path,))
        details = "{}" if changed else old["details"]
        state = ("pending" if kind == "file" else "ready") if changed else old["semantic_status"]
        effective = dict(quick)
        if not changed and kind == "file":
            effective.update({k: v for k, v in json.loads(details).items()
                              if k in {"category", "format", "confidence", "evidence"}})
        allocated = getattr(info, "st_blocks", None)
        allocated = allocated * 512 if allocated is not None and kind == "file" else None
        values = (path, root, None if path == root else os.path.dirname(path),
                  os.path.basename(path) or path, kind, size, allocated,
                  size if kind != "directory" else (old["tree_size"] if old else 0),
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

    def _totals(self, root):
        dirs = self.db.execute("SELECT path FROM nodes WHERE root=? AND kind='directory' "
                               "ORDER BY length(path) DESC", (root,)).fetchall()
        for directory in dirs:
            self.db.execute("UPDATE nodes SET tree_size=(SELECT COALESCE(SUM(tree_size),0) "
                            "FROM nodes WHERE parent=?) WHERE path=?", (directory[0], directory[0]))

    def scan(self, root, paths=None):
        """Atomic refresh; unreadable subtrees retain their previous records.

        paths is a caller-supplied change set, not proof of journal completeness.
        Missing directories are reconciled via their closest surviving ancestor.
        """
        root = canonical(root)
        started = time.perf_counter()
        root_info = os.lstat(root)
        if linked(root_info) or not stat.S_ISDIR(root_info.st_mode):
            raise ValueError("Scan root must be a real directory, not a link/reparse point")
        if self._excluded(root):
            raise ValueError("Cannot scan the index state directory")
        requested = None if paths is None else [canonical(p) for p in paths]
        if requested is not None and not requested:
            raise ValueError("Changed-path list must not be empty")
        if requested and any(not within(p, root) for p in requested):
            raise ValueError("Changed paths must be within the registered root")
        counters = dict(added=0, changed=0, unchanged=0, deleted=0, enumerated=0,
                        directories=0, errors=[], backend="scandir", mode="targeted" if requested else "full")
        with self.lock, self.db:
            roots = self.db.execute("SELECT * FROM roots").fetchall()
            previous = next((r for r in roots if r["path"] == root), None)
            if any(r["path"] != root and (within(root, r["path"]) or within(r["path"], root)) for r in roots):
                raise ValueError("Overlapping roots are not supported; use the existing parent root")
            if requested and previous is None:
                raise ValueError("A full checkpoint is required before targeted refresh")
            generation = previous["generation"] + 1 if previous else 1
            previous_count = self.db.execute("SELECT COUNT(*) FROM nodes WHERE root=?", (root,)).fetchone()[0]
            self.db.execute("INSERT OR IGNORE INTO roots(path) VALUES(?)", (root,))
            starts = [root]
            if requested:
                starts = []
                for path in requested:
                    # The parent reveals new/deleted entries and directory markers.
                    parent = root if path == root else os.path.dirname(path)
                    while parent != root and not os.path.isdir(parent):
                        parent = os.path.dirname(parent)
                    if not self._no_link_ancestors(parent, root):
                        raise ValueError("Changed path traverses a link/reparse point")
                    starts.append(parent)
                starts = [p for p in sorted(set(starts), key=len)
                          if not any(p != q and within(p, q) for q in set(starts))]
            stack = starts[:]
            counted = set()
            while stack:
                directory = stack.pop()
                try:
                    if not self._no_link_ancestors(directory, root):
                        raise OSError("Directory became a link/reparse point")
                    info = os.lstat(directory)
                    if not stat.S_ISDIR(info.st_mode):
                        raise OSError("Directory changed during enumeration")
                    with os.scandir(directory) as stream:
                        entries = list(stream)
                except OSError as exc:
                    counters["errors"].append({"path": directory, "error": str(exc)})
                    continue
                names = {e.name for e in entries}
                result = self._put(directory, root, info, generation, names)
                if directory not in counted:
                    counters[result] += 1
                counters["directories"] += 1
                seen = set()
                old_children = {r[0] for r in self.db.execute("SELECT path FROM nodes WHERE parent=?", (directory,))}
                for entry in entries:
                    path = canonical(entry.path)
                    if self._excluded(path):
                        continue
                    seen.add(path)
                    counters["enumerated"] += 1
                    try:
                        # Windows DirEntry's cached find data omits volume/file
                        # identity and nlink; lstat is required for hard links and
                        # consistent content-cache fingerprints.
                        child_info = os.lstat(path) if os.name == "nt" else entry.stat(follow_symlinks=False)
                        if stat.S_ISDIR(child_info.st_mode) and not linked(child_info):
                            # Insert before traversal so inaccessible directories are visible.
                            if path not in old_children:
                                self._put(path, root, child_info, generation)
                                counters["added"] += 1
                                counted.add(path)
                            stack.append(path)
                        else:
                            result = self._put(path, root, child_info, generation)
                            counters[result] += 1
                    except OSError as exc:
                        counters["errors"].append({"path": path, "error": str(exc)})
                for missing in old_children - seen:
                    counters["deleted"] += self._remove_tree(missing)
            self._totals(root)
            final_count = self.db.execute("SELECT COUNT(*) FROM nodes WHERE root=?", (root,)).fetchone()[0]
            counters["deleted"] = previous_count + counters["added"] - final_count
            counters.update(generation=generation, seconds=round(time.perf_counter() - started, 6),
                            root=root, content_reads=0)
            complete = not counters["errors"] and (not requested or bool(previous["complete"]))
            errors = counters["errors"]
            if requested and previous and not previous["complete"]:
                errors = json.loads(previous["errors"]) + errors
            self.db.execute("UPDATE roots SET generation=?,scanned_ns=?,complete=?,errors=?,stats=? WHERE path=?",
                            (generation, time.time_ns(), complete, json.dumps(errors), json.dumps(counters), root))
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
            before = os.lstat(row["path"])
            if fingerprint(before) != expected or linked(before):
                return None, 0
            # The extractor checks all path components itself. Repeating that
            # check here made metadata I/O dominate bounded content analysis.
            result = enrich_file(row["path"], max_bytes=max_bytes)
            if fingerprint(os.lstat(row["path"])) != expected:
                return None, result.get("bytes_read", 0)
        except OSError:
            return None, result.get("bytes_read", 0) if result else 0
        return result, result.get("bytes_read", 0)

    def enrich(self, limit=100, max_bytes=262144, retry=False):
        if type(limit) is not int or not 0 <= limit <= 100000:
            raise ValueError("limit must be between 0 and 100000")
        if type(max_bytes) is not int or not 64 <= max_bytes <= MAX_PARSE_BYTES:
            raise ValueError(f"max_bytes must be between 64 and {MAX_PARSE_BYTES}")
        stats = dict(processed=0, bytes_read=0, ready=0, skipped=0, error=0, stale=0)
        with self.lock, self.db:
            if retry:
                self.db.execute("UPDATE nodes SET semantic_status='pending' "
                                "WHERE kind='file' AND semantic_status IN ('skipped','error')")
            rows = self.db.execute("SELECT * FROM nodes WHERE kind='file' AND semantic_status='pending' "
                                   "ORDER BY interest_ns DESC,max(atime_ns,birth_ns,mtime_ns) DESC,path LIMIT ?", (limit,)).fetchall()
            def extracted():
                # Bound in-flight reads and preserve selected priority order.
                with ThreadPoolExecutor(max_workers=4, thread_name_prefix="filegnos") as pool:
                    for start in range(0, len(rows), 32):
                        batch = rows[start:start + 32]
                        yield from zip(batch, pool.map(lambda row: self._extract(row, max_bytes), batch))
            for row, (result, bytes_read) in extracted():
                stats["bytes_read"] += bytes_read
                if result is None:
                    stats["stale"] += 1
                    continue
                state = result.get("status", "ready")
                result["extractor_version"] = VERSION
                result["observed_ns"] = time.time_ns()
                if state not in {"ready", "skipped", "error"}:
                    state = "error"
                effective = json.loads(row["quick"])
                effective.update({k: v for k, v in result.items()
                                  if k in {"category", "format", "confidence", "evidence"}})
                self.db.execute("UPDATE nodes SET details=?,semantic_status=?,category=?,format=?,confidence=?,evidence=? WHERE path=?",
                                (json.dumps(result), state, effective["category"], effective.get("format"),
                                 effective["confidence"], json.dumps(effective["evidence"]), row["path"]))
                self.db.execute("DELETE FROM edges WHERE source=?", (row["path"],))
                for edge in result.get("relations", []):
                    self.db.execute("INSERT INTO edges VALUES(?,?,?,?)", (row["path"], edge["relation"],
                                    edge["target"], json.dumps(edge.get("evidence"))))
                stats["processed"] += 1
                stats[state] += 1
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

    def status(self):
        with self.lock:
            roots = []
            for row in self.db.execute("SELECT * FROM roots ORDER BY path"):
                r = dict(row)
                r["errors"], r["stats"] = json.loads(r["errors"]), json.loads(r["stats"])
                r["complete"] = bool(r["complete"])
                roots.append(r)
            counts = {r[0]: r[1] for r in self.db.execute("SELECT semantic_status,COUNT(*) FROM nodes GROUP BY semantic_status")}
            apparent = self.db.execute("SELECT COALESCE(SUM(size),0) FROM nodes WHERE kind='file'").fetchone()[0]
            unique = self.db.execute("SELECT COALESCE(SUM(size),0) FROM (SELECT MAX(size) AS size FROM nodes "
                                     "WHERE kind='file' GROUP BY dev,CASE WHEN ino='0' THEN path ELSE ino END)").fetchone()[0]
            return dict(schema_version=1, backend="scandir", native_journal=False, roots=roots,
                        nodes=sum(counts.values()), semantic=counts, apparent_bytes=apparent,
                        unique_file_bytes=unique, freshness="checkpoint; reconcile to observe external changes")

    def get(self, path):
        with self.lock:
            result = self._row(self.db.execute("SELECT * FROM nodes WHERE path=?", (canonical(path),)).fetchone())
            if result:
                current = result["path"] if result["kind"] == "directory" else result["parent"]
                result["repository"] = None
                while current and within(current, result["root"]):
                    row = self.db.execute("SELECT path,parent,category FROM nodes WHERE path=?", (current,)).fetchone()
                    if not row:
                        break
                    if row["category"] == "repository":
                        result["repository"] = row["path"]
                        break
                    current = row["parent"]
            return result

    def children(self, path, limit=100, offset=0):
        self._page(limit, offset)
        with self.lock:
            return [self._row(r) for r in self.db.execute("SELECT * FROM nodes WHERE parent=? "
                    "ORDER BY tree_size DESC,name LIMIT ? OFFSET ?", (canonical(path), limit, offset))]

    def search(self, query="", category=None, limit=100, offset=0):
        self._page(limit, offset)
        if not isinstance(query, str) or len(query) > 4096:
            raise ValueError("query must be a string of at most 4096 characters")
        with self.lock:
            return [self._row(r) for r in self.db.execute("SELECT * FROM nodes WHERE instr(lower(path),lower(?))>0 "
                    "AND (? IS NULL OR category=?) ORDER BY tree_size DESC,path LIMIT ? OFFSET ?",
                    (query, category, category, limit, offset))]

    def relations(self, path, limit=100, offset=0):
        self._page(limit, offset)
        with self.lock:
            rows = self.db.execute("SELECT * FROM edges WHERE source=? ORDER BY relation,target LIMIT ? OFFSET ?",
                                   (canonical(path), limit, offset)).fetchall()
            return [dict(r, evidence=json.loads(r["evidence"])) for r in rows]

    def context(self, path, max_bytes=8192, limit=100):
        """A bounded context map, with symbolic imports rather than resolved calls.

        Selection favors manifests, models and source; this is not PageRank.
        The byte budget applies to this result's compact ASCII JSON encoding.
        """
        self._page(limit, 0)
        if type(max_bytes) is not int or not 512 <= max_bytes <= 1024 * 1024:
            raise ValueError("max_bytes must be between 512 and 1048576")
        path = canonical(path)
        with self.lock:
            node = self.db.execute("SELECT root FROM nodes WHERE path=?", (path,)).fetchone()
            if node is None:
                raise ValueError("Path is not indexed")
            checkpoint = self.db.execute("SELECT generation,complete FROM roots WHERE path=?", (node[0],)).fetchone()
            rows = self.db.execute("""WITH RECURSIVE selected(path) AS (
                SELECT path FROM nodes WHERE path=? UNION ALL
                SELECT n.path FROM nodes n JOIN selected s ON n.parent=s.path)
                SELECT n.* FROM nodes n JOIN selected s ON n.path=s.path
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
