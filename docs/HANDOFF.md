# Filegnos development handoff

Filegnos is the independent continuation of the semantic filesystem-index prototype originally developed in SMoA. The extraction changes the package, commands and local state prefix to `filegnos` and `.filegnos/`. SMoA and depkiller are prospective consumers; neither is required to run or test this repository. No automatic integration exists yet.

## Start here

Use Python 3.11 or newer from the repository root:

```sh
python -m filegnos --help
python -B -m unittest discover -p 'test_filegnos*.py'
python -m filegnos scan . --enrich 0
python -m filegnos enrich --limit 100
python -m filegnos map . --max-bytes 8192
python -m filegnos browse .
```

The default database is `.filegnos/index.sqlite`, relative to the process working directory. Put `--db PATH` before the subcommand when selecting another database. Local databases, profiles, socket endpoints and benchmark fixtures are not source artifacts and must not be committed.

## Code map

| File | Responsibility |
|---|---|
| `filegnos/core.py` | SQLite schema, transactional metadata reconciliation, fingerprints, semantic queue, four bounded extraction workers, queries and compact context maps |
| `filegnos/paths.py`, `filegnos/usage.py` | Path boundaries, persistent exclusions, branch coverage and regular-file accounting |
| `filegnos/code_context.py` | Per-path project membership, code filters and AST coverage |
| `filegnos/ai.py`, `filegnos/engines.py` | Model store references, alias hints, analysis priorities and runtime component evidence |
| `filegnos/semantic.py` | Metadata classification and bounded static extractors: Python AST, manifests, executable/model headers and selected model configuration |
| `filegnos/ipc.py` | Bounded read-only JSON-RPC subset over Unix sockets, with native Windows address/accept adapter |
| `filegnos/cli.py` | Commands, numbered terminal browser, optional polling and server enrichment batches |
| `test_filegnos_core.py` | Checkpoints, invalidation, permission gaps, renames, accounting, priority, retry and context budgets |
| `test_filegnos_semantic.py` | Classification evidence, bounded reads, formats, parsing and no-follow behavior |
| `test_filegnos_ipc.py` | Protocol limits and real socket/SQLite round trips where the platform permits them |
| `tools/benchmark_filegnos.py` | Reproducible temporary fixture and warm-cache benchmark with correctness assertions |
| `tools/check_filegnos.py` | Full-suite runner, JSON evidence and required platform capability checks |
| `test_filegnos_validation.py` | Skip, missing-test, subtest and cleanup-failure handling in capability reports |
| `.github/workflows/tests.yml` | Linux/macOS/Windows jobs on Python 3.11 and 3.14 with result artifacts |

## Current contract

- A metadata scan reads no file contents. A full portable scan still enumerates O(N) metadata. `--changed` is a caller-provided set and reconciles parent subtrees; it is not a native journal.
- Unchanged fingerprints preserve semantic results. A changed extractor version invalidates derived facts. `enrich --retry` requeues skipped/error files, while priority can be raised for a subtree from the browser.
- Incomplete enumeration retains earlier records below unreadable directories. Transaction rollback preserves the prior checkpoint. Coverage and generation describe saved observations, not guaranteed current disk state.
- Repository membership is separate from file type. Size, extension, executable flags and model configuration are evidence, not proof of a functioning runtime or compatible model.
- The API exposes `capabilities`, `status`, `get`, `children`, `usage`, `search`, `relations` and `context`. Requests cannot execute, change or remove indexed files. The server itself may update its index through explicit polling/enrichment settings.
- Logical byte totals, unique-file totals and available allocation information are separate. They are not a guarantee of reclaimable disk space.

## Known limits

Native NTFS MFT/USN, macOS FSEvents and Linux inotify/fanotify backends are not implemented. Polling, reconciliation and enrichment batches currently delay API responses. The initial inventory is published at transaction commit, not streamed progressively. Offset pagination does not pin a generation.

Only Python gets symbol extraction. Imports are symbolic names, not resolved cross-file edges; the context map uses category/size selection rather than graph ranking. MIME hints use standard-library mappings, not a complete magic database. The terminal browser is line-oriented, and search is a SQLite substring scan. Exclusions by mount type require Linux mountinfo. A single-filesystem mode and starvation prevention remain future work.

