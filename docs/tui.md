# The Filegnos terminal atlas

The optional terminal interface is a read-only client of the local Unix domain
socket API. It combines an XTree-style directory browser, a disk area map and
an offline encyclopedia. The blue desktop, function-key menu and monochrome
gazette are original designs inspired by classic DOS utilities and strategy
game reference screens. No game assets or portraits were copied.

## Install and start

Use Python 3.11 or later. From a checkout:

```sh
python -m pip install ".[tui]"
python -m filegnos scan /path/to/your/files
python -m filegnos serve
```

Leave the service running, then open a second terminal:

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

The default endpoint is `~/.filegnos/run/index.sock`. `--socket` selects an
endpoint; it does not start or configure a service. `--timeout` bounds each
request (default five seconds). The server's existing CLI still uses its
fixed per-user endpoint. The TUI never creates a database, starts a scan,
changes permissions, executes an engine or opens an indexed file's contents.

Use an 80×24 terminal or larger; 120×40 gives more room to the gazette and
metadata. Unicode box-drawing and block characters produce the intended look.
Menus, fields, selectors and command bars use one terminal row at every size.
Dropdown choices overlay the current view, with an inverse-color keyboard
focus. The small layout narrows the portrait column; tables can scroll
horizontally.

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
| F10 / Ctrl+Q | Quit |
| Tab / Shift+Tab | Next or previous panel/control |
| Enter | Open the selected directory, inspect a file, or read an article |
| Space | Expand/collapse a tree branch |
| Enter / Up / Down on a selector | Open its choices; arrows move, Enter confirms, Escape cancels |
| Backspace | Parent directory in the tree/area view |
| Left / Right | Scroll a wide table; select a category inside the area map |
| Escape | Close help, accounting details or the inspector |

All main actions also have buttons. Root and metric selectors are shared by
the directory and area views. Tree branches load on demand, with explicit
next-page nodes instead of an unbounded recursive scan. Previous/next buttons
page through files, search results, engines, relationships and accounting
details. If a response exceeds the API frame size, the client reduces that
page's limit and retries at the same offset.

### Directory, search and evidence

Enter on a directory in the file table changes the current subtree. Enter on
a file opens the inspector, which has metadata/symbols, relationships and a
bounded context map. Model identity, quantization, download status and saved
verification evidence appear when present in the existing `get` response.
The TUI does not initiate model verification or hashing.

Search exposes the API's category, language, exact repository and manifest
filters and its three-state virtual environment, cache and dependency filters.
The Models, Model candidates and Source code buttons select existing categories.
Results and AST counts come from the server. An empty result means no matches
in the saved observations; inspect freshness and coverage in F7.

An engine row opens its evidence with Enter. **Read engine dossier** opens
the corresponding encyclopedia card. The `engines` capability is negotiated;
older servers receive an explanatory message and can still be searched with
`inference_engine_candidate`. Candidates include related clients and helpers.
Compatibility remains unknown, just as reported by API v1.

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
quantization, KV caches, embeddings, backpropagation, GGUF and safetensors.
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

Six local PNG portraits adapt the supplied CC0 and CC BY
photographs into monochrome 1990s newspaper pixel art. Captions describe the
subject and occasion. Every photograph caption ends with an asterisk pointing
to the image credits at the bottom of the article. That section gives the
source's CC BY license, CC0 dedication or declared public-domain status, along
with provenance and adaptation details; rights labels do not appear in captions.
Click the caption's `*` to jump directly to those credits. Keyboard users can
focus the caption with Tab and press Enter. The article receives focus for
continued reading, while the portrait stays in place. Links use light text
on a dark background, including when hovered.
Georgi Gerganov and the llama.cpp dossier have no portrait, including in Unicode
mode. Alan Turing uses a text illustration; his photographic adaptation is
excluded pending rights clarification. Other engine and concept cards retain
their text illustrations.
The [adaptation prompts and rights records](portrait-artwork.md) are included
with the package; the original photographs are archived separately in
`~/Documents/filegnos-original`. Image licenses remain separate from the software
license, and the adaptations do not imply endorsement.

#### Portrait rendering

With **Python 3.12+**, the `tui` extra installs `textual-image` for native
PNG graphics. Python 3.11 remains supported and renders the PNGs as Unicode
through Pillow. The core CLI and stdlib socket client have no image dependencies.

Textual uses MIT, Pillow uses MIT-CMU, and the optional `textual-image` renderer
uses LGPL-3.0-or-later. They are installed as separate, replaceable packages;
their code is not vendored into Filegnos. See the
[dependency notices](../licenses/DEPENDENCIES.txt) for source links and
redistribution information. These licenses do not replace Filegnos's Apache-2.0
source license or the photographs' individual rights.

`--images auto` is the default. Before starting Textual's input loop, the client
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
mode and detection explanation appear below the article.

All rendering converts the source to neutral grayscale. Unicode mode uses
grayscale half-block cells from the **same PNG**, so the subject stays the same.
`NO_COLOR` or `TERM=dumb` uses shaded Unicode characters. If a PNG cannot be
read, or Pillow is unavailable in a manually assembled environment, the
original text portrait remains available. Image reads are limited to bundled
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
python -m unittest test_filegnos_client test_filegnos_library
python -m unittest test_filegnos_portraits test_filegnos_portrait_integration test_filegnos_credit_links test_filegnos_treemap test_filegnos_tui test_filegnos_tui_density
python -B tools/check_filegnos.py --require-platform-capabilities
python -m build
```

The TUI tests run headlessly with Textual's Pilot and include an actual socket
service. When the optional dependencies are absent, UI tests skip while the
stdlib client and library tests still run. A separate CI job installs the TUI
extra on Python 3.11 and 3.12 so both the compatible Unicode path and native
renderer integration are exercised. Protocol tests use bounded simulated
terminal replies and actual Sixel encoding; headless tests do not claim a
visual certification of every terminal emulator.
