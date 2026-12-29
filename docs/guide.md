# Filegnos user guide

Filegnos gives people and local tools a shared inventory of a directory tree.
A code assistant can use it to pick a source file to read. A model manager
can look up the blob named in a manifest. A developer can check whether two
large paths refer to the same file. Each client can query the saved evidence
without repeating the original scan.

The index is experimental. It runs locally on Python 3.11 or later using the
standard library. Direct inventory commands such as `status` and `find`
need no model, cloud account or running server. The `request` command and
the online terminal atlas connect to a local service.

- [Build an inventory](#build-an-inventory) and [refresh it](#refresh-the-inventory)
- [Interpret classifications](#whats-in-the-index) and [analysis states](#enrichment-and-retries)
- [Find project code](#source-code-and-projects) and [build a context map](#context-maps)
- [Find inference engine candidates](#find-inference-engine-candidates) and [trace model files](#trace-model-files)
- [Measure disk usage](#disk-usage)
- [Open the terminal atlas](tui.md#install-and-start), [connect a client](#local-api)
  and [interpret benchmark results](#historical-benchmark)

## Build an inventory

In the [terminal atlas](tui.md#scan-a-directory), press **Ctrl+R**, enter
a directory and press **Enter**. Clear **Include subdirectories** to
update only immediate entries and retain earlier data below them with
partial coverage. Clear **Semantic enrichment** for metadata only.

Run these examples from the root of a Filegnos checkout. Substitute `python3`
for `python` if necessary. Start with a directory you can inspect as an
ordinary user. Hidden directories and installed dependencies are in scope.
Filegnos does not apply `.gitignore` rules.

```sh
python -m filegnos scan . --enrich 0
python -m filegnos status
python -m filegnos tree .
python -m filegnos enrich --limit 100
python -m filegnos inspect ./filegnos/core.py
```

The first command records names, metadata, and classifications based on
those observations. It reports `content_reads: 0` for the scan. `status`
lists the registered roots and any gaps in coverage. `tree` lists the
immediate children of a directory.

**Enrichment** is a separate step. It reads selected file contents, such as a
Python module or a model header, and saves the results. The default limit is
262,144 bytes per file. A plain `scan .` commits the inventory and then
processes up to 100 pending files across the database. Those files may
belong to other roots.

### Choose a database and scan roots

By default, Filegnos uses `~/.filegnos/index.sqlite` across working
directories for the current user. Scans skip nested `.filegnos` directories.
Filegnos leaves older project indexes in place and does not import them.
Run `python -m filegnos --db .filegnos/index.sqlite status` to inspect an
earlier checkout-local index. To build the new inventory, scan each root.
Put the global `--db` option before the subcommand to select a different path.

```sh
python -m filegnos --db .filegnos/trial.sqlite scan .
python -m filegnos --db .filegnos/trial.sqlite status
```

A root must be a real directory. Filegnos rejects a symlink or reparse point
as the root. If you scan `projects` and later scan `projects/app`, the
second scan refreshes that subtree. The result identifies `projects/app`
as the `view` and `projects` as the owning `root`. The generation and
totals belong to the root. Configure exclusions on the owning root.

In the reverse order, scanning the parent consolidates the smaller roots
in one transaction and reuses valid analysis. Unless you override the saved
lists, the scan inherits their combined exclusions, including mount types.
If an access error prevents Filegnos from attaching an existing root, the
transaction rolls back. Use separate databases for independent policies.

To add a second project, replace `../other-project` with an existing sibling
directory containing a `pyproject.toml` file.

```sh
python -m filegnos scan ../other-project
python -m filegnos find --category repository
python -m filegnos inspect ../other-project/pyproject.toml
python -m filegnos relations ../other-project/pyproject.toml
```

Run as an ordinary user. On POSIX, Filegnos checks ownership and uses
mode `0700` for the state directory and `0600` for the database, SQLite
sidecar files, and sockets. It rejects symlinks at the state directory and
links to database files. A custom `--db` path can have an existing parent
directory whose permissions Filegnos leaves unchanged. Choose a trusted
local directory. If the database is missing but a file with the same name
and a `-wal`, `-shm`, or `-journal` suffix exists, Filegnos refuses to
create the database. Check those files before choosing a new path.
On Windows, access depends on directory ACLs.

The index can retain filenames, symbols, and other metadata after access
to the original files changes. Directory listing permissions and file read
permissions are separate. A visible path may still fail enrichment.

## Refresh the inventory

A **checkpoint** is the saved state of the inventory. Queries can read it
after a restart without reopening the indexed files. A scan commits changes
in one transaction. Other connections can read the previous checkpoint
until the transaction commits. The initial inventory becomes available at
commit. Files on disk can still change while Filegnos walks the tree.

```sh
python -m filegnos scan . --enrich 100
python -m filegnos scan . --changed ./filegnos/core.py --changed ./docs/guide.md --enrich 25
```

- **Full scan.** Filegnos revisits metadata throughout the root. It compares
  file size, modification and change timestamps, device, inode, mode, and
  link count. Matching fingerprints allow it to reuse earlier analysis.
  A change to the extractor version invalidates derived results. Pending
  files can still trigger reads even if no files changed.
- **Targeted refresh.** After the first full scan, repeat `--changed` for
  paths you know have changed. Relative paths start at the working directory.
  Filegnos revisits each parent subtree to detect deletions and changes to
  project markers. It can start higher if it needs an existing indexed
  ancestor. A change at the top level can trigger a walk of the entire root.
  Targeted refreshes recompute totals for the visited directories and
  their ancestors. Other branches contribute their saved totals.

Check `roots[].complete`, `errors`, and `scanned_ns` in `status`. When a
directory cannot be enumerated, Filegnos retains earlier records below it
and records a gap. A targeted refresh retains known gaps outside the
subtrees it visits. Even when `complete` is true, the disk may have
changed since the scan, or a caller may have omitted a changed path.

Each scan advances the root's `generation`. Enrichment can change records
within that generation. For a consistent multipage export, query a database
with scans and enrichment paused.

### Save exclusions

```sh
python -m filegnos scan . --exclude ./build --exclude ./dist --enrich 0
python -m filegnos scan . --changed ./filegnos/core.py
python -m filegnos scan . --clear-exclusions
```

`--exclude PATH` omits the named path and its descendants. Use paths below
the root, relative to the working directory or absolute. On Linux,
`--exclude-mount-type proc --exclude-mount-type sysfs` skips mounts of those
types using `/proc/self/mountinfo`. Filegnos rejects exclusions that would
remove the root. Other mounted filesystems remain in scope.

Each repeatable option replaces its own list. Omitted lists carry over to
later scans, including `--changed` and `serve --watch`. `--clear-exclusions`
resets both lists before applying any new options. A change to the rules or
the matching mounts triggers a full scan. `status` and `usage` show the saved
exclusions. Deliberately excluded paths do not count as coverage gaps.

## What's in the index?

```mermaid
flowchart LR
    FS[Filesystem] --> S[Metadata scan]
    S --> DB[(SQLite)]
    DB --> Q[Pending files]
    Q --> E[Content analysis with a byte limit]
    E --> DB
    DB --> CLI[CLI and terminal browser]
    DB --> IPC[Local socket API]
    IPC --> C[Local clients]
```

Each path has a record with its parent, filesystem type, sizes, timestamps,
and available file identifiers. The initial classification is in `quick`.
Enrichment adds `details`, including `extractor_version` and `observed_ns`.
The top-level `category`, `format`, `evidence`, and `confidence` reflect the
current classification. Compare `quick.evidence` with `evidence` to see which
observations changed the result. Confidence scores express the strength
assigned to a rule. They are uncalibrated.

| Object | Evidence Filegnos uses | Limit |
| --- | --- | --- |
| Git working tree | A child named `.git`, including a file | The marker does not validate the checkout or identify every bare repository. |
| Project | `pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, or `pom.xml` | Only selected manifests yield dependency records. |
| Source file | A recognized filename extension | Only Python has symbol extraction. |
| Executable or runtime | Mode bits, names, extensions, shebangs, and selected ELF, PE, and Mach-O signatures | Nothing is launched to check whether it works. |
| Model file | Filename, store layout, or a supported header | Size alone never establishes the file type. |
| Documents, media, and archives | Extensions and standard-library MIME hints | Filegnos does not index their full text or unpack their contents. |

### Enrichment and retries

Use `semantic_status` to decide whether a record can answer your question.

| State | What happened | What to do |
| --- | --- | --- |
| `pending` | Analysis is queued. | Run `enrich` or let the server process a batch. |
| `ready` | Applicable checks finished or the entry needs no content read. | Inspect the evidence. A generic file may have had only its first few bytes checked. |
| `skipped` | A policy or parser limit stopped analysis. | Check the reason before increasing the budget. |
| `error` | A read or parser failed. | Check the recorded error and fix the input or permissions. |
| `stale` | The file or alias chain failed an identity check. | Run `scan ROOT --changed PATH` or wait for a polling pass. |

A `stale` record stays out of the pending queue across restarts. A scan that
observes the file again requeues it. Refreshing only a Safetensors alias
cannot requeue a stale target in another subtree. If the file disappeared,
a successful scan of its parent removes the record. An unreadable branch
retains earlier observations.

```sh
python -m filegnos enrich --limit 25 --max-bytes 524288
python -m filegnos status
python -m filegnos enrich --retry --limit 25 --max-bytes 1048576
```

`--retry` requeues **all** skipped and failed files in the database, then
applies the batch limit. It does not override the sensitive-path policy or
reprocess every `ready` record. `--max-bytes` accepts 64 to 1,048,576 bytes
**per file**. Python source and supported manifests must fit in full.
Header parsers may retain partial results.

The queue favors files promoted in the browser, then package records next to
recognized engine commands. Next come manifest paths, blobs
referenced by Ollama manifests, and Safetensors alias targets. Candidates
for models and engines, other blob paths, and `config.json` also get priority.
Files at least 64 MiB come before other remaining files. Recency breaks ties
using the latest available access, creation, or modification time.

**Sensitive paths.** Extractors skip recognized names such as `.env` and
`.pem` files and paths under `.ssh`, `.aws`, or `.gnupg`. Their names can still
appear in the inventory. Name checks cannot detect every secret. Exclude
private directories explicitly. The scanner records symlinks and reparse
points without descending through them. Identity checks around reads limit
some races, but Filegnos provides no sandbox for hostile filesystems.

## Source code and projects

Suppose a package appears under both `src` and `.venv/lib/.../site-packages`.
Find the checkout's Python files first. Search installed dependencies
separately if the behavior might come from an imported package.

```sh
python -m filegnos find --language python --repository . --no-venv --no-dependency --no-cache --summary --limit 5
python -m filegnos find --manifest ./pyproject.toml --dependency --limit 10
python -m filegnos inspect ./filegnos/core.py
python -m filegnos relations ./filegnos/core.py
```

The optional search string matches a substring of the stored **path**.
A query for `core.py` can locate a filename. To find a definition, inspect
the saved symbols or search the source itself. `find` sorts matches by
descending `tree_size`, then path.

- `--language` uses the extension-based source classification, independent of
  later analysis. `--repository` and `--manifest` match the nearest indexed
  Git root and project manifest, respectively. If a directory has several
  recognized manifests, the lexicographically first path wins.
- `--venv` looks for `pyvenv.cfg` or environment directory names such as
  `.venv`, `venv`, `.virtualenv`, and `.virtualenvs`. `--dependency` recognizes
  `node_modules`, `site-packages`, `dist-packages`, `vendor`, and
  `.cargo/registry/src`. `--cache` recognizes names such as `.cache`,
  `__pycache__`, `.pytest_cache`, and versioned `cache/uv/archive-vN` directories.
- Omit a filter to allow either value. Use its `--no-` form to exclude
  matches. These filters operate independently on **each path**, even when
  two paths share an inode. Filtering leaves the inventory intact.

`--summary` adds counts for all matches before pagination. Compare
`summary.ast.parsed` with `summary.ast.eligible` for Python abstract syntax
tree (AST) coverage. `summary.ast.truncated` counts parsed files whose
extracted results hit a limit. Symbol and relation counts describe only
the saved parses.

For `.py` and `.pyi` files, `details.symbols` includes names, kinds, and line
numbers for classes and functions. `imports` records module names such as
`python:json`. `declares_dependency` records packages from `pyproject.toml`
and `package.json`. A declaration and an import are separate observations.
Neither establishes which installed file a program will load or whether
a dependency is safe to remove.

## Context maps

A map helps a client choose what to read next. For example, suppose an
agent needs to explain why two hard links appear in separate branches
but only one branch gets credit for their bytes. Start in the package
directory. Then inspect the disk accounting module.

```sh
python -m filegnos map ./filegnos --max-bytes 8192 --limit 100
python -m filegnos find usage.py --language python --repository . --limit 5
python -m filegnos inspect ./filegnos/usage.py
```

1. Check `coverage_complete` and `truncated` in the map. The former describes
   scan coverage for the owning root. The latter indicates that the map
   omitted nodes. A complete scan can still yield a truncated map.
2. Locate `usage.py` in the map or search for the filename. Map paths are
   relative to the requested directory. In this example, pass
   `./filegnos/usage.py` to `inspect` from the repository root.
3. Check `semantic_status` and `details.metadata.parser`. If Python analysis
   succeeded, use the line numbers for `_owner` and `aggregate` in
   `details.symbols` to read the relevant source. The symbol list shows
   where to look. The implementation explains the tie-breaking rule.

For example, the following two entries come from `details.symbols` for
[`usage.py`](../filegnos/usage.py) at revision `3066e0c`. Line numbers can
change after an edit. Refresh the index before relying on them.

```json
[
  {"name": "_owner", "kind": "function", "line": 30},
  {"name": "aggregate", "kind": "function", "line": 48}
]
```

**Why narrow the map?** In the
[first Linux field test](linux-storage-and-ai.md), a map of `/` with a
1,000-node limit contained 868 projects and 132 repositories. No regular
files fit in that selection. Narrowing the directory can be more useful
than increasing the byte limit. For totals across the indexed subtree, use `usage`.

### Limits and missing results

- `map` considers repositories and projects first, followed by manifests,
  models and model or engine candidates, source files, then other entries.
  Within a group it sorts by descending apparent size and then path.
  It does not rank files by relevance to a question.
- `--limit` controls candidate count, from 1 to 1,000 in the CLI.
  `--max-bytes` limits compact JSON on standard output, including the header
  and without a trailing newline. The CLI accepts 512 to 1,048,576 bytes.
  A header that cannot fit causes an error. A node that cannot fit is
  omitted, and later, smaller nodes may still fit.
- Each node includes at most eight symbols and eight relationships.
  `details_truncated` marks omitted details at this stage. Use `inspect`
  or the API's `get` to see the stored record. Even that record can have
  `details.metadata.truncated` set by the extractor.
- The API's `context` method accepts up to 60,000 bytes for the result.
  The client may need additional calls or direct file reads. The
  [agent evaluation plan](../REFERENCE.md#how-to-test-filegnos) measures
  those costs separately from the index's own query time.

## Model files and runtimes

### Find inference engine candidates

After indexing the directories containing your tools, list recognized
commands from all saved roots. These queries do not launch anything.

```sh
python -m filegnos engines --limit 20 --offset 0
python -m filegnos find --category inference_engine_candidate --limit 20
```

`engines` returns one row per recognized path, including related programs.
For example, `ds4-server`, `ds4`, and `ds4-agent` belong to DwarfStar and have
the roles `server`, `cli`, and `agent`. OpenCode is a client. `splash` is the
CLI candidate for [Inco's Apple-silicon runtime](https://github.com/incoai/splash).
A name match does not verify a particular installation. The category filter in `find` returns full
nodes for engine candidates only.

Where one matching package record is available, the engine row can include
a producer or author, version and the path to the metadata.
The first writer opening an older index queues those records for enrichment.
The next enrichment pass can supply these fields without a new scan.
In [F5 Engines](tui.md#directory-search-and-evidence), a `*` before the
producer means the name comes from the bundled Library because package
metadata did not supply it. The version always comes from the indexed package.

An application using the [engines API](api.md#list-engine-candidates) can
choose among installations, recheck permissions and file identity, and
verify that the selected server can load the requested model. An empty
list can also mean the relevant directories have yet to be indexed.

### Trace model files

An extension can suggest a model format. A model store may instead use
digest-based filenames with no extension. To trace a model in an Ollama
store, index a directory containing **both** `manifests` and `blobs`.
Replace the example paths with your store and a tag that exists there.

```sh
python -m filegnos scan /path/to/models --enrich 100
python -m filegnos status
python -m filegnos find --category model_candidate --limit 10
python -m filegnos find --category model --limit 10
python -m filegnos relations /path/to/models/manifests/registry.ollama.ai/library/example/latest
```

Search and status cover the database. If the manifest is still pending,
run `enrich` before interpreting an empty relationship list. For an
`ollama_blob` relationship, `target` is the declared digest and
`evidence.role` identifies the layer. The `file` field contains the matching
indexed regular file in the same root, or `null`. A missing match can reflect
an exclusion, an incomplete scan, an outdated checkpoint, or an absent blob.
Filegnos validates the digest syntax and looks up the expected path.
It does not hash the blob to verify its contents.

`status.ollama` reports references, unresolved references, unique blobs, and
their logical bytes. In the [second Linux run](linux-storage-and-ai-follow-up.md#second-run),
40 references matched 34 distinct blobs. Counting references as files would
have overstated the number of blobs.

| Evidence | How to interpret it |
| --- | --- |
| GGUF | The parser checks v2/v3 headers and selected metadata. Check the tensor count, parser status, and download markers separately. A vocabulary can have zero tensors. |
| Safetensors | The parser checks the JSON header and tensor descriptors. Header checks alone cannot establish that the weights are usable or compatible with MLX. |
| MLX | Look for a framework declaration in the Safetensors header or an indexed sibling configuration. A generic quantization setting alone cannot identify MLX. Use `models --verify` to refresh header evidence for previously indexed containers. |
| `config.json` | Selected fields describe the declared configuration. A runtime still needs to check compatibility. |
| ONNX | The candidate record can flag a path under `test` or `tests`. An extension alone cannot identify the intended use. |
| `.pth` under `site-packages` or `dist-packages` | A text check reads up to 8 KiB within the file budget. ZIP or pickle signatures are hints only. Filegnos never unpickles the data. |
| `engine_context` | Names, locations, and manifests can connect a candidate engine to libraries, installations, and weights. Libraries retain their category. Runtime compatibility remains `unknown`. |

A `.safetensors` symlink can point to an extensionless regular file through
up to 40 symlinks. Each hop must be indexed in the same root. Cycles, missing
targets, excluded paths, and paths through linked directories cannot supply
this hint. Filegnos checks the chain before and after reading the final
regular file. The alias selects a parser. The parser still has to recognize
the header.

After an upgrade, rescan each root to rebuild alias information, then run
`enrich` for pending candidates. A targeted refresh of an intermediate
link also updates alias relationships in that root.

### Verify and compare models

After scanning and enriching the stores of interest, choose a command below.
A plain `models` query lists recognized containers from the checkpoint.
`--compare` and `--hash-all` can read entire files. An optional indexed path
restricts **both** the report and the reads to that file or subtree.
Omit it to compare across roots.

```sh
python -m filegnos models
python -m filegnos models /path/to/models --verify
python -m filegnos models --compare
python -m filegnos models /path/to/models --hash-all
```

**Read the inventory.** Each entry in `files` separates `architecture`,
`model_name`, `variant`, `quantization`, and registry `tags`. Header values
take precedence over compatible hints from small Ollama configuration
blobs. A filename or an unambiguous Hugging Face snapshot can supply a
missing name. Check `evidence` before relying on a label.

An indexed Ollama manifest must reference the exact layer path to establish
`source=installed`. A copy with the same digest elsewhere keeps its own
source. Filegnos uses path hints for `download`, `working_copy`, and `cache`,
with `local` as the fallback. Inspect the layer `role` separately. Projectors,
adapters and vocabularies do not count as installed weights. A blob may
have multiple tags. Hard links share one entry and appear in `hard_links`.

Use `summary.by_architecture` to compare all logical bytes with
`installed_weight_bytes`. One architecture can span multiple models,
variants and copies. The installed tally excludes known incomplete or
invalid weights. Until verified, a referenced file can still be truncated.
These counts concern recognized files and do not establish runtime readiness.

**Check completeness.** `--verify` refreshes storage evidence and parses up
to 32 MiB of header data per recognized file, separately from the enrichment
budget. It validates GGUF v2/v3 and Safetensors descriptors, including
type, shape, alignment and the last byte of every tensor. `layout.layout_status`
is `checked`, `incomplete`, `invalid`, or `unsupported`. Consult `reason`,
`expected_min_bytes`, and `tensors_out_of_bounds` to diagnose truncated
files. A download marker is separate evidence. A checked layout can still
contain corrupt values or have an incomplete filename marker.

**Choose which files to hash.** Both options include verification.

- Use `--compare` to look for duplicates. Filegnos selects distinct files
  that share a size or a tensor schema with another file in scope.
- Use `--hash-all` to save a whole-file SHA-256 for every recognized model
  in scope, including unique files. Files still classified as
  `model_candidate` are outside this pass.

Each uncached hash requires a full read, using at most two readers at once.
The first pass over a large collection can read hundreds of gigabytes.
Pass a file or directory to limit the work. Check `verification.hashed_bytes`,
`verification.hashed_files` and `verification.hashes_reused` to see the cost.
Filegnos reuses saved digests while the file fingerprint and layout remain
unchanged. A plain `models` query and the terminal atlas only read the index.
The atlas shows the first 12 hexadecimal digits in **Hash** and all 64 in
the inspector's **Record** tab. Compare the full values to confirm a match.

If a file changes during comparison, rescan it and rerun enrichment.
A concurrent index update takes precedence over the comparison.

| Result | Evidence |
| --- | --- |
| `binary_duplicates` | Identical whole-file SHA-256 across distinct files. `logical_extra_bytes` counts all but one file in a group. |
| `equivalent_weights` | Different container hashes but matching named tensors, including type, shape, length and each payload's SHA-256. Tensor order, padding and header differences have no effect. Tokenizers or other metadata can still affect behavior. |
| `shared_extents` | Matching fully shared Btrfs extent maps observed in one pass on the same filesystem. A Linux FIEMAP query can also report partial sharing in `storage.shared_bytes`. Missing evidence stays unknown. |

Storage sharing can change independently of file contents. Use `--verify`
to refresh it. The same file can appear in more than one group. Snapshots,
compression, additional links and other owners affect the result of deleting
a file. Filegnos leaves `reclaimable_bytes` unknown and never deletes copies.

## Disk usage

Use `tree` for one level, `browse` for interactive navigation, and `usage`
for a JSON report. All three commands count regular files under the requested
path. Directories group their descendants, and symlinks contribute zero bytes.

```sh
python -m filegnos tree . --metric logical-unique --limit 30 --offset 0
python -m filegnos usage . --metric allocated-unique --limit 10
python -m filegnos browse . --metric logical-paths
```

| Metric | What it counts | Corresponding database-wide field in `status` |
| --- | --- | --- |
| `logical-paths` (default) | Apparent file size once per path, as in `tree_size` | `apparent_bytes` |
| `logical-unique` | Apparent size once per known device and inode pair | `unique_file_bytes` |
| `allocated-unique` | Allocated bytes (`st_blocks × 512`) once per known pair, where available | `unique_allocated_bytes` |

For example, a 64 MiB sparse file with two hard links and 4 KiB of reported
allocation contributes 128 MiB, 64 MiB, and 4 KiB respectively, if both
names are in scope. Compression, shared extents, and snapshots can all
affect the space a deletion would actually free.

### Read a usage report

Check two independent flags before interpreting `total_bytes`.

- **`coverage_complete`** indicates whether scan errors affect the requested
  path or its descendants. Check `gaps` for details. Retained records can
  contribute bytes even when Filegnos could not revisit a directory.
- **`measurement_complete`** indicates whether the selected metric has the
  data it needs. Each unknown identity counts separately by path. Missing
  block counts contribute nothing to the allocated subtotal. If two paths
  disagree about one inode after a targeted refresh, unique totals use
  the largest recorded value for each measurement. Check
  `unknown_identities`, `unavailable_blocks`, and `inconsistent_identities`.

In the unique views, Filegnos assigns a file to one name before grouping.
Model and engine candidates and recognized models take precedence, followed
by manifests and source, then other specific categories, then generic files.
The lexicographically first path breaks ties. The `aliases` list records
the other paths and their selected owner. Entering a subdirectory changes the
scope, so the owner can change.

For a directory, the full branch totals and the category totals each add up
to `total_bytes`. `--limit` and `--offset` page the branches, aliases, and
coverage gaps independently. `truncated` signals omitted details.
`shared_bytes` counts files with names in multiple immediate branches once
at the parent. Each participating branch also reports the bytes it shares. Do not add those
branch-level shared counts together.

### Navigate the terminal browser

`browse` lists up to 30 entries per page in descending order of the selected
metric. Enter a number to open a directory or inspect an entry. Use `u` to
go up, `n` and `p` to change pages, `i` for directory details, `s` for status,
and `q` to quit. Press `e` to prioritize the current subtree and process up to
25 pending files. The batch can continue elsewhere if that subtree runs out
of work. Use `find` for searches.

The terminal labels `inaccessibile` and `parziale` indicate an inaccessible
path and partial coverage, respectively. A question mark can indicate that block
counts are unavailable. Use the JSON report for the exact flags.

## Local API

For an interactive session on Linux or macOS, use `./filegnos.sh` with the
[TUI extra installed](tui.md#install-and-start). The launcher reuses a
service or starts one until you quit. After an abrupt exit, restart with
`./filegnos.sh` or `serve` to recover the abandoned socket automatically.
Leave `index.lock` in place. See [connection and index checks](tui.md#connection-and-index-checks)
if a query fails.

Start a server for the indexed checkout. In a second terminal in the same
directory, run the `request` commands.

```sh
python -m filegnos serve --datagram
```

```sh
python -m filegnos request '{"jsonrpc":"2.0","id":1,"method":"status"}'
python -m filegnos request '{"jsonrpc":"2.0","id":2,"method":"search","params":{"category":"repository","limit":5}}'
```

The server prints its capabilities at startup. The primary transport is a
Unix domain stream socket. `--datagram` also attempts to enable datagrams.
Both commands use `~/.filegnos/run/index.sock`. To serve another database,
stop the current server and run `python -m filegnos --db PATH serve`.
Clients running under the same account can query every root in that database.
Use separate OS accounts and databases when clients need different access.
See [socket permissions](api.md#socket-paths-and-permissions) for home directory
requirements.

The socket API is read-only. The atlas can start a separate local scan
with **Ctrl+R**. The server itself processes up to ten
pending files per batch by default. Use `--enrich-batch 0` to disable
enrichment. To detect external changes, run `scan` on the same database or
restart the server with polling enabled.

```sh
python -m filegnos serve --watch . --interval 30
```

Repeat `--watch` for additional roots. The server opens its socket before
starting the background writer. That writer handles scans and enrichment.
A separate read-only SQLite connection serves the last committed data, so
a new inventory can appear empty until the first scan commits.
Polling revisits metadata and reuses valid analysis. The interval starts
after a pass finishes and defaults to 30 seconds, with a minimum of one
second. Stop the server with Ctrl+C.

The [API reference](api.md#methods) lists methods, parameters, socket
permissions, Windows support, frame limits, and error handling. For example,
if a response exceeds the 65,536-byte frame limit, try a smaller page.
A single oversized `get` record cannot be paginated.

## Historical benchmark

The [saved benchmark](benchmark.json) predates the standalone repository.
It covers one run on Windows 11 build 26300, CPython 3.14.11, AMD64, and
12 logical CPUs. The fixture contained 10,000 small Python files in 101
directories. File creation warmed the OS cache. The test included no
cold-cache run or comparison with other tools.

| Operation | Elapsed time | Work observed |
| --- | ---: | --- |
| Initial metadata scan | 3.628 s | 10,101 nodes, zero file content reads |
| Initial enrichment | 24.652 s | 10,000 files, 507,780 bytes read |
| Full scan with no changes | 3.791 s | 10,100 directory entries enumerated again |
| Enrichment after that scan | 0.091 ms | Zero files processed, zero bytes read |
| Targeted scan and enrichment | 384.4 ms + 36.1 ms | 1,000 entries enumerated, 10 files reanalyzed, 510 bytes read |
| List up to 30 children | 0.949 ms median, 1.563 ms p95 | 100 queries |
| Reopen the database and list children | 7.494 ms | No filesystem scan |

The database file measured 23,126,016 bytes. The unchanged scan illustrates
where reuse matters. Filegnos still walked the tree, but the subsequent
enrichment pass had no work left. These timings do not measure an agent's
accuracy, total token use, or time to complete a task.

To run the same fixture size on your checkout, keep the output separate
from the historical data.

```sh
python -B tools/benchmark_filegnos.py --files 10000 --output .filegnos/benchmark.json
python -B -m unittest discover -p 'test_filegnos*.py'
```

The script creates a temporary fixture under `.filegnos/bench` and removes
it afterward. It checks initial completion, reuse after an unchanged scan,
and reanalysis of the changed files. For more detail, see the
[evaluation plan](research.md#evaluation-plan), [platform checks](validation.md),
and [development guide](HANDOFF.md).
