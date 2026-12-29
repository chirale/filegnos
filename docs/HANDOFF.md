# Filegnos developer handoff

The scanner, terminal browser, and local API share a SQLite inventory.
Filegnos separates directory traversal from file analysis so a client can
query a saved checkpoint while some files still await analysis. Keep that
distinction visible in new commands and API responses.

## Get started

Run these commands from the repository root with Python 3.11 or later.

```sh
python -m filegnos --help
python -B -m unittest discover -p 'test_filegnos*.py'
python -m filegnos scan . --enrich 0
python -m filegnos status
python -m filegnos enrich --limit 100
python -m filegnos map . --max-bytes 8192
python -m filegnos browse .
```

The database defaults to `~/.filegnos/index.sqlite`. Put `--db PATH` before
the subcommand to select another database, including an earlier checkout-local
index. The CLI uses `~/.filegnos/run/index.sock`. The TUI and Python client
can select another endpoint. Use a temporary home in socket tests.
Keep databases, socket endpoints, test
reports, and benchmark fixtures out of version control.

## Where to make changes

| Area | Implementation | Tests |
| --- | --- | --- |
| SQLite schema, scans, invalidation, analysis queue, and context maps | [core.py](../filegnos/core.py) | [Core](../test_filegnos_core.py) |
| Per-user defaults, private state files, and reader isolation | [state.py](../filegnos/state.py), [core.py](../filegnos/core.py) | [State](../test_filegnos_state.py) |
| Path boundaries, exclusions, coverage, and disk usage | [paths.py](../filegnos/paths.py), [usage.py](../filegnos/usage.py) | [Usage](../test_filegnos_usage.py) |
| Project membership, source filters, and Python parser coverage | [code_context.py](../filegnos/code_context.py) | [Code context](../test_filegnos_context.py) |
| Model stores, aliases, queue priorities, and runtime clues | [ai.py](../filegnos/ai.py), [engines.py](../filegnos/engines.py) | [Model stores](../test_filegnos_ai.py), [engines](../test_filegnos_engines.py) |
| Indexed commands and opt-in local searches | [engine_catalog.py](../filegnos/engine_catalog.py), [engine_scan.py](../filegnos/engine_scan.py), [engines.py](../filegnos/engines.py) | [Engine queries](../test_filegnos_engines.py), [local searches](../test_filegnos_engine_scan.py) |
| Model identity, tensor ranges, comparisons and storage sharing | [engines.py](../filegnos/engines.py), [tensor_layout.py](../filegnos/tensor_layout.py), [models.py](../filegnos/models.py), [extents.py](../filegnos/extents.py) | [Identity](../test_filegnos_identity.py), [layouts](../test_filegnos_layout.py), [reports](../test_filegnos_models.py), [extents](../test_filegnos_extents.py) |
| Metadata classification, Python symbols, manifests, and file headers | [semantic.py](../filegnos/semantic.py) | [Extraction](../test_filegnos_semantic.py), [formats](../test_filegnos_formats.py) |
| Commands, terminal browser, polling, JSON-RPC, and Unix sockets | [cli.py](../filegnos/cli.py), [ipc.py](../filegnos/ipc.py) | [Protocol and transport](../test_filegnos_ipc.py) |
| Linux and macOS startup, service reuse and cleanup | [filegnos.sh](../filegnos.sh), [launcher.py](../filegnos/launcher.py) | [Launcher](../test_filegnos_launcher.py) |
| Standalone client, atlas and offline Library | [client.py](../filegnos_client/client.py), [app.py](../filegnos_tui/app.py), [library.py](../filegnos_tui/library.py) | [Client](../test_filegnos_client.py), [TUI](../test_filegnos_tui.py), [Library](../test_filegnos_library.py) |
| Test discovery and capability reports | [check_filegnos.py](../tools/check_filegnos.py), [CI workflow](../.github/workflows/tests.yml) | [Reporting](../test_filegnos_validation.py) |