Unix stream sockets were exercised on Windows with the native adapter. CI has also exercised Unix datagrams, POSIX permissions and real symlinks on Linux and macOS; see the linked run in [validation.md](validation.md) for the exact environments and results. Tests skip when link privileges or socket capabilities are unavailable; inspect skips rather than treating them as proof that a transport works. No-follow checks are best effort under concurrent path replacement and are not an adversarial filesystem sandbox.

## Validation and measurements

Run the full test command above after changes. For a small functional benchmark smoke run:

```sh
python -B tools/benchmark_filegnos.py --files 100 --output .filegnos/benchmark-smoke.json
```

For measured capability coverage, run:

```sh
python -B tools/check_filegnos.py --require-platform-capabilities --output .filegnos/test-report.json
```

The runner discovers the same full suite and fails if a required capability is
skipped or missing. All platforms require real stream sockets, hardlinks and
deterministic filesystem-change tests. POSIX also requires datagrams, real
permission checks and symlinks. The CI matrix and report format are documented
in [validation.md](validation.md), including the native GitHub Actions results.
The earlier local WSL attempt could not start because virtualization was unavailable.

Latest local validation (2026-12-26): Windows / CPython 3.13.4, 73 tests,
67 passed and 6 skipped (two symlink privilege checks, datagrams unavailable,
three POSIX permission checks). The strict Windows capability check and the
100-file benchmark smoke both passed. The sandbox run also confirmed that
denied socket/link operations make strict validation fail with a saved report.
These are local results, not completed GitHub Actions jobs.

The first native [CI run](https://github.com/chirale/filegnos/actions/runs/52004180739)
for commit `f7a3fa2` completed successfully on all six jobs. Linux and macOS
passed all 73 tests on both Python 3.11 and 3.14. Windows passed 69 tests with
four expected skips (Unix datagrams and three POSIX permission tests) on both
versions; real symlinks worked on the hosted Windows runners. Every job passed
the 100-file benchmark smoke and uploaded its reports. See [validation.md](validation.md)
for exact Python versions and scope. No CI fixes were needed for this run.

A subsequent run exposed an intermittent macOS framing-test client error:
unconditional `shutdown(SHUT_WR)` could race with the server closing a complete
or oversized request. The test now sends EOF only for the unterminated request
and reads a bounded complete response line. All protocol assertions remain;
the production server was unchanged. See [validation.md](validation.md) for the
failed run and diagnosis; inspect CI for the latest commit after this fix.

For the historical fixture size:

```sh
python -B tools/benchmark_filegnos.py --files 10000 --output .filegnos/benchmark.json
```

The checked-in `docs/benchmark.json` is the original warm-cache Windows run: 10,000 files, 3.628 s metadata bootstrap, 24.652 s initial enrichment, zero content reads after unchanged reconciliation, and 1.563 ms p95 children-query latency. It has not been relabeled as a new independent measurement. See `docs/guide.md` for conditions. The 912/999 score in `docs/research.md` evaluates the refined design; it is not a maturity, accuracy or performance score.

## Suggested next priorities

1. Define a native-backend interface and journal/cursor recovery contract before adding NTFS USN or other event sources. Overflow, journal replacement and missed events must force reconciliation.
2. Keep serving the last committed checkpoint while background work runs; add generation-aware pagination and progressive bootstrap coverage.
3. Measure larger catalogs, memory and cold-cache behavior before optimizing the storage layout or moving hot paths into native code.
4. Add optional consumer adapters for SMoA/depkiller without introducing runtime dependencies on either project; keep compatibility and dependency-removal decisions in those clients.

Keep the established Linux/macOS/Windows CI matrix green and inspect capability
reports when adding backends or changing filesystem behavior. Initial native
coverage is established; broader filesystems and adversarial races remain open.

The project license is Apache-2.0. Preserve the existing `LICENSE`, `NOTICE` and `licenses/MIT-SMOA.txt` attribution when distributing the extracted code.
