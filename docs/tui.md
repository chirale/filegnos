# The Filegnos terminal atlas

The optional terminal interface queries the local read-only Unix domain
socket API. It combines an XTree-style directory browser, a disk area map and
an offline encyclopedia. The blue desktop, function-key menu and monochrome
gazette are original designs inspired by classic DOS utilities and strategy
game reference screens. No game assets or portraits were copied.

## Install and start

### One terminal on Linux and macOS

Use Python 3.11 or later. In a fresh checkout, install the interface once
and launch the atlas.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[tui]"
./filegnos.sh
```

To use `uv` and Python 3.14, replace the first two setup commands with these.

```sh
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -e ".[tui]"
```

For later sessions run `./filegnos.sh` or `sh filegnos.sh`. The script prefers
the checkout's `.venv/bin/python`, then `python3` on your PATH. It keeps your
working directory and forwards the TUI arguments. For example, use
`./filegnos.sh --images unicode` or `./filegnos.sh --offline --article engines/splash`.

The launcher checks the default socket. It reuses an existing API v1 service,
including one serving a custom database. If the socket is missing or
[safely identified as abandoned](api.md#socket-paths-and-permissions), it opens
the default index with the same initialization and migrations as `serve`,
then starts a local stream service with a read-only query connection.
The launcher starts no polling, enrichment or scan automatically. A new
index starts empty. Press **Ctrl+R** to [scan a directory](#scan-a-directory).
After scanning in another terminal, press **F8** to reload the roots.
**F10** or **Ctrl+Q** stops only a service started by this session. Other
clients sharing it lose their connection when that session ends.

### Separate service and client on all supported platforms

For a service that stays up between sessions, or to enable background
enrichment, run these commands from the checkout in a Python environment
with pip. Replace the sample path with a directory you want to scan.

```sh
python -m pip install ".[tui]"
python -m filegnos scan /path/to/your/files
python -m filegnos serve
```

Leave the service running and use the same Python environment in a second
terminal. Either command below starts the standalone client.

```sh
filegnos-tui
# Equivalent, including when running directly from a checkout:
python -m filegnos_tui
```

On Windows, replace the example scan path with a Windows directory and use
the name of your Python 3.11+ interpreter. The client supports native Windows
Unix sockets, including Python builds which omit `socket.AF_UNIX`.

```sh
filegnos-tui /path/already/in/the/index
filegnos-tui --offline
filegnos-tui --offline --images unicode
filegnos-tui --article engines/splash
filegnos-tui --offline --article engines/splash
filegnos-tui --docs /path/to/filegnos/checkout
filegnos-tui --docs /path/to/filegnos/checkout --article project/REFERENCE.md
filegnos-tui --socket /absolute/path/to/index.sock --timeout 15
```

The default endpoint is `~/.filegnos/run/index.sock`. Both `--socket` and
`--offline` disable automatic service startup in the shell launcher.
`--socket` selects a client endpoint. The server CLI uses a fixed per-user
endpoint. `--timeout` bounds each TUI request (default 30 seconds, maximum
300). Browsing the saved inventory never runs an engine or reads indexed
file contents.

Use an 80×24 terminal or larger; 120×40 gives more room to the gazette and
metadata. Unicode box-drawing and block characters produce the intended look.
Menus, fields, selectors and command bars use one terminal row at every size.
Dropdown choices overlay the current view, with an inverse-color keyboard
focus. The small layout narrows the portrait column; tables can scroll
horizontally.

## Scan a directory

Press **Ctrl+R** or choose **Ctrl+R Scan** in the top menu. Edit the
current directory in the dialog. With an empty index, the field starts
with the launch path or the atlas's working directory. The atlas expands
`~` and resolves relative paths against its own working directory.

Both options start checked.

- **Include subdirectories** walks the entire tree. Clear it to update
  only immediate entries. Previously indexed subtrees under retained
  directories remain available with partial coverage. Keep it checked
  when combining existing roots or scanning below an unindexed parent.
- **Semantic enrichment** analyzes up to 100 pending files across the
  database, including other roots. Clear it for a metadata-only scan.

Check **Destination index**, then press **Enter** in the path field or
choose **Scan · Enter**. **Cancel · Esc** or **Esc** dismisses the dialog.
The scan runs in the background and shows progress. Choose **Stop · Esc**
or press **Esc** to stop. Stopping before the metadata commit rolls back
the scan. Stopping during enrichment keeps the saved metadata. The atlas
refreshes automatically. **F9** only reloads the saved view.

The atlas uses a local writer for the connected service's database,
including one selected with `--db`. Scanning requires the default private
socket and a service that reports its database path. It is unavailable
with `--socket`, while disconnected, or with an older service that omits
the path. After starting offline, press **F8** to connect to a running
default service.

## Connection and index checks

`Cannot query` reports a transport failure. Check the socket before
considering a rebuild. **F7** shows connection details, **F8** retries
and **F6** opens the offline Library. With the service running, use these
commands in the checkout to test the socket and the default database separately.

```sh
python -m filegnos request '{"jsonrpc":"2.0","id":1,"method":"capabilities"}'
python -m filegnos status
```

Use `.venv/bin/python` in place of `python` if you followed the one-terminal
setup. A successful `capabilities` reply identifies the service without
aggregating the inventory. The CLI's `status` opens the database directly
and can initialize a missing index. For a service started with `--db PATH`,
use `python -m filegnos --db PATH status` to check the same inventory.

| Symptom | Next step |
| --- | --- |
| Socket missing or “No such file or directory” | Start `./filegnos.sh`, or leave `python -m filegnos serve` running in another terminal and press **F8**. Check that the service and client use the same account and home. |
| Connection refused | Restart with `./filegnos.sh` or start `python -m filegnos serve` in another terminal. Both recover abandoned private sockets on Linux and macOS. A standalone `filegnos-tui` or `request` only connects. |
| Server already running or unsafe socket path | Check for another atlas session or service and inspect `ls -ld ~/.filegnos ~/.filegnos/run ~/.filegnos/run/index*`. Leave the socket and `index.lock` in place. The lock file normally remains after exit. |
| Permission error | Check [home and socket permissions](api.md#socket-paths-and-permissions). Use the same ordinary account throughout. Never make the socket public. |
| A method timed out | Try `./filegnos.sh --timeout 60`. Requests run sequentially. Totals for a large subtree can take longer than the directory listing. The list remains available if accounting fails. Press **F9** to retry from Tree. |
| No roots or path not indexed | Check the selected database and scan the intended directory. The positional path selects an existing entry. Use an absolute path if the server started elsewhere. |

If SQLite reports a malformed database, stop writers first. Use the same
Python interpreter as Filegnos to check the existing database in read-only
mode. This also reads committed changes in the write-ahead log.

```sh
python - <<'PY'
from contextlib import closing
from pathlib import Path
import sqlite3
path = Path.home() / ".filegnos/index.sqlite"
with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
    print(db.execute("PRAGMA integrity_check").fetchone()[0])
