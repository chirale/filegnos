"""Reproducible warm-cache prototype benchmark, without external dependencies.

Run from the checkout: python -B tools/benchmark_filegnos.py --files 10000
The temporary fixture is created and removed inside the requested work directory.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from filegnos import Index


def timed(action):
    start = time.perf_counter()
    value = action()
    return value, round(time.perf_counter() - start, 6)


def run(files, workdir):
    with tempfile.TemporaryDirectory(prefix="filegnos-bench-", dir=workdir) as temporary:
        base = Path(temporary)
        root = base / "fixture"
        root.mkdir()
        groups = min(100, max(1, files // 10))
        for group in range(groups):
            (root / f"group-{group:03}").mkdir()
        for number in range(files):
            (root / f"group-{number % groups:03}" / f"module_{number:06}.py").write_text(
                f"import json\n\ndef value_{number}():\n    return {number}\n", encoding="utf-8")
        db = base / "state" / "index.sqlite"
        with Index(db) as index:
            cold, first_s = timed(lambda: index.scan(root))
            enrichment, enrich_s = timed(lambda: index.enrich(limit=100000))
            warm, warm_s = timed(lambda: index.scan(root))
            reused, reused_s = timed(lambda: index.enrich(limit=100000))
            changed = []
            for number in range(min(10, files)):
                path = root / f"group-{number % groups:03}" / f"module_{number:06}.py"
                path.write_text(f"import pathlib\n\ndef changed_{number}():\n    return 42\n", encoding="utf-8")
                changed.append(path)
            delta, delta_s = timed(lambda: index.scan(root, paths=changed))
            delta_enrich, delta_enrich_s = timed(lambda: index.enrich(limit=100000))
            if enrichment["ready"] != files or enrichment["stale"]:
                raise RuntimeError("Invalid benchmark: initial content enrichment did not complete")
            if reused["processed"] or reused["bytes_read"] or reused["stale"]:
                raise RuntimeError("Invalid benchmark: unchanged content cache was not reused")
            if delta_enrich["ready"] != len(changed) or delta_enrich["stale"]:
                raise RuntimeError("Invalid benchmark: delta enrichment did not match changed files")
            queries = []
            for number in range(100):
                _, elapsed = timed(lambda: index.children(root / f"group-{number % groups:03}", limit=30))
                queries.append(elapsed * 1000)
            status = index.status()
        start = time.perf_counter()
        with Index(db) as reopened:
            reopened.children(root, limit=30)
        reopen_s = time.perf_counter() - start
        return {
            "environment": {"python": platform.python_version(), "platform": platform.platform(),
                            "machine": platform.machine(), "cpu_count": os.cpu_count()},
            "fixture": {"files": files, "directories": groups + 1, "kind": "small Python source files"},
            "conditions": "Files just created; warm OS cache, no cache flush. Single run, no competitor comparison.",
            "initial_metadata": {"seconds": first_s, "stats": {k: v for k, v in cold.items() if k != "root"}},
            "initial_enrichment": {"seconds": enrich_s, **enrichment},
            "unchanged_metadata": {"seconds": warm_s, "stats": {k: v for k, v in warm.items() if k != "root"}},
            "unchanged_enrichment": {"seconds": reused_s, **reused},
            "targeted_metadata": {"seconds": delta_s, "stats": {k: v for k, v in delta.items() if k != "root"}},
            "targeted_enrichment": {"seconds": delta_enrich_s, **delta_enrich},
            "children_query_ms": {"samples": len(queries), "p50": round(statistics.median(queries), 3),
                                  "p95": round(sorted(queries)[94], 3)},
            "reopen_and_first_query_seconds": round(reopen_s, 6),
            "database_bytes": db.stat().st_size,
            "final_nodes": status["nodes"],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=10000)
    parser.add_argument("--workdir", default=".filegnos/bench")
    parser.add_argument("--output")
    args = parser.parse_args()
    if not 10 <= args.files <= 100000:
        parser.error("--files must be 10..100000 for this bounded benchmark")
    Path(args.workdir).mkdir(parents=True, exist_ok=True)
    result = run(args.files, args.workdir)
    document = json.dumps(result, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(document, encoding="utf-8")
    print(document, end="")
