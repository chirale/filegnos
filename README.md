# Filegnos

Filegnos builds a local, reusable index of files, projects, and model stores.
Query it from a terminal or let a local tool or AI agent ask for a small map
of a directory before deciding which files to open.

**Python 3.11+ · Standard-library core · SQLite · Works offline · Optional Textual TUI**

## Why Filegnos exists

A developer looking for the right Python file may find both the checkout and
an installed copy under `site-packages`. A model manager may need to trace a
manifest to a blob with no file extension. A disk usage tool has to decide
whether two paths to the same file should count twice.

Each tool could walk the same directories and reconstruct those relationships
on every run. Filegnos saves the observations, records the evidence behind
each classification, and reuses the analysis when file metadata matches.
You can ask which project a path belongs to, which files need more analysis,
and which parts of the directory tree the scan could not read.

In one [Linux inventory](docs/linux-storage-and-ai.md), 150,930 of 492,964
source paths passed through `site-packages`. On the same machine, counting
each hard link separately added 13.29 GiB to the logical total.
A code search needs the context of each path.
A disk usage report may need to count the underlying file only once.

## Open the terminal atlas on Linux or macOS

With the TUI dependencies installed, run `./filegnos.sh` from the checkout.
For a fresh checkout, use Python 3.11 or later.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[tui]"
./filegnos.sh
```

Press **Ctrl+R** or choose **Ctrl+R Scan** in the top menu to
[scan a directory](docs/tui.md#scan-a-directory). Enter a path such as
`./filegnos` and press **Enter**. The atlas shows progress and refreshes
automatically. Opening the atlas alone never starts a scan.

If you prefer `uv` with Python 3.14, replace the first two commands with
`uv venv --python 3.14 .venv` and `uv pip install --python .venv/bin/python -e ".[tui]"`.
The same launcher works without activating the environment.

The launcher reuses a running service or starts one for this session.
After a crash, both the launcher and
`serve` recover an abandoned private socket automatically. Leave the socket and
lock file in place. **F10** or **Ctrl+Q** closes the atlas
and stops only the service it started. Use `./filegnos.sh --offline` to read the
Library without a service. In Apple Terminal, click a portrait and choose
**Open PNG in Preview** to see it at full resolution. See the
[startup and troubleshooting guide](docs/tui.md#connection-and-index-checks)
for `Cannot query`, timeouts and index checks.

## Try the CLI in this checkout

From the repository root, run these commands with Python 3.11 or later.
Use `python3` if that is the interpreter name on your system.

```sh
python -m filegnos scan .
python -m filegnos find --language python --repository . --no-venv --no-dependency --no-cache --summary --limit 5
python -m filegnos map ./filegnos --max-bytes 8192
python -m filegnos inspect ./filegnos/core.py
```

1. `scan` saves metadata, then analyzes up to 100 pending files across the
   database. Use `--enrich 0` for metadata only.
2. `find` returns up to five matching paths in this Git checkout.
   `summary.ast` shows how many matching Python files have been parsed
   across **all** results. If work is pending, run `python -m filegnos enrich`.
3. `map` returns compact JSON with paths, classifications, and any available
   symbols and relationships. `truncated` tells you whether nodes were omitted.
4. `inspect` shows the saved record for one path. For a Python file, check
   `details.symbols` for definitions and line numbers. Open the source to
   verify the implementation.

The default database is `~/.filegnos/index.sqlite`. All working directories
share the same index for your account. Filegnos leaves earlier project
indexes in place. Pass `--db .filegnos/index.sqlite` before the subcommand
to use a previous checkout-local database. Keep the index private. It
contains paths, symbols, and selected metadata.

To install the `filegnos` command, run `python -m pip install .`. The build
uses [setuptools](pyproject.toml). Running from a checkout requires no install.

For a separate [terminal client](docs/tui.md), including on Windows, install
`python -m pip install ".[tui]"`, start `python -m filegnos serve`, and run
`filegnos-tui` in a second terminal. The atlas offers a directory tree,
category area map, structured search, engine
register and an English offline encyclopedia with grayscale illustrations,
automatic terminal graphics detection and Unicode fallback.
Use `filegnos-tui --offline` to open the library without a running service.
The Library opens on the project README. Each of its 73 encyclopedia cards
has a captioned illustration. Choose **Image credits & PNG generation** to see
[attributions, rendering details and a larger view](docs/portrait-artwork.md).
Use `--images unicode` to skip graphics detection. Native PNG display requires
Python 3.12+ and a compatible terminal; Python 3.11 uses the Unicode rendition.
The atlas queries the read-only socket API through the reusable stdlib
`filegnos_client` package. A confirmed scan writes locally to the connected
service's database.

## Choose a query

| Question | Command |
| --- | --- |
| What did the last scan cover? | `python -m filegnos status` |
| Which modules does this file import? | `python -m filegnos relations ./filegnos/core.py` |
| Where are the largest branches, counting hard links once? | `python -m filegnos tree . --metric logical-unique` |
| How many allocated bytes did the filesystem report? | `python -m filegnos usage . --metric allocated-unique` |
| Which paths have evidence of a recognized model format? | `python -m filegnos find --category model` |
| Which models are installed, cached, or partly downloaded? | `python -m filegnos models` |
| Which inference engines and related commands appear in the index? | `python -m filegnos engines` |
| How do I navigate the saved directory tree? | `python -m filegnos browse .` |
| How do I open the terminal atlas and encyclopedia? | `./filegnos.sh` from a Linux or macOS checkout, or `filegnos-tui` with a running service |

Queries read the saved inventory. After editing `filegnos/core.py`, run
`python -m filegnos scan . --changed ./filegnos/core.py` to refresh its
parent subtree. Run a full `scan .` when you do not know what changed.
A full scan still visits the directory tree. It can reuse previous content
analysis for unchanged files.

A scan inside a registered root refreshes a view of that root. Scanning
a parent directory consolidates the smaller roots. Configure exclusions
on the owning root. If analysis marks a file `stale`, rescan its path
before retrying.

For [model verification](docs/guide.md#verify-and-compare-models), run
`python -m filegnos models --verify` after enrichment. This checks tensor
ranges and records filesystem sharing where available. To compare potential
duplicates, use `python -m filegnos models --compare`. This can read hundreds
of gigabytes. Subsequent `models` queries use the saved results.

## Use Filegnos from a local client

Start the server with `python -m filegnos serve` if one is not already running.
In a second terminal, request a map of the package. The server resolves
relative paths from its working directory, so start it in this checkout
or supply an absolute path.

```sh
python -m filegnos request '{"jsonrpc":"2.0","id":1,"method":"context","params":{"path":"./filegnos","max_bytes":8192}}'
```

The [local API](docs/api.md) supports read-only requests over a Unix domain
socket. The server can process pending files and poll directories with
`--watch`. A background writer updates the database while a separate
read-only connection serves the last committed inventory. Both `serve` and
`request` use `~/.filegnos/run/index.sock`. Only one server can run per home
directory, even when you select a different database with `--db`.

For an agent, the map is a starting point. Its byte limit applies to one
JSON result. It cannot predict how many tokens a task will take. The
[guide](docs/guide.md#context-maps) shows how to follow a map back to source.
The [research review](REFERENCE.md) describes how to test whether that helps
an agent finish a task.

## Scope and limitations

- `find` matches path substrings and filters. Filegnos extracts Python symbols
  and import names but does not resolve calls across files.
- Extractors inspect selected headers and manifests without running indexed
  programs or loading model weights. A recognized container may be incomplete
  or incompatible with a particular runtime.
- Check scan coverage and measurement completeness before using disk totals.
  Shared storage can make the space freed by deletion hard to predict.

## Documentation

- [User guide](docs/guide.md) covers scanning, analysis, queries, and the [historical benchmark](docs/guide.md#historical-benchmark).
- [API reference](docs/api.md) describes methods, limits, and error handling.
- [Linux field report](docs/linux-storage-and-ai.md) and [follow-up measurements](docs/linux-storage-and-ai-follow-up.md) document how the tools behaved on one system.
- [Design notes](docs/research.md) and [open work](TODO.md) explain implementation choices and remaining questions.
- [Development guide](docs/HANDOFF.md) and [platform validation](docs/validation.md) cover the code, test suite, and CI.

## License

Filegnos software is distributed under the [Apache License 2.0](LICENSE).
See [NOTICE](NOTICE) and the [original MIT notice](licenses/MIT-SMOA.txt)
for attribution. The encyclopedia records the separate
[CC BY, CC0 and public-domain status of its images](filegnos_tui/content/portraits/SOURCES.md).
The optional TUI installs separately licensed dependencies, including the
LGPL renderer described in [dependency notices](licenses/DEPENDENCIES.txt).