PY
```

`ok` indicates that SQLite found no structural errors. If SQLite cannot open
the file, check the path and access to the directory and WAL files first.
An open failure alone does not establish corruption. This check can take
time and does not measure scan freshness. If it reports corruption, preserve
the database and any `-wal`, `-shm` or `-journal` files together. Restore a
known good backup or [scan into a different database](guide.md#choose-a-database-and-scan-roots)
and serve it with `python -m filegnos --db PATH serve` after stopping the
old service. A timeout alone is no reason to discard the index.

## Keys and views

| Key | View or action |
| --- | --- |
| F1 | Help and accounting explanations |
| F2 | Directory tree and paginated file table |
| F3 | Area map of existing categories for the current subtree |
| F4 | Search all indexed roots with structured filters |
| F5 | Indexed engine candidates and related commands |
| F6 | Offline encyclopedia and project Markdown |
| F7 | Service capabilities and checkpoint status |
| F8 | Connect or reconnect |
| F9 | Refresh the current view from the saved checkpoint |
| Ctrl+R | Open the scan dialog |
| F10 / Ctrl+Q | Quit |
| Tab / Shift+Tab | Next or previous panel/control |
| Enter | Open the selected directory, inspect a file, or read an article |
| Space | Expand/collapse a tree branch |
| Enter / Up / Down on a selector | Open its choices; arrows move, Enter confirms, Escape cancels |
| Backspace | Parent directory in Tree or Areas, previous source group list or previous Library location |
| Left / Right | Scroll a wide table; select a category inside the area map |
| Escape | Close the current dialog or stop a running scan from the main screen |

All main actions also have buttons. Root and metric selectors are shared by
the directory and area views. Tree branches load on demand, with explicit
next-page nodes instead of an unbounded recursive scan. Previous/next buttons
page through files, search results, engines, relationships and accounting
details. If a response exceeds the API frame size, the client reduces that
page's limit and retries at the same offset.

### Directory, search and evidence

Enter on a directory in the file table changes the current subtree. Enter on
a file opens the inspector on **Record**, before **Metadata & symbols**.
Record shows the path, size, category and analysis state. Choose a `↗`
button in the **Library** column to open the article for that field.
For models, the release name and the recorded architecture are separate
clues. For example, `DeepSeek-R1-Distill-Qwen-7B` opens the DeepSeek card,
while `qwen2` opens **Architecture** on the Qwen card. These links suggest
further reading. Unknown names and codes keep their values with no family
link. An Ollama store links to the Ollama dossier.

Use **← Back** or **Backspace** to retrace article links and return to the
open Record with the same scroll position and focus. Inside the search
box Backspace edits the query. Choosing another view directly ends that
visit to the Library.

Source files include language and project context. Engine commands show
the role, producer credit, version and package path when available.

For a model, check its identity, architecture, variant, quantization, tags
and download status. **Role** links weight files to **Model weights**.
The **Tensors** row links the declared count to an explanation of tensor
shapes, types and storage. **Tensor data** shows the payload size when
layout verification can measure it.

An explicit MLX declaration adds **MLX** beside the container in Search.
In Record, **Format** links to the container article and **Framework**
links to the MLX article. The latter identifies the source of the declaration.
Runtime compatibility remains untested.

Record explains recognized terms in the variant and
model name. For example, `27B` means about 27 billion parameters and
`Q4_K_M` identifies a mostly 4-bit quantization preset. Terms in a filename
are clues. Open **Metadata & symbols** for the saved evidence, or use the
other tabs to inspect relationships and a bounded context map.

Search exposes the API's category, language, exact repository and manifest
filters and its three-state virtual environment, cache and dependency filters.
Search and Engines keep logical file size visible on the left while you scroll.
The line below each table gives the selected path. Enter opens its evidence.

**Models** lists recognized containers. **Model candidates** lists possible
models, including files awaiting analysis. **Name from** distinguishes saved
metadata and Hugging Face aliases from clues such as a filename or snapshot
path. For a generic name like `model.onnx`, the label includes the parent
folder. When the server advertises `model_order`, it orders both views by
model name, whole-file SHA-256 and path across all pages.

In **Models**, the **Hash** column shows the first 12 hexadecimal digits of
a saved whole-file SHA-256. Open **Record** to compare the full 64 digits.
A dash means there is no current digest. **Model candidates** hides the
column on pages without digests. The TUI never reads the weights or starts
a hash calculation. To fill missing values, run
`python -m filegnos models /path/to/models --hash-all` for all recognized
models in that directory, then refresh with F9. Use `--compare` to limit
hashing to potential duplicates. Each uncached digest requires a full file
read. See [Verify and compare models](guide.md#verify-and-compare-models).

**Source code** opens a list of groups across all roots. Each row shows
the Git repository, application, file count and total logical size. An
application is a project with an indexed manifest. Its name comes from
the parsed manifest when available, otherwise from its directory. A Git
repository can contain several applications or have no manifest at all.
The overview counts each source path once.

Use the selector to see just Git projects, applications outside Git,
dependencies, virtual environments, caches or other files. Dependencies such
as `node_modules` stay separate even when they contain their own manifests.
**Enter** lists the group's files by size. **Backspace** or **↑ Groups**
returns to the previous page and selection. **Find** applies the search
fields to individual files across all roots. Older servers without
`source_groups` open the individual source results directly. An empty result
means no matches in the saved observations. Check freshness and coverage in F7.

In **Engines**, Enter opens the selected command's record. **Read engine
dossier** opens its Library article. **Producer** uses indexed package
metadata first. A leading `*` marks a name taken from the Library when the
package does not identify a producer. **Version** comes from package metadata.
A dash marks an unavailable value. When the server supports grouping,
runtime families appear before clients and agents. Runtime compatibility
remains unverified. On servers without the `engines` method, search for
`inference_engine_candidate` to find runtime candidates.

### Disk accounting

The rectangles use `usage.categories` for **all regular files in the selected
subtree**, independent of the current file-table page. No categories are added
by the TUI. Zero-byte categories and categories too small for one terminal cell
remain selectable with the map's arrow keys and in the category table. The
footer reports how many categories have no visible rectangle. Terminal cell
rounding means area is an approximation.

Choose among the server's `logical-paths`, `logical-unique` and
`allocated-unique` metrics. Coverage gaps, unknown or inconsistent identities,
unavailable allocation and shared bytes remain visible. Missing allocation
does not imply zero physical use. Shared bytes are already attributed to their
owner category and are not an additional amount to add to the map.

**Accounting details** exposes the original report with paged branches,
hard-link aliases, exclusions and gaps. Selecting a category opens a search
across **all indexed roots**: API v1 has no exact subtree search filter.

### Offline library

All curated articles are in English. Engines and related tools have creator
or project credits, descriptions, source links and cross-references. The
People section includes Geoffrey Hinton, Alan Turing, John McCarthy, Yann
LeCun, Yoshua Bengio, Fei-Fei Li, Georgi Gerganov and Salvatore Sanfilippo.
Concept cards explain transformers, attention, inference, training,
fine-tuning, parameter counts, mixture of experts, quantization,
quantization-aware training, KV caches, embeddings, backpropagation,
GGUF and safetensors.
The encyclopedia initially opens the project's README, when available. Moving
between views or clearing a filter preserves a later reading selection.

`--article ID` opens Library directly on a specific article. IDs are exact and
case-sensitive: `engines/splash` selects the Splash dossier, while
`project/REFERENCE.md` selects that project filename, regardless of its Markdown
heading. With `--docs`, the ID must exist in the chosen documents or bundled
curated articles. Unknown or empty IDs are argument errors reported before
terminal graphics detection. The option sets only the initial selection;
later navigation and filtering do not return to it. Service connection behavior
is unchanged, so add `--offline` to browse without connecting. The positional
indexed path and `--article` are mutually exclusive initial destinations.

Every encyclopedia card has a captioned grayscale illustration. Project
documents use the full reading area. Click the illustration to open the
enlarged **Image** tab. To open **Credits**, choose **Image credits & PNG
generation** below a card or activate the asterisk at the end of its caption.
With a keyboard, focus either credit control with Tab and press Enter.

The **Credits** tab lists the work, creator, source addresses, rights and
changes. **Copy URL** requests a clipboard copy on supported terminals.
**PNG generation** shows the rendering method, source hash, display mode and,
for portraits, the prompt. **Image** opens a larger view that can scroll.
Esc closes the record and restores the reading position. Filtering searches
the article text without matching credits or prompts.

The [artwork guide](portrait-artwork.md) explains the sources, rendering
process and the use of contextual illustrations for some people and tools.

#### Image rendering

With **Python 3.12+**, the `tui` extra installs `textual-image` for native
PNG graphics. Python 3.11 remains supported and renders the PNGs as Unicode
through Pillow. The core CLI and stdlib socket client have no image dependencies.

Textual uses MIT, Pillow uses MIT-CMU, and the optional `textual-image` renderer
uses LGPL-3.0-or-later. They are installed as separate, replaceable packages;
their code is not vendored into Filegnos. See the
[dependency notices](../licenses/DEPENDENCIES.txt) for source links and
redistribution information. These licenses do not replace Filegnos's Apache-2.0
source license or the photographs' individual rights.

**Apple Terminal** uses a high-contrast Unicode rendering of the bundled PNG.
In `auto` mode Filegnos recognizes `TERM_PROGRAM=Apple_Terminal` outside tmux
and skips Kitty and Sixel queries. A 256-color profile uses 24 indexed grays.
Simpler profiles use shaded characters. Neither Python 3.14 nor forcing a
graphics protocol adds native inline PNG support to Terminal.app.

On macOS, click the portrait, then choose **Image → Open PNG in Preview**
to view the original at full resolution. For keyboard access, focus a credit
control, press Enter, select **Image** and Tab to the button. Only activating
the button asks Preview to open a validated, locally installed PNG.

`--images auto` is the default. On other terminals, before starting Textual's input loop, the client
queries an interactive terminal for Sixel or Kitty graphics support and cell
dimensions. Detection has a 0.6-second total deadline and a bounded response.
It prefers Sixel when both protocols are advertised. Unsupported terminals,
redirected input/output and unavailable renderers fall back to Unicode.
Importing the library, `--help`, and headless tests never query the terminal.

| Option | Behavior |
| --- | --- |
| `--images auto` | Detect native graphics; otherwise render Unicode |
| `--images unicode` | Skip detection and use Unicode on every terminal |
| `--images sixel` | Request Sixel explicitly on an interactive terminal |
| `--images kitty` | Request Kitty graphics explicitly on an interactive terminal |

The overrides are for a compatible terminal which does not answer detection
correctly. They cannot add a missing protocol to a terminal. The selected
mode and detection explanation appear under **PNG generation**.

All rendering converts the source to neutral grayscale. Unicode mode uses
grayscale half-block cells from the **same PNG**, so the subject stays the same.
`NO_COLOR` or `TERM=dumb` uses shaded Unicode characters. If a PNG cannot be
read, or Pillow is unavailable in a manually assembled environment, the
original text illustration is used when one is available. Image reads are limited to bundled
resources; Markdown cannot cause external image downloads or open arbitrary
image paths.

The portrait and article have independent scroll areas. Text can scroll while
the portrait stays in place. Small terminals shrink the portrait column, and
the portrait itself can be scrolled if its caption does not fit. Native
image resources are released on article changes, hiding and exit.

Windows Terminal, iTerm2, Kitty, WezTerm, Konsole and foot are among the
terminals supported by the selected renderer. Terminal versions, multiplexers
and configurations can affect detection. See the upstream
[support matrix](https://github.com/lnqs/textual-image#supported-terminals)
for details; Sixel can flicker during resizing or image scrolling.

Filter the library by section or search its full article text. Related cards
and bundled Markdown links navigate internally. External source URLs are
shown for reference, without network requests or automatic browser launches.

Installed wheels include the project's README, REFERENCE, TODO and `docs/*.md`
as they existed at build time. A source checkout reads those files directly.
`--docs` overrides the project documents with Markdown from the chosen
directory and its immediate `docs` child. The loader bounds document sizes
and count and ignores links outside that directory. This is separate from the
socket inventory; it never reads indexed user files to build the encyclopedia.

## Build another client

`filegnos_client` uses only the Python standard library. It has no imports
from `filegnos`, SQLite or Textual. `filegnos_tui` uses that public package and
the documented wire contract, with Textual installed only by the `tui` extra.
The core CLI continues to have no runtime dependencies.

```python
from filegnos_client import Client, ClientError, RemoteError

client = Client(timeout=5)
try:
    capabilities = client.capabilities()
    for root in client.status()["roots"]:
        print(root["path"], root["complete"])
    if "engines" in capabilities["methods"]:
        for candidate in client.iter_items("engines", page_size=50):
            print(candidate["engine"], candidate["path"])
except RemoteError as error:
    print("Server error:", error.code, error)
except ClientError as error:
    print("Cannot query the service:", error)
```

`call(method, **params)` returns the `result`, raising a typed exception for
transport, protocol or remote errors. Each call opens one bounded stream
connection. `iter_items` is for list-returning methods such as `children`,
`engines`, `relations` and search without `summary=True`. See the
[API contract](api.md) for wire framing, permissions, limits and all parameters.

Pagination does not pin a database snapshot. A concurrent scan or enrichment
can change successive pages. Refresh when results appear inconsistent; the
client cannot provide stronger snapshot guarantees than the server.

## Verify the interface

```sh
python -m unittest test_filegnos_launcher test_filegnos_client test_filegnos_library
python -m unittest test_filegnos_portraits test_filegnos_portrait_integration test_filegnos_credit_links test_filegnos_treemap test_filegnos_tui test_filegnos_tui_density
python -B tools/check_filegnos.py --require-platform-capabilities
python -m build
```

The TUI tests run headlessly with Textual's Pilot and include an actual socket
service. When the optional dependencies are absent, UI tests skip while the
stdlib client and library tests still run. A separate CI job installs the TUI
extra on Python 3.11 and 3.12 on Linux and Windows and Python 3.12 on macOS.
The [full macOS suite](validation.md#continuous-integration) uses `uv` and the
TUI extra on Python 3.11 and 3.14. A pseudoterminal test checks the launcher and the Unicode
portrait emitted for Apple Terminal. Protocol tests use bounded simulated
terminal replies and actual Sixel encoding; headless tests do not claim a
visual certification of every terminal emulator.