## Behavior to preserve

- **Scanning.** A full scan enumerates metadata throughout the included tree.
  It records symlinks without descending into them. `scan --enrich 0` skips
  content analysis. A targeted refresh uses caller-supplied `--changed`
  paths to revisit parent subtrees. Scanning inside an indexed root refreshes
  a view of that root. Scanning a larger root consolidates nested roots
  in one transaction. Set exclusions on the owning root.
- **Coverage.** A scan publishes its results at transaction commit. If a
  directory cannot be enumerated, preserve prior observations for that
  branch and report the gap. A rolled-back scan leaves the previous
  checkpoint in place. A root's generation advances on each scan.
  Enrichment can change results within the same generation.
- **Analysis.** Reuse saved results when metadata fingerprints still match.
  A change to the extractor version invalidates derived file details. Up to
  four workers read files within the configured byte limit. A failed
  identity check leaves the file in the persistent `stale` state until a
  scan observes that path again. Use `enrich --retry` for `skipped` and
  `error` only.
- **Model verification.** Keep full reads opt-in. Verification works on
  a snapshot of recognized files and checks identities again before saving
  observations. Keep the write transaction short. The content digest can
  survive an unchanged scan, while shared extents need fresh observation.
- **Evidence.** Keep project membership separate from file type. A header
  can identify a container format without proving that the weights are
  complete or that a given runtime can load them. Python imports and
  manifest dependencies record names. They do not resolve a call graph.
- **Storage.** Keep logical bytes per path, logical bytes per file identity,
  and allocated bytes per identity distinct. The [disk usage](guide.md#disk-usage)
  report flags missing allocation information and uncertain file identities.
  None of these totals establishes how much space deletion would free.
- **Clients.** The [local API](api.md#methods) exposes queries only. The
  server handles requests sequentially on a read-only SQLite connection.
  One background writer handles polling and enrichment. Offset pagination
  does not hold a snapshot across requests.

## Known limits and useful experiments

1. **Refresh cost.** The portable backend walks directories with `scandir`.
   Native filesystem event feeds are future work. Any journal-based design
   needs a way to recover when events are lost or a cursor expires.
2. **Reader latency.** Measure how long clients wait during scans and
   enrichment. Test pagination while a writer refreshes the index and
   measure how long a new inventory takes to become available.
3. **Context selection.** Search matches substrings of paths. Only Python
   gets symbol extraction. [Context maps](guide.md#context-maps) select
   entries by category and apparent size. The proposed
   [agent evaluation](../REFERENCE.md) separates finding the right file
   from completing a task.
4. **Coverage and concurrency.** Linux mount-type exclusions rely on
   mount information. The link and identity checks cover specific races,
   with no guarantee against hostile concurrent path changes. Test how
   sustained high-priority arrivals affect older pending work.

## Verify a change

Run the full suite, then use the [platform checks](validation.md) to review
skips and required capabilities. To reproduce Linux CI, add
`--require linux_uid_isolation` to the first command. The
[two-UID tests](validation.md#linux-socket-isolation) require Docker.
For a small [benchmark](../tools/benchmark_filegnos.py)
and a run at the size of the [historical fixture](guide.md#historical-benchmark),
write separate reports.

```sh
python -B tools/check_filegnos.py --require-platform-capabilities --output .filegnos/test-report.json
python -B tools/benchmark_filegnos.py --files 100 --output .filegnos/benchmark-smoke.json
python -B tools/benchmark_filegnos.py --files 10000 --output .filegnos/benchmark.json
```

Keep [benchmark.json](benchmark.json) as the historical record of one
warm-cache Windows run. For new comparisons, report the environment, cache
state, file mix, and whether the measurement includes the initial scan.

## Distribution

Filegnos uses the [Apache License 2.0](../LICENSE). Retain the
[attribution notice](../NOTICE) and the [original MIT notice](../licenses/MIT-SMOA.txt)
when distributing the project.
