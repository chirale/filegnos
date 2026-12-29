"""Portable terminal entry point for the filesystem index prototype."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time

from .ipc import IndexServer, request
from .usage import METRICS


def _natural(value):
    result = int(value)
    if result < 0:
        raise argparse.ArgumentTypeError("must be nonnegative")
    return result


def _interval(value):
    result = float(value)
    if not math.isfinite(result) or result < 1:
        raise argparse.ArgumentTypeError("must be a finite number of at least 1 second")
    return result


def _safe(value):
    """Prevent a stored filename or symbol from injecting terminal escapes."""
    return "".join(character if character.isprintable() else repr(character)[1:-1]
                   for character in str(value))


def _json(value):
    print(json.dumps(value, ensure_ascii=True, indent=2))


def _size(value):
    if value is None:
        return "?"
    number = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if abs(number) < 1024 or unit == "PiB":
            return f"{number:.1f} {unit}"
        number /= 1024


def _rows(rows):
    for number, row in enumerate(rows, 1):
        suffix = "/" if row["kind"] == "directory" else ""
        size = _size(row["usage_bytes"])
        if row["inaccessible"]:
            size = "inaccessibile"
        elif not row["coverage_complete"]:
            size += " (parziale)"
        if row.get("unknown_identities"):
            suffix += " [identità ignote]"
        if row.get("inconsistent_identities"):
            suffix += " [misure discordanti]"
        if row["metric"] == "allocated-unique" and row["unavailable_blocks"]:
            suffix += " [blocchi non disponibili]"
            if not row["inaccessible"] and row["unavailable_blocks"] == row["counted_files"]:
                size = "?"
        if row.get("shared_bytes"):
            suffix += f" [condivisi {_size(row['shared_bytes'])}]"
        print(f"{number:>3}  {size:>12}  {_safe(row.get('category', 'unknown')):<18} "
              f"{_safe(row['name'])}{suffix}")


def _heading(node, metric):
    print(f"Filegnos | {_safe(node['path'])} | {metric} | file regolari")
    if node["inaccessible"]:
        print("inaccessibile")
    elif not node["coverage_complete"]:
        print(f"Copertura parziale ({node['gap_count']})")


def _browse(index, path, metric):
    current = str(Path(path).absolute())
    offset = 0
    while True:
        node = index.get(current)
        if node is None:
            print("Path is not indexed. Run scan first.")
            return 2
        _heading(node, metric)
        if node["kind"] != "directory":
            _json(node)
            current, offset = node["parent"], 0
            continue
        rows = index.children(current, limit=30, offset=offset, metric=metric)
        _rows(rows)
        print(f"Page {offset // 30 + 1}; enter number, u=up, n/p=page, i=inspect, "
              "e=enrich 25 files, s=status, q=quit")
        try:
            answer = input("> ").strip().lower()
        except EOFError:
            return 0
        if answer == "q":
            return 0
        if answer == "u":
            parent = node.get("parent")
            if parent and index.get(parent):
                current, offset = parent, 0
        elif answer == "n":
            if len(rows) == 30:
                offset += 30
        elif answer == "p":
            offset = max(0, offset - 30)
        elif answer == "i":
            _json(node)
        elif answer == "e":
            index.prioritize(current)
            _json(index.enrich(limit=25))
        elif answer == "s":
            _json(index.status())
        elif answer.isdigit() and 1 <= int(answer) <= len(rows):
            selected = rows[int(answer) - 1]
            if selected["kind"] == "directory":
                current, offset = selected["path"], 0
            else:
                _json(index.get(selected["path"]))


def parser():
    result = argparse.ArgumentParser(prog="filegnos", description="Persistent, local semantic filesystem index")
    result.add_argument("--db", help="SQLite checkpoint path (default: ~/.filegnos/index.sqlite)")
    sub = result.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="Reconcile filesystem metadata with the saved checkpoint")
    scan.add_argument("root")
    scan.add_argument("--changed", action="append", metavar="PATH", help="Restrict reconciliation to changed paths")
    scan.add_argument("--exclude", action="append", metavar="PATH", help="Omit a path below root (repeatable, saved)")
    scan.add_argument("--exclude-mount-type", action="append", metavar="TYPE",
                      help="Omit mounts of this filesystem type (Linux, repeatable, saved)")
    scan.add_argument("--clear-exclusions", action="store_true", help="Reset saved exclusions before applying new ones")
    scan.add_argument("--enrich", type=_natural, default=100, metavar="N", help="Bounded semantic work after metadata scan")
    enrich = sub.add_parser("enrich", help="Process pending semantic work by priority and recency")
    enrich.add_argument("--limit", type=_natural, default=100)
    enrich.add_argument("--max-bytes", type=_natural, default=262144)
    enrich.add_argument("--retry", action="store_true", help="Retry files previously skipped or failed")
    sub.add_parser("status", help="Coverage, pending work and checkpoint status")
    engines = sub.add_parser("engines", help="List indexed inference engine candidates and related commands as JSON")
    engines.add_argument("--limit", type=_natural, default=100)
    engines.add_argument("--offset", type=_natural, default=0)
    models = sub.add_parser("models", help="List indexed models and saved comparisons as JSON")
    models.add_argument("path", nargs="?", help="Limit to an indexed file or subtree")
    models.add_argument("--verify", action="store_true", help="Check headers, tensor ranges and storage")
    models.add_argument("--compare", action="store_true",
                        help="Verify and fully hash potential duplicates and matching tensor schemas")
    models.add_argument("--hash-all", action="store_true",
                        help="Verify and hash every recognized model in scope, including unique files")
    usage = sub.add_parser("usage", help="Export regular-file totals, categories, hard links and coverage as JSON")
    usage.add_argument("path")
    usage.add_argument("--limit", type=_natural, help="Page branch, alias and gap details only (default: all)")
    usage.add_argument("--offset", type=_natural, default=0)
    tree = sub.add_parser("tree", help="Show one directory ordered by selected byte count")
    tree.add_argument("path")
    tree.add_argument("--limit", type=_natural, default=100)
    tree.add_argument("--offset", type=_natural, default=0)
    find = sub.add_parser("find", help="Search saved paths and categories")
    find.add_argument("query", nargs="?", default="")
    find.add_argument("--category")
    find.add_argument("--language", help="Source language, e.g. python")
    find.add_argument("--repository", metavar="PATH", help="Exact nearest Git root")
    find.add_argument("--manifest", metavar="PATH", help="Exact nearest project manifest")
    for flag in ("venv", "cache", "dependency"):
        find.add_argument("--" + flag, action=argparse.BooleanOptionalAction)
    find.add_argument("--summary", action="store_true", help="Include counts and Python AST coverage before paging")
    find.add_argument("--limit", type=_natural, default=100)
    find.add_argument("--offset", type=_natural, default=0)
    inspect = sub.add_parser("inspect", help="Inspect metadata, evidence and symbols")
    inspect.add_argument("path")
    relations = sub.add_parser("relations", help="Inspect statically observed relationships")
    relations.add_argument("path")
    relations.add_argument("--limit", type=_natural, default=100)
    relations.add_argument("--offset", type=_natural, default=0)
    context = sub.add_parser("map", help="Compact evidence and symbol map within a UTF-8 byte budget")
    context.add_argument("path")
    context.add_argument("--max-bytes", type=_natural, default=8192)
    context.add_argument("--limit", type=_natural, default=100)
    browse = sub.add_parser("browse", help="Navigate the saved index interactively in the terminal")
    browse.add_argument("path")
    for command in (usage, tree, browse):
        command.add_argument("--metric", choices=METRICS, default="logical-paths")
    serve = sub.add_parser("serve", help="Expose a read-only local Unix socket API",
                           description="Serve the index at ~/.filegnos/run/index.sock")
    serve.add_argument("--datagram", action="store_true",
                       help="Also try SOCK_DGRAM at ~/.filegnos/run/index.sock.dgram")
    serve.add_argument("--enrich-batch", type=_natural, default=10,
                       help="Pending files per background batch; 0 disables enrichment")
    serve.add_argument("--watch", action="append", metavar="ROOT",
                       help="Poll this root for metadata changes (repeatable, full O(N) walks)")
    serve.add_argument("--interval", type=_interval, default=30.0,
                       help="Seconds between background polling passes")
    rpc = sub.add_parser("request", help="Send a JSON-RPC stream request",
                         description="Send a request to ~/.filegnos/run/index.sock")
    rpc.add_argument("json", help="A JSON-RPC 2.0 request object (include id for a response)")
    return result


def _maintain(index, args, stop):
    """A single writer, with no accumulation of work while a pass is running."""
    next_scan = time.monotonic() if args.watch else math.inf
    next_batch = time.monotonic() + 1 if args.enrich_batch else math.inf
    while not stop.is_set():
        if time.monotonic() >= next_scan:
            for root in args.watch:
                if stop.is_set():
                    return
                try:
                    result = index.scan(root)
                    print(json.dumps({"watch_scan": result}, ensure_ascii=True), file=sys.stderr)
                except (OSError, ValueError, sqlite3.Error) as exc:
                    print(f"filegnos watch: {_safe(exc)}", file=sys.stderr)
            next_scan = time.monotonic() + args.interval
        if not stop.is_set() and time.monotonic() >= next_batch:
            try:
                index.enrich(limit=args.enrich_batch)
            except sqlite3.OperationalError as exc:
                # Another CLI scan can outlast the busy timeout. Retry on the
                # next tick, including extended BUSY and LOCKED result codes.
                primary = getattr(exc, "sqlite_errorcode", 0) & 0xff
                if primary not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
                print(f"filegnos enrich: {_safe(exc)}. Retrying next batch.", file=sys.stderr)
            next_batch = time.monotonic() + 1
        delay = min(next_scan, next_batch) - time.monotonic()
        stop.wait(min(threading.TIMEOUT_MAX, max(0, delay)))


def _serve(server, writer, args, stop=None):
    from .core import Index
    stop = stop or threading.Event()
    with Index(writer.path, read_only=True) as reader, \
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="filegnos-writer") as pool:
        server.index = reader
        _json(server.capabilities())
        sys.stdout.flush()
        try:
            job = pool.submit(_maintain, writer, args, stop) if args.watch or args.enrich_batch else None
            while not stop.is_set():
                if job and job.done():
                    job.result()  # Propagate unexpected failures to the CLI.
                    break
                server.serve_once()
        finally:
            stop.set()  # Join the writer before closing its database.


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "request":
            try:
                response = request(json.loads(args.json))
            except FileNotFoundError as exc:
                raise ValueError(f"Socket missing. Start 'python -m filegnos serve'. {exc}") from exc
            except ConnectionRefusedError as exc:
                hint = ("Start 'python -m filegnos serve' to recover a stale socket"
                        if os.name == "posix" else "Check the service at ~/.filegnos/run/index.sock")
                raise ValueError(f"Connection refused. {hint}") from exc
            _json(response)
            return 1 if isinstance(response, dict) and "error" in response else 0
        from .core import Index
        if args.command == "serve":
            if args.enrich_batch > 100000:
                raise ValueError("--enrich-batch must be between 0 and 100000")
            # A second server must not create or migrate a database.
            with IndexServer(None, datagram=args.datagram) as server, Index(args.db) as writer:
                _serve(server, writer, args)
            return 0
        with Index(args.db, read_only=args.command == "engines") as index:
            if args.command == "scan":
                result = index.scan(args.root, paths=args.changed,
                                    exclude=args.exclude or ([] if args.clear_exclusions else None),
                                    exclude_mount_types=args.exclude_mount_type or ([] if args.clear_exclusions else None))
                if args.enrich:
                    result["enrichment"] = index.enrich(limit=args.enrich)
                _json(result)
            elif args.command == "enrich":
                _json(index.enrich(limit=args.limit, max_bytes=args.max_bytes, retry=args.retry))
            elif args.command == "status":
                _json(index.status())
            elif args.command == "engines":
                _json(index.engines(limit=args.limit, offset=args.offset))
            elif args.command == "models":
                if args.verify or args.compare or args.hash_all:
                    _json(index.verify_models(args.path, compare=args.compare, hash_all=args.hash_all))
                else:
                    _json(index.models(args.path))
            elif args.command == "usage":
                _json(index.usage(args.path, metric=args.metric, limit=args.limit, offset=args.offset))
            elif args.command == "tree":
                node = index.get(args.path)
                if node is None:
                    raise ValueError("Path is not indexed; run scan first")
                _heading(node, args.metric)
                _rows(index.children(args.path, limit=args.limit, offset=args.offset, metric=args.metric))
            elif args.command == "find":
                _json(index.search(args.query, category=args.category, limit=args.limit, offset=args.offset,
                                   language=args.language, repository=args.repository, manifest=args.manifest,
                                   venv=args.venv, cache=args.cache, dependency=args.dependency, summary=args.summary))
            elif args.command == "inspect":
                _json(index.get(args.path))
            elif args.command == "relations":
                _json(index.relations(args.path, limit=args.limit, offset=args.offset))
            elif args.command == "map":
                result = index.context(args.path, max_bytes=args.max_bytes, limit=args.limit)
                sys.stdout.write(json.dumps(result, ensure_ascii=True, separators=(",", ":")))
            elif args.command == "browse":
                return _browse(index, args.path, args.metric)
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"filegnos: {_safe(exc)}", file=sys.stderr)
        return 2
