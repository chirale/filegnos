# Filegnos

Persistent semantic filesystem index with incremental analysis, terminal navigation, and a local Unix socket API.

Filegnos saves a filesystem inventory in SQLite, adds bounded evidence about file formats, projects and source code, and reuses that work across runs. It is an independent prototype: SMoA and depkiller are potential clients, not runtime dependencies.

**Python 3.11+ · standard-library-only runtime · local and offline**

## Quick start

From this checkout, use a working Python 3.11+ interpreter (`python3` on some systems):

```sh
python -m filegnos scan .
python -m filegnos browse .
python -m filegnos map . --max-bytes 8192
```

Replace `.` with the directory you want to inspect. The default state directory is `.filegnos/` in your current working directory. It is excluded from its own inventory. `scan` records metadata, then enriches up to 100 pending files; use `--enrich 0` for metadata only.

An optional installation provides the `filegnos` command:

```sh
python -m pip install .
filegnos --help
```

The runtime has no third-party dependencies. Installing from source uses the build dependencies declared in `pyproject.toml`.

## Saved inventory and progressive analysis

```sh
python -m filegnos status
python -m filegnos usage . --metric allocated-unique
python -m filegnos tree . --metric logical-unique
python -m filegnos enrich --limit 100
python -m filegnos find --category model_candidate
python -m filegnos find --language python --no-venv --no-dependency --no-cache --summary
python -m filegnos inspect ./filegnos/core.py
python -m filegnos relations ./filegnos/core.py
python -m filegnos scan . --changed ./filegnos/core.py
```

The portable backend enumerates metadata on each full reconciliation. It reuses semantic results for unchanged files; explicit `--changed` paths narrow the refresh to their parent subtrees. Native MFT/USN, FSEvents and Linux event backends are not implemented yet.

`usage`, `tree` and `browse` share three regular-file metrics. The default `logical-paths` counts every name. `logical-unique` and `allocated-unique` count each known device/inode once in the requested subtree. Check coverage and missing block counts before interpreting the totals. A scan remembers repeated `--exclude PATH` and Linux `--exclude-mount-type TYPE` options for later refreshes. Use `--clear-exclusions` to reset them.

After upgrading an existing index, rescan each root to record Safetensors link hints. The extractor upgrade requeues file analysis. `relations` on an Ollama manifest shows declared digests, layer roles and matching indexed blobs. `find --summary` includes Python AST coverage across all matching paths.

Classifications retain evidence and confidence. Repository membership does not turn every file into source code; file size does not establish model identity; safetensors does not imply MLX compatibility. Extractors inspect Python AST, selected manifests, model metadata and bounded binary headers without executing indexed code or loading tensors.

## Local API

```sh
python -m filegnos serve --socket .filegnos/run/index.sock --datagram
```

In another terminal:

```sh
python -m filegnos request --socket .filegnos/run/index.sock '{"jsonrpc":"2.0","id":1,"method":"status"}'
```

The read-only API uses a documented JSON-RPC subset over `AF_UNIX/SOCK_STREAM`. Datagram support is optional and reported at runtime. Windows stream support includes a Winsock adapter for Python builds without `socket.AF_UNIX`. There is no HTTP or TCP listener.

The server can enrich pending files and optionally poll roots with `--watch PATH`. Scans and enrichment batches delay other queries in this prototype. The terminal browser uses numbered, paginated navigation rather than a full-screen TUI.

## Documentation and development

- [Guide and measured benchmark](docs/guide.md) — usage, behavior and limitations (Italian).
- [Local API v1](docs/api.md) — framing, methods, bounds and platform behavior (Italian).
- [Design research](docs/research.md) — existing tools, architecture and proposed native backends (Italian).
- [Development handoff](docs/HANDOFF.md) — current structure, verification and next priorities.
- [Historical benchmark data](docs/benchmark.json) — one warm-cache run on 10,000 files, not a cross-platform performance guarantee.

```sh
python -B -m unittest discover -p 'test_filegnos*.py'
python -B tools/check_filegnos.py --require-platform-capabilities
python -B tools/benchmark_filegnos.py --files 10000 --output .filegnos/benchmark.json
```

The [CI workflow](.github/workflows/tests.yml) runs Python 3.11 and 3.14 on Linux, macOS and Windows. It saves a test/capability report and a 100-file benchmark smoke report for each job. See [platform validation](docs/validation.md) for required capabilities and how to interpret skips; a configured job is not evidence that it has passed.

Some tests require platform-specific socket or link capabilities and skip when unavailable. `check_filegnos.py` writes `.filegnos/test-report.json`; its strict option fails when required capabilities are skipped or untested. The project is experimental: coverage and freshness are explicit checkpoint properties, and the index is not a live proof of the current filesystem state.

## License

[Apache License 2.0](LICENSE). The prototype originated in SMoA; its original MIT notice is retained in [licenses/MIT-SMOA.txt](licenses/MIT-SMOA.txt). See [NOTICE](NOTICE) for attribution.
