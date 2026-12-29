"""Terminal atlas with read-only socket queries and explicit local scans."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass
import os
import posixpath
import sqlite3
import time
from urllib.parse import unquote

from rich.syntax import Syntax
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (Button, ContentSwitcher, DataTable, Footer, Input,
                             Markdown, Select, Static, TabbedContent, TabPane, Tree)

from filegnos_client import Client, ClientError, RemoteError
from .library import Article, ImageCredit, engine_article_id, load_articles
from .presentation import (accounting_note, clean, dump, engine_table, folder, model_label,
                           search_table, size, source_files, source_kind, source_table)
from .portraits import MACOS_PREVIEW, Portrait, PortraitBackend, open_in_preview
from .records import record_fields
from .scan_dialog import ScanDialog, ScanRequest
from .scanning import ScanCancelled, ScanJob, scan_database
from .treemap import DiskMap


COLUMN_LIMITS = {"Model": 31, "Name": 32, "File": 24, "Git repository": 18, "Application": 18,
                 "Type": 25, "Variant": 20, "Producer": 22, "Version": 15, "Quant.": 12}


HELP = """# The Filegnos terminal atlas

**F2 Tree · F3 Areas · F4 Search · F5 Engines · F6 Library · F7 Status**

Use **Tab / Shift+Tab** to move between panels, arrow keys inside lists,
and **Enter** to open a directory, inspect a file or read an article.
Tree branches expand with **Space**. Use **Backspace** to go to the parent
directory while browsing. Buttons and tabs also accept mouse clicks.
In wide tables, **Left / Right** scroll horizontally to reveal clipped columns.

**F8** reconnects to the socket. **F9** refreshes the current view from the
saved index. **F10 / Ctrl+Q** quits. **Escape** closes this window or an inspector.

**Ctrl+R** or **Scan** opens a directory prompt. Check the directory and
destination index, then press **Enter** to scan. Turn off **Include
subdirectories** to refresh just the immediate entries. **Semantic enrichment**
reads up to 100 pending files across the index. Use **Stop** or **Escape**
during a scan to cancel. Once saved, metadata survives cancelled enrichment.
The atlas refreshes automatically. Scans require the default local socket.

From a Linux or macOS checkout, `./filegnos.sh` starts the service if needed.
For a separate service, run `python -m filegnos serve` in another terminal.
Large subtrees may need more time. Try `--timeout 60` when launching the atlas.

## Inventory

Choose an indexed root in the top bar. The directory table and area view
share a current path and byte metric. Previous/next buttons page through
large results. Category selection opens a search across **all indexed roots**;
the search API has no subtree filter. Search supports the existing language,
repository, manifest, virtual environment, cache and dependency filters.

**Source code** groups files by Git repository and application. Use the
group selector to isolate dependencies, virtual environments or caches.
**Enter** lists the files in a group. **Backspace** returns to the groups.
**Find** searches individual files using the fields above the table.

**Models** shows recognized containers. **Model candidates** shows possible
models. A filename or path is a hint until the index has stronger evidence.
Search and Engines show logical file sizes. Models sort by name, whole-file
SHA-256 and path on supporting servers. Hash shows the first 12 digits.
Engines shows the recorded version and producer. An asterisk marks a
producer credited by the Library when package metadata is missing.

Record explains recognized labels and links to the offline Library.
The next tabs show raw metadata, symbols, relationships and a bounded
context map. Browsing these views only queries saved data. Engine candidates are
saved observations; runtime compatibility remains unknown.

## Space is an observation

**logical-paths** counts each path. **logical-unique** counts known file
identities once. **allocated-unique** uses reported allocation, when known.
Areas use regular-file category totals for the whole selected subtree,
not just the visible page. Watch coverage and measurement notices. A zero
with unavailable allocation is not proof that a file occupies no space.

## The encyclopedia

The library works offline. Search titles and article text, choose a section,
and follow internal article or project-document links. **Backspace** or
**← Back** retraces your steps to the previous article or the open record.
In the search box, Backspace edits the query. Source URLs are
displayed for reference; the client never fetches web content. The illustrations use a
grayscale newspaper style. Compatible terminals show PNGs;
other terminals show a Unicode rendition of the same image. Use
**Image credits & PNG generation** below the article to check sources,
see a larger image or review the display mode. Use `--images unicode` to disable
graphics detection, or `--images sixel` / `--images kitty` to override it.
Native PNG protocols require Python 3.12+; Python 3.11 uses Unicode.
Apple Terminal renders the artwork as high-contrast Unicode. On macOS,
choose **Image → Open PNG in Preview** to see the full-resolution file.
Use `--article engines/splash` to start on a specific Library card, or combine
it with `--offline` to read without connecting to the service.

## License notices

Filegnos software uses Apache-2.0. Each image has its own source terms.
Click an illustration to enlarge it. Click the caption asterisk or focus the
credits link and press Enter to read the attribution.
The record lets you copy source addresses without leaving the offline Library.
The optional native renderer **textual-image**, by Simon Hayessen, uses
**LGPL-3.0-or-later** and remains separately replaceable. The distribution
includes `licenses/DEPENDENCIES.txt`, `licenses/LGPL-3.0.txt` and
`licenses/GPL-3.0.txt` with its notices, license copies and source links.

"""


def evidence(value):
    return Syntax(dump(value), "json", theme="monokai", word_wrap=True,
                  background_color="#101a36")


class HelpScreen(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Close")]

    def compose(self):
        with Vertical(id="help-box"):
            with VerticalScroll():
                yield Markdown(HELP)
            yield Button("Close [Esc]", id="close-help")

    @on(Button.Pressed, "#close-help")
    def close_help(self):
        self.dismiss()


@dataclass(frozen=True)
class ReadingPosition:
    article_id: str
    query: str
    section: str
    scroll_y: float


class ImageCredits(ModalScreen):
    """A self-contained record. Reading credits never navigates the article."""

    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(self, article: Article, backend: PortraitBackend, display_mode: str, *, preview: bool = False):
        super().__init__()
        self.article = article
        self.backend = backend
        self.display_mode = display_mode
        self.initial_tab = "image-tab" if preview else "credits-tab"

    @staticmethod
    def _rows(fields):
        for i, field in enumerate(fields):
            value = Text(clean(field.value), overflow="fold")
            if field.url:
                value.append("\n" + clean(field.url), style="#91e0d3")
            children = [Static(Text(field.label), classes="record-field"),
                        Static(value, classes="record-value")]
            if field.url:
                children.append(Button("Copy URL", name=field.url, classes="record-link"))
            yield Horizontal(*children, classes="record-row alternate" if i % 2 else "record-row")

    def compose(self):
        with Vertical(id="credits-box"):
            yield Static(Text("IMAGE  " + self.article.title, no_wrap=True, overflow="ellipsis"),
                         id="credits-title")
            with TabbedContent(initial=self.initial_tab, id="image-tabs"):
                with TabPane("Credits", id="credits-tab"):
                    with VerticalScroll(id="credits-record"):
                        yield from self._rows(self.article.portrait_copyright)
                with TabPane("PNG generation", id="generation-tab"):
                    with VerticalScroll(id="generation-record"):
                        yield from self._rows(self.article.portrait_generation)
                        yield Static(Text(f"Display · {self.display_mode}  /  {self.backend.reason}"),
                                     id="portrait-mode")
                with TabPane("Image", id="image-tab"):
                    if MACOS_PREVIEW and self.article.portrait_image:
                        yield Button("Open PNG in Preview", id="open-preview")
                    with VerticalScroll(id="image-preview"):
                        yield Portrait(self.backend, id="preview-art")
            yield Button("Close · Esc", id="close-credits")

    @on(TabbedContent.TabActivated, "#image-tabs")
    def preview(self, event):
        if event.pane.id == "image-tab":
            art = self.query_one("#preview-art", Portrait)
            if not art.image_name:
                art.set_portrait(self.article.portrait_image, self.article.portrait)

    @on(Button.Pressed)
    async def buttons(self, event):
        event.stop()
        if event.button.id == "close-credits":
            self.dismiss()
        elif event.button.id == "open-preview":
            try:
                await asyncio.to_thread(open_in_preview, self.article.portrait_image)
            except Exception:
                self.notify("Could not open this PNG in Preview.", severity="warning")
        elif event.button.has_class("record-link"):
            self.app.copy_to_clipboard(event.button.name)
            self.notify("Source URL copied", timeout=2)


class Inspector(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(self, path, selection=None):
        super().__init__()
        self.path = path
        self.selection = selection
        self.page_offset = 0
        self.history = []
        self.page_size = 30

    def compose(self):
        with Vertical(id="inspector-box"):
            yield Static(Text("INSPECT  " + clean(folder(self.path)), no_wrap=True, overflow="ellipsis"),
                         id="inspect-title")
            yield Static("Loading saved evidence…", id="inspect-message", markup=False)
            with TabbedContent(initial="record-tab"):
                with TabPane("Record", id="record-tab"):
                    with Horizontal(id="record-head"):
                        yield Static("Field", classes="record-field")
                        yield Static("Value", classes="record-value")
                        yield Static("Library", classes="record-link")
                    yield VerticalScroll(id="record")
                with TabPane("Metadata & symbols", id="metadata-tab"):
                    with VerticalScroll():
                        yield Static(id="metadata", markup=False)
                with TabPane("Relationships"):
                    with VerticalScroll():
                        yield Static(id="relations", markup=False)
                    with Horizontal(classes="toolbar"):
                        yield Button("Previous", id="relations-prev", disabled=True)
                        yield Button("Next", id="relations-next", disabled=True)
                with TabPane("Context map"):
                    with VerticalScroll():
                        yield Static(id="context", markup=False)
            yield Button("Close [Esc]", id="close-inspector")

    def on_mount(self):
        self.load()

    async def show_record(self, node):
        rows = []
        for i, field in enumerate(record_fields(node, self.app.article_by_id)):
            if field.article in self.app.article_by_id:
                target = field.article + ("#" + field.anchor if field.anchor else "")
                link = Button("↗ " + field.link, name=target, id=f"record-link-{i}", classes="record-link")
            else:
                link = Static("", classes="record-link")
            rows.append(Horizontal(
                Static(Text(clean(field.title)), classes="record-field"),
                Static(Text(clean(field.value), overflow="fold"), classes="record-value"),
                link, classes="record-row alternate" if i % 2 else "record-row"))
        await self.query_one("#record", VerticalScroll).mount_all(rows)

    @work(exclusive=True)
    async def load(self):
        try:
            node = await self.app.rpc("get", path=self.path)
            self.query_one("#metadata", Static).update(evidence(node))
            if node:
                await self.show_record(node)
            self.query_one("#inspect-message", Static).update(
                "Saved checkpoint · Tab to a link · Enter opens Library" if node else "Path is no longer indexed")
        except ClientError as exc:
            if self.selection:
                await self.show_record(self.selection)
            self.query_one("#inspect-message", Static).update(
                "Metadata unavailable · Showing the selected row" if self.selection else
                "Metadata unavailable · Check Relationships and Context map")
            self.query_one("#metadata", Static).update(clean(exc))
        for method in ("relations", "context"):
            if method not in self.app.methods:
                self.query_one("#" + method, Static).update("This server does not advertise this method.")
                continue
            try:
                if method == "relations":
                    await self.load_relations()
                else:
                    result = await self.app.rpc(method, path=self.path, max_bytes=24000, limit=60)
                    self.query_one("#context", Static).update(evidence(result))
            except ClientError as exc:
                self.query_one("#" + method, Static).update(clean(exc))

    async def load_relations(self):
        rows, actual = await self.app.page("relations", path=self.path, offset=self.page_offset, limit=30)
        self.page_size = actual
        self.query_one("#relations", Static).update(evidence({"offset": self.page_offset, "relations": rows}))
        self.query_one("#relations-prev", Button).disabled = not self.history
        self.query_one("#relations-next", Button).disabled = len(rows) < actual

    @on(Button.Pressed)
    async def buttons(self, event):
        if event.button.has_class("record-link"):
            # Keep the actual screen, including its loaded record, focus and scroll.
            self.app.install_screen(self, "library-record")
            self.dismiss(event.button.name)
        elif event.button.id == "close-inspector":
            self.dismiss()
        elif event.button.id in {"relations-prev", "relations-next"}:
            if event.button.id == "relations-next":
                self.history.append(self.page_offset)
                self.page_offset += self.page_size
            elif self.history:
                self.page_offset = self.history.pop()
            try:
                await self.load_relations()
            except ClientError as exc:
                self.query_one("#relations", Static).update(clean(exc))


class FilegnosApp(App):
    TITLE = "FILEGNOS / Terminal Atlas"
    CSS_PATH = "atlas.tcss"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("f1", "help", "Help"), Binding("f2", "view('tree')", "Tree"),
        Binding("f3", "view('areas')", "Areas"), Binding("f4", "view('search')", "Search"),
        Binding("f5", "view('engines')", "Engines"), Binding("f6", "view('library')", "Library"),
        Binding("f7", "view('status')", "Status"), Binding("f8", "connect", "Connect"),
        Binding("f9", "refresh", "Refresh"), Binding("f10", "quit", "Quit", priority=True),
        Binding("ctrl+r", "scan", "Scan", show=False),
        Binding("escape", "stop_scan", "Stop scan", show=False),
        Binding("ctrl+q", "quit", "Quit", show=False, priority=True),
        Binding("backspace", "up", "Parent", show=False),
    ]

    def __init__(self, client=None, *, docs_dir=None, start_path=None, start_article=None,
                 offline=False, portrait_backend=None):
        super().__init__()
        self.client = client if client is not None else Client()
        self.articles = load_articles(docs_dir)
        self.article_by_id = {article.id: article for article in self.articles}
        if start_article is not None:
            if start_path is not None:
                raise ValueError("Choose either an indexed path or a Library article as the initial destination")
            if start_article not in self.article_by_id:
                raise ValueError(f"Unknown Library article ID: {start_article!r}")
        self.current_article = None
        self._reading_history = deque(maxlen=100)
        self._library_origin = None
        self.start_path = start_path
        self.start_article = start_article
        self.offline = offline
        self.portrait_backend = portrait_backend or PortraitBackend()
        self.connected = False
        self.scan_database = None
        self.scan_job = None
        self.methods = set()
        self.engine_grouping = False
        self.model_order = False
        self.current_path = None
        self.current_node = {}
        self.usage = {}
        self.usage_page_size = 30
        self.metric = "logical-paths"
        self.rows = {"files": [], "results": [], "engine-table": [], "categories": [], "articles": []}
        self.offsets = {"files": 0, "results": 0, "engine-table": 0}
        self.histories = {key: [] for key in self.offsets}
        self.page_sizes = dict.fromkeys(self.offsets, 60)
        self.search_params = {"query": "", "summary": True}
        self.browse_source = False
        self.source_group = None
        self.group_position = None
        self.tree_loaded = set()
        self.tree_epoch = 0
        self.initializing = True

    def compose(self) -> ComposeResult:
        yield Static(" FILEGNOS  ▪  TERMINAL ATLAS                                  LOCAL FILE INDEX", id="masthead")
        with Horizontal(id="menu"):
            for key, label in (("tree", "F2 Tree"), ("areas", "F3 Areas"), ("search", "F4 Search"),
                               ("engines", "F5 Engines"), ("library", "F6 Library"), ("status", "F7 Status")):
                yield Button(label, id="nav-" + key)
            yield Button("Ctrl+R Scan", id="nav-scan")
        yield Static("OFFLINE · Connecting to the local socket…", id="connection", markup=False)
        with Horizontal(id="scan-bar"):
            yield Static("", id="scan-progress", markup=False)
            yield Button("Stop · Esc", id="scan-stop")
        with Horizontal(id="scope"):
            yield Select([], prompt="Indexed root", id="roots")
            yield Select([("Logical paths", "logical-paths"), ("Logical unique", "logical-unique"),
                          ("Allocated unique", "allocated-unique")], value="logical-paths",
                         allow_blank=False, id="metric")
            yield Button("↑ Parent", id="parent")
        yield Static("No indexed directory selected", id="breadcrumb", markup=False)
        with ContentSwitcher(initial="tree", id="views"):
            with Horizontal(id="tree"):
                yield Tree("INDEXED ROOTS", id="directory-tree")
                with Vertical(id="file-panel"):
                    yield Static("DIRECTORY  /  Enter opens · Space expands the tree", classes="panel-title")
                    yield DataTable(id="files", cursor_type="row", zebra_stripes=True)
                    yield Static("Connect to a running server, or press F6 for the offline library.", id="files-note", markup=False)
                    with Horizontal(classes="toolbar"):
                        yield Button("Previous", id="files-prev", disabled=True)
                        yield Button("Next", id="files-next", disabled=True)
                        yield Button("Inspect directory", id="inspect-current")
            with Vertical(id="areas"):
                yield Static("DISK ATLAS  /  category area = observed regular-file bytes", classes="panel-title")
                yield Static("Select an indexed directory to see accounting.", id="area-note", markup=False)
                with Horizontal(id="area-panels"):
                    yield DiskMap(id="disk-map")
                    yield DataTable(id="categories", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("Accounting details", id="accounting")
                    yield Static("Enter a category to search it across all roots.", classes="inline-note")
            with Vertical(id="search"):
                yield Static("INDEX SEARCH  /  all indexed roots · Enter a result to inspect", id="search-title", classes="panel-title")
                with VerticalScroll(id="filters"):
                    with Horizontal(classes="filter-row"):
                        yield Input(placeholder="Path contains…", id="query")
                        yield Input(placeholder="Exact category (optional)", id="category")
                        yield Input(placeholder="Language, e.g. python", id="language")
                    with Horizontal(classes="filter-row"):
                        yield Input(placeholder="Exact repository path", id="repository")
                        yield Input(placeholder="Exact manifest path", id="manifest")
                    with Horizontal(classes="filter-row"):
                        for flag, label in (("venv", "Virtual env"), ("cache", "Cache"), ("dependency", "Dependency")):
                            yield Select([(label + ": any", "any"), (label + ": yes", "yes"), (label + ": no", "no")],
                                         value="any", allow_blank=False, id="filter-" + flag)
                        yield Button("Find", id="find", variant="primary")
                with Horizontal(id="source-tools"):
                    yield Select([("All source groups", "all"), ("Git projects", "git"),
                                  ("Apps outside Git", "application"), ("Dependencies", "dependency"),
                                  ("Virtual environments", "venv"), ("Caches", "cache"),
                                  ("Other sources", "loose")],
                                 value="all", allow_blank=False, id="source-kind")
                    yield Button("↑ Groups", id="source-back")
                    yield Static("Find searches individual files.", classes="inline-note")
                yield Static("Search paths and existing classifications. No files are read.", id="search-note", markup=False)
                yield DataTable(id="results", cursor_type="row", zebra_stripes=True, fixed_columns=1)
                yield Static("", id="result-detail", markup=False, classes="selection-detail")
                with Horizontal(classes="toolbar"):
                    yield Button("Previous", id="results-prev", disabled=True)
                    yield Button("Next", id="results-next", disabled=True)
                    yield Button("Models", id="find-models")
                    yield Button("Model candidates", id="find-candidates")
                    yield Button("Source code", id="find-source")
            with Vertical(id="engines"):
                yield Static("ENGINE REGISTER  /  indexed candidates & related commands", classes="panel-title")
                yield Static("A saved command does not prove that the engine can run.", id="engine-note", markup=False)
                yield DataTable(id="engine-table", cursor_type="row", zebra_stripes=True, fixed_columns=1)
                yield Static("", id="engine-detail", markup=False, classes="selection-detail")
                with Horizontal(classes="toolbar"):
                    yield Button("Previous", id="engine-table-prev", disabled=True)
                    yield Button("Next", id="engine-table-next", disabled=True)
                    yield Button("Read engine dossier", id="engine-dossier")
            with Horizontal(id="library"):
                with Vertical(id="library-index"):
                    with Horizontal(id="library-nav"):
                        yield Button("← Back", id="library-back", disabled=True, tooltip="Backspace")
                        yield Static("ENCYCLOPEDIA", classes="panel-title")
                    yield Input(placeholder="Search the encyclopedia…", id="article-query")
                    yield Select([("All sections", "all")] + [(section, section) for section in
                                 dict.fromkeys(a.section for a in self.articles)], value="all", allow_blank=False, id="article-section")
                    yield DataTable(id="articles", cursor_type="row")
                with Vertical(id="newspaper"):
                    yield Static("THE FILEGNOS GAZETTE", id="gazette")
                    yield Static("KNOWLEDGE DESK  •  OFFLINE EDITION", id="edition")
                    yield Static("Welcome to the atlas", id="article-title", markup=False)
                    yield Static("", id="article-summary", markup=False)
                    with Horizontal(id="article-columns"):
                        with VerticalScroll(id="portrait-panel"):
                            yield Portrait(self.portrait_backend, id="portrait")
                        with VerticalScroll(id="article-reader"):
                            yield Markdown("Choose a document, an engine, a person or an idea.", id="article", open_links=False)
                    with Horizontal(id="article-footer"):
                        yield Button("* Image credits & PNG generation", id="image-credits")
                        yield Static("", id="article-source", markup=False)
            with VerticalScroll(id="status"):
                yield Static("CHECKPOINT & SERVICE  /  F8 reconnect · F9 refresh", classes="panel-title")
                yield Static("Not connected. The encyclopedia is available offline with F6.", id="status-data", markup=False)
        yield Footer()

    def on_mount(self):
        self.theme = "textual-dark"
        self.screen.set_class(self.size.width < 100 or self.size.height < 30, "compact")
        columns = {"files": ("Name", "Category", "Bytes", "State"),
                   "results": search_table([], None)[0], "engine-table": engine_table([], self.article_by_id)[0],
                   "categories": ("Category", "Bytes", "Files"), "articles": ("Article", "Section")}
        for key, labels in columns.items():
            self.query_one("#" + key, DataTable).add_columns(*labels)
        self.filter_articles(initial=True)
        self.initializing = False
        if self.offline:
            self.query_one("#connection", Static).update("OFFLINE EDITION · F8 connects to the local service")
        else:
            self.action_connect()
        if self.offline or self.start_article is not None:
            self._show_view("library")

    def on_resize(self, event):
        self.screen.set_class(event.size.width < 100 or event.size.height < 30, "compact")

    async def rpc(self, method, **params):
        return await asyncio.to_thread(self.client.call, method, **params)

    async def page(self, method, *, limit=60, **params):
        while True:
            try:
                return await self.rpc(method, limit=limit, **params), limit
            except RemoteError as exc:
                if exc.code != -32001 or limit == 1:
                    raise
                limit = max(1, limit // 2)

    def failure(self, exc):
        self.query_one("#connection", Static).update("REQUEST FAILED · " + clean(exc) + " · F8 reconnect / F6 library")
        self.notify(clean(exc), title="Socket request failed", severity="warning")

    @work(exclusive=True, group="connection")
    async def action_connect(self, *, scanned_path=None):
        self.scan_database = None
        self.query_one("#connection", Static).update("CONNECTING · waiting for the local service…")
        try:
            caps = await self.rpc("capabilities")
            if not isinstance(caps, dict) or caps.get("api_version") != 1:
                raise ClientError("This client requires Filegnos API v1")
            self.methods = set(caps.get("methods", []))
            self.engine_grouping = caps.get("engine_grouping", False)
            self.model_order = caps.get("model_order", False)
            if self.browse_source and "source_groups" not in self.methods:
                self.browse_source = False
                self.source_group = self.group_position = None
                self.query_one("#source-tools").display = False
                self.offsets["results"] = 0
                self.histories["results"].clear()
                self.fill_table("results", [], [])
                self.query_one("#search-title", Static).update("INDEX SEARCH  /  all indexed roots")
                self.query_one("#search-note", Static).update("Source groups unavailable. Use Find to list files.")
            status = await self.rpc("status")
            self.connected = True
            self.scan_database = scan_database(self.client, caps)
            self.query_one("#connection", Static).update(
                f"CONNECTED · API v1 · {status.get('nodes', 0):,} indexed nodes · saved checkpoint · F9 refresh")
            self.query_one("#status-data", Static).update(evidence({"capabilities": caps, "status": status}))
            roots = [r["path"] for r in status.get("roots", [])]
            select = self.query_one("#roots", Select)
            with self.prevent(Select.Changed):
                select.set_options([(clean(path), path) for path in roots])
            self.reset_tree(roots)
            if roots:
                previous = scanned_path or self.current_path or ""
                owner = next((root for root in roots if previous == root or
                              previous.startswith(root.rstrip("/\\") + "/") or
                              previous.startswith(root.rstrip("/\\") + "\\")), None)
                target = scanned_path or self.start_path or (previous if owner else roots[0])
                with self.prevent(Select.Changed):
                    select.value = owner or roots[0]
                self.start_path = None
                self.open_directory(target)
            else:
                self.current_path = None
                self.clear_inventory()
                hint = "Press Ctrl+R to scan a directory." if self.scan_database else "Run: python -m filegnos scan PATH"
                self.query_one("#files-note", Static).update("The index has no roots. " + hint)
        except (ClientError, KeyError, TypeError, ValueError) as exc:
            self.connected = False
            self.failure(exc)
            self.query_one("#status-data", Static).update("Connection unavailable.\n" + clean(exc) +
                "\nF8 retries. F6 opens the offline library. See F1 for startup and timeout options.")

    def clear_inventory(self):
        for key in ("files", "categories", "engine-table", "results"):
            self.fill_table(key, [], [])
        self.usage = {}
        self.current_node = {}
        self.query_one("#disk-map", DiskMap).set_categories({})
        self.query_one("#breadcrumb", Static).update("No indexed directory selected")
        self.query_one("#area-note", Static).update("No saved accounting for this selection.")

    def reset_tree(self, roots):
        tree = self.query_one("#directory-tree", Tree)
        tree.clear()
        self.tree_epoch += 1
        self.tree_loaded.clear()
        for path in roots:
            tree.root.add(Text(clean(path)), data={"path": path, "kind": "directory"})
        tree.root.expand()

    def fill_table(self, key, rows, cells, *, labels=None):
        table = self.query_one("#" + key, DataTable)
        table.clear(columns=labels is not None)
        self.rows[key] = rows
        formatted = [[Text(clean(cell)) for cell in row] for row in cells]
        if labels is not None:
            # Textual measures auto-width columns on idle. Size the new page
            # before its first paint so it can't cache rows clipped to header widths.
            extra = max(0, self.size.width - 80)
            for column, label in enumerate(labels):
                width = Text(label).cell_len
                for values in formatted:
                    value = values[column]
                    if label in COLUMN_LIMITS:
                        bonus = extra // 2 if label == "Model" else extra // 5
                        value.truncate(COLUMN_LIMITS[label] + bonus, overflow="ellipsis")
                    if label in {"Size", "Files"}:
                        value.justify = "right"
                    width = max(width, value.cell_len)
                table.add_column(label, width=width)
        for number, values in enumerate(formatted):
            table.add_row(*values, key=str(number))
        if key in {"results", "engine-table"}:
            self.show_selection(key)

    @on(DataTable.RowHighlighted, "#results")
    @on(DataTable.RowHighlighted, "#engine-table")
    def selection_changed(self, event):
        self.show_selection(event.data_table.id)

    def show_selection(self, key):
        row = self.selected_row(key)
        text = ""
        if row:
            if row.get("category") in {"model", "model_candidate"}:
                text = model_label(row)[0] + "  ·  "
            elif "group" in row:
                text = (row["application"] + "  ·  ") if row.get("application") else ""
            text += row["path"]
        selector = "#result-detail" if key == "results" else "#engine-detail"
        self.query_one(selector, Static).update(clean(text))

    def set_paging(self, key, count, actual):
        self.page_sizes[key] = actual
        self.query_one("#" + key + "-prev", Button).disabled = not self.histories[key]
        self.query_one("#" + key + "-next", Button).disabled = count < actual

    @work(exclusive=True, group="directory")
    async def open_directory(self, path, *, reset=True):
        if not self.connected:
            return
        if reset:
            self.offsets["files"] = 0
            self.histories["files"].clear()
        self.query_one("#files-note", Static).update("Loading directory from the saved checkpoint…")
        try:
            node = await self.rpc("get", path=path)
            if node is None:
                raise ClientError("Path is not indexed: " + path)
            if node.get("kind") != "directory":
                self.inspect_path(node["path"], node)
                return
            path = node["path"]
            rows, actual = await self.page("children", path=path, metric=self.metric, offset=self.offsets["files"])
            self.current_path, self.current_node = path, node
            if node.get("root"):
                with self.prevent(Select.Changed):
                    self.query_one("#roots", Select).value = node["root"]
            self.query_one("#breadcrumb", Static).update(" " + clean(path) + "  /  " + self.metric)
            self.fill_table("files", rows, [(r["name"] + ("/" if r["kind"] == "directory" else ""),
                r.get("category", "unknown"), size(r.get("usage_bytes")),
                "INACCESSIBLE" if r.get("inaccessible") else "PARTIAL" if not r.get("coverage_complete")
                else r.get("semantic_status", "")) for r in rows])
            self.set_paging("files", len(rows), actual)
            # Accounting visits the whole subtree. Keep the directory usable
            # while it runs, and never show totals from the previous directory.
            self.usage = {}
            self.query_one("#disk-map", DiskMap).set_categories({})
            self.fill_table("categories", [], [])
            self.query_one("#files-note", Static).update(f"{len(rows)} entries · calculating disk usage…")
            self.query_one("#area-note", Static).update("Calculating disk usage…")
            try:
                report, self.usage_page_size = await self.page("usage", path=path, metric=self.metric, limit=30)
            except ClientError as exc:
                message = "Disk usage unavailable · " + clean(exc)
                self.query_one("#files-note", Static).update(message)
                self.query_one("#area-note", Static).update(message)
                self.failure(exc)
                return
            self.usage = report
            self.query_one("#files-note", Static).update(
                f"{len(rows)} entries · offset {self.offsets['files']} · {size(report.get('total_bytes'))} regular files · " + accounting_note(report))
            categories = report.get("categories", {})
            self.query_one("#disk-map", DiskMap).set_categories(categories)
            ordered = sorted(categories.items(), key=lambda pair: (-pair[1]["bytes"], pair[0]))
            self.fill_table("categories", [name for name, _ in ordered],
                            [(name, size(row["bytes"]), row["files"]) for name, row in ordered])
            self.query_one("#area-note", Static).update(
                f"{size(report.get('total_bytes'))} · {report.get('counted_files', 0):,} counted files · " + accounting_note(report))
        except ClientError as exc:
            self.query_one("#files-note", Static).update("Could not load directory: " + clean(exc))
            self.failure(exc)

    @on(Tree.NodeExpanded, "#directory-tree")
    def expand_directory(self, event):
        if event.node.data and event.node.data.get("kind") == "directory":
            self.load_tree(event.node, self.tree_epoch)

    @work(group="tree-branches")
    async def load_tree(self, node, epoch, offset=0, marker=None):
        token = (epoch, node.id, offset)
        if token in self.tree_loaded or not self.connected:
            return
        self.tree_loaded.add(token)
        try:
            rows, actual = await self.page("children", path=node.data["path"], offset=offset)
            if epoch != self.tree_epoch:
                return
            if marker:
                marker.remove()
            for row in rows:
                label = clean(row["name"]) + ("/" if row["kind"] == "directory" else "")
                node.add(Text(label), data=row, allow_expand=row["kind"] == "directory")
            if len(rows) == actual:
                node.add_leaf("… Load next page", data={"page": offset + actual})
        except ClientError as exc:
            self.tree_loaded.discard(token)
            self.failure(exc)

    @on(Tree.NodeSelected, "#directory-tree")
    def select_tree(self, event):
        data = event.node.data
        if not data:
            return
        if "page" in data:
            self.load_tree(event.node.parent, self.tree_epoch, data["page"], event.node)
        elif data.get("kind") == "directory":
            self.open_directory(data["path"])
        else:
            self.inspect_path(data["path"], data)

    @on(Select.Changed, "#roots")
    def root_changed(self, event):
        if not self.initializing and event.value is not Select.BLANK and self.connected:
            self.open_directory(str(event.value))

    @on(Select.Changed, "#metric")
    def metric_changed(self, event):
        if event.value is not Select.BLANK:
            self.metric = str(event.value)
            if self.current_path:
                self.open_directory(self.current_path)

    def action_view(self, view):
        current = self.query_one("#views", ContentSwitcher).current
        if view == "library" and current != "library":
            self._library_origin = (current, self.focused)
            self.query_one("#library-back", Button).disabled = False
        elif current == "library" and view != "library":
            # Choosing another view explicitly ends this visit to the Library.
            self._reading_history.clear()
            self._library_origin = None
            self.query_one("#library-back", Button).disabled = True
            record = self._take_library_record()
            if record is not None:
                record.remove()
        self._show_view(view)
        if view == "engines" and self.connected:
            self.load_engines()

    def _show_view(self, view, focus=None):
        self.query_one("#views", ContentSwitcher).current = view
        # Search and Engines cover all roots, regardless of the Tree selection.
        self.query_one("#scope").display = view in {"tree", "areas"}
        self.query_one("#breadcrumb").display = view in {"tree", "areas"}
        for button in self.query("#menu Button"):
            button.set_class(button.id == "nav-" + view, "active")
        targets = {"tree": "files", "areas": "disk-map", "search": "query", "engines": "engine-table",
                   "library": "articles", "status": "status"}
        target = focus if focus is not None and focus.is_mounted else self.query_one("#" + targets[view])
        target.focus(scroll_visible=False)

    def action_help(self):
        self.push_screen(HelpScreen())

    def action_scan(self):
        if self.scan_job:
            self.notify("A scan is running. Use Stop or Esc to cancel it.", title="Scan")
            return
        if not self.connected:
            self.notify("Connect to the local service with F8 first.", title="Scan unavailable", severity="warning")
            return
        if not self.scan_database:
            reason = ("Restart the local service with an updated Filegnos and press F8."
                      if getattr(self.client, "uses_default_socket", False)
                      else "Launch without --socket to scan the local index.")
            self.notify(reason, title="Scan unavailable", severity="warning")
            return
        path = self.current_path or self.start_path or os.getcwd()
        tree = self.query_one("#directory-tree", Tree)
        if tree.has_focus and tree.cursor_node:
            node = tree.cursor_node.data or {}
            if node.get("kind") == "directory":
                path = node["path"]
        database = self.scan_database
        self.push_screen(ScanDialog(path, database), lambda request: self.start_scan(request, database))

    def start_scan(self, request: ScanRequest | None, database: str):
        if request is None or self.scan_job:
            return
        self.scan_job = ScanJob(request, database)
        self.query_one("#scan-stop", Button).disabled = False
        self.query_one("#scan-bar").display = True
        self.run_scan(self.scan_job)

    def action_stop_scan(self):
        if self.scan_job:
            self.scan_job.stop.set()
            self.query_one("#scan-stop", Button).disabled = True

    @work(group="scan")
    async def run_scan(self, job: ScanJob):
        original_path = self.current_path
        started = time.monotonic()
        progress = self.query_one("#scan-progress", Static)

        def display_progress():
            label = "Stopping…" if job.stop.is_set() else job.progress
            progress.update(f" {label} · {int(time.monotonic() - started)}s · {clean(job.request.path)}")

        display_progress()
        timer = self.set_interval(0.25, display_progress)
        try:
            await asyncio.to_thread(job.run, self.client)
        except asyncio.CancelledError:
            job.stop.set()
            raise
        except ScanCancelled:
            self.notify("Index saved. Enrichment stopped." if job.result else "Scan stopped. No changes saved.")
        except (ClientError, OSError, ValueError, sqlite3.Error) as exc:
            title = "Index saved · Enrichment failed" if job.result else "Scan failed"
            self.notify(clean(exc), title=title, severity="error", timeout=8)
        else:
            result = job.result
            summary = (f"{result['added']:,} added · {result['changed']:,} changed"
                       f" · {result['deleted']:,} removed from index")
            if result.get("skipped_directories"):
                summary += f" · {result['skipped_directories']:,} subdirectories skipped"
            if result["errors"]:
                summary += f" · {len(result['errors']):,} errors (F7 for details)"
            analysis = result.get("enrichment")
            if analysis:
                summary += f" · {analysis['ready']} enriched"
                if analysis["error"]:
                    summary += f" · {analysis['error']} analysis errors"
            warning = result["errors"] or (analysis and analysis["error"])
            self.notify(summary, title="Scan complete", severity="warning" if warning else "information")
        finally:
            timer.stop()
            self.scan_job = None
            self.query_one("#scan-bar").display = False

        if job.result:
            # Keep the user's position if they navigated while the scan ran.
            target = job.request.path if self.current_path == original_path else self.current_path
            self.action_connect(scanned_path=target)
            if self.query_one("#views", ContentSwitcher).current in {"search", "engines"}:
                self.action_refresh()

    def action_up(self):
        view = self.query_one("#views", ContentSwitcher).current
        if view == "library":
            self.library_back()
        elif view == "search" and self.source_group:
            self.return_to_groups()
        elif view in {"tree", "areas"}:
            parent = self.current_node.get("parent")
            if parent and self.current_path != self.current_node.get("root"):
                self.open_directory(parent)

    def action_refresh(self):
        view = self.query_one("#views", ContentSwitcher).current
        if view == "search":
            self.run_search()
        elif view == "engines":
            self.load_engines()
        elif view == "library":
            self.filter_articles()
        else:
            self.action_connect()

    @on(Button.Pressed)
    def buttons(self, event):
        key = event.button.id or ""
        if key == "nav-scan":
            self.action_scan()
        elif key == "scan-stop":
            self.action_stop_scan()
        elif key.startswith("nav-"):
            self.action_view(key[4:])
        elif key == "parent":
            self.action_up()
        elif key == "image-credits":
            self.open_image_credits()
        elif key == "library-back":
            self.library_back()
        elif key == "inspect-current" and self.current_path:
            self.inspect_path(self.current_path, self.current_node)
        elif key == "find":
            self.submit_search()
        elif key == "find-models":
            self.category_search("model")
        elif key == "find-candidates":
            self.category_search("model_candidate")
        elif key == "find-source":
            self.category_search("source", grouped=True)
        elif key == "source-back":
            self.return_to_groups()
        elif key == "engine-dossier":
            row = self.selected_row("engine-table")
            if row:
                self.show_engine_article(row.get("engine", ""))
        elif key == "accounting" and self.usage:
            self.push_screen(AccountingScreen(self.usage, self.current_path, self.usage_page_size))
        elif key.endswith(("-prev", "-next")):
            table_key, direction = key.rsplit("-", 1)
            if table_key not in self.offsets:
                return
            if direction == "next":
                self.histories[table_key].append(self.offsets[table_key])
                self.offsets[table_key] += self.page_sizes[table_key]
            elif self.histories[table_key]:
                self.offsets[table_key] = self.histories[table_key].pop()
            if table_key == "files":
                self.open_directory(self.current_path, reset=False)
            elif table_key == "results":
                self.run_search()
            else:
                self.load_engines()

    def selected_row(self, key):
        position = self.query_one("#" + key, DataTable).cursor_row
        rows = self.rows[key]
        return rows[position] if 0 <= position < len(rows) else None

    @on(DataTable.RowSelected)
    def row_selected(self, event):
        key = event.data_table.id
        row = self.selected_row(key)
        if row is None:
            return
        if key == "articles":
            self.open_reference(row.id)
        elif key == "categories":
            self.category_search(row)
        elif key == "files" and row.get("kind") == "directory":
            self.open_directory(row["path"])
        elif key == "results" and "group" in row:
            self.group_position = (self.offsets[key], self.histories[key], event.cursor_row)
            self.source_group = row
            self.reset_results()
        else:
            self.inspect_path(row["path"], row)

    def inspect_path(self, path, selection):
        self.push_screen(Inspector(path, selection), self.open_reference)

    def _take_library_record(self):
        if self.is_screen_installed("library-record"):
            record = self.get_screen("library-record")
            self.uninstall_screen(record)
            return record

    def library_back(self):
        if self._reading_history:
            position = self._reading_history.pop()
            self._set_library_filters(position.query, position.section)
            self.show_article(position.article_id, scroll_y=position.scroll_y)
            self.query_one("#articles").focus()
        elif self._library_origin:
            view, focus = self._library_origin
            self._library_origin = None
            # Restore the existing table, without issuing another search or engine query.
            self._show_view(view, focus)
            record = self._take_library_record()
            if record is not None:
                self.push_screen(record, self.open_reference)
        self.query_one("#library-back", Button).disabled = not (self._reading_history or self._library_origin)

    def _set_library_filters(self, query, section):
        search = self.query_one("#article-query", Input)
        selector = self.query_one("#article-section", Select)
        if (search.value, selector.value) != (query, section):
            with self.prevent(Input.Changed, Select.Changed):
                search.value, selector.value = query, section
            self.filter_articles(select=False)

    def open_reference(self, article_id, anchor=""):
        if article_id and "#" in article_id and article_id not in self.article_by_id:
            article_id, _, anchor = article_id.partition("#")
        if article_id not in self.article_by_id:
            return
        if self.query_one("#views", ContentSwitcher).current != "library":
            self.action_view("library")
        elif self.current_article and (self.current_article.id != article_id or anchor):
            self._reading_history.append(ReadingPosition(
                self.current_article.id, self.query_one("#article-query", Input).value,
                self.query_one("#article-section", Select).value,
                self.query_one("#article-reader", VerticalScroll).scroll_y))
            self.query_one("#library-back", Button).disabled = False
        if not any(article.id == article_id for article in self.rows["articles"]):
            self._set_library_filters("", "all")
        self.show_article(article_id, anchor)

    @on(DiskMap.CategorySelected)
    def map_selected(self, event):
        self.category_search(event.category)

    def category_search(self, category, *, grouped=False):
        for key in ("query", "language", "repository", "manifest"):
            self.query_one("#" + key, Input).value = ""
        for key in ("venv", "cache", "dependency"):
            self.query_one("#filter-" + key, Select).value = "any"
        self.query_one("#category", Input).value = category
        self.action_view("search")
        self.submit_search(grouped=grouped)
        self.query_one("#results", DataTable).focus()

    @on(Input.Submitted)
    def input_submitted(self, event):
        if event.input.id == "article-query":
            self.filter_articles()
        elif event.input.id in {"query", "category", "language", "repository", "manifest"}:
            self.submit_search()

    def submit_search(self, *, grouped=False):
        params = {"query": self.query_one("#query", Input).value, "summary": True}
        for key in ("category", "language", "repository", "manifest"):
            value = self.query_one("#" + key, Input).value.strip()
            if value:
                params[key] = value
        for key in ("venv", "cache", "dependency"):
            value = self.query_one("#filter-" + key, Select).value
            if value in {"yes", "no"}:
                params[key] = value == "yes"
        self.search_params = params
        self.browse_source = grouped and "source_groups" in self.methods
        self.source_group = self.group_position = None
        self.query_one("#source-tools").display = self.browse_source
        if self.browse_source:
            with self.prevent(Select.Changed):
                self.query_one("#source-kind", Select).value = "all"
        self.reset_results()

    @on(Select.Changed, "#source-kind")
    def source_kind_changed(self, event):
        if self.browse_source and event.value is not Select.BLANK:
            self.source_group = self.group_position = None
            self.reset_results()

    def reset_results(self):
        self.offsets["results"] = 0
        self.histories["results"] = []
        self.run_search()

    def return_to_groups(self):
        if self.group_position:
            self.offsets["results"], self.histories["results"], position = self.group_position
            self.source_group = self.group_position = None
            self.run_search(position=position)
            self.query_one("#results", DataTable).focus()

    async def source_results(self, offset):
        if self.source_group:
            group = self.source_group
            result, actual = await self.page("source_groups", group=group["group"], offset=offset)
            rows, total = result["nodes"], result["summary"]["matches"]
            fields = source_files(rows, group)
            trail = []
            if group["repository"]:
                trail.append("Git " + folder(group["repository"]))
            if group["application"]:
                trail.append("App " + group["application"])
            if group["kind"] not in {"git", "application"}:
                trail.append(source_kind(group) if group["kind"] != "loose" else group["path"])
            note = f"{total:,} {'file' if total == 1 else 'files'} · " + clean(" › ".join(trail))
        else:
            kind = self.query_one("#source-kind", Select).value
            params = {} if kind == "all" else {"kind": kind}
            result, actual = await self.page("source_groups", offset=offset, **params)
            rows, summary = result["groups"], result["summary"]
            total = summary["groups"]
            fields = source_table(rows)
            files = summary["files"] if kind == "all" else summary["by_kind"][kind]
            note = (f"{total:,} groups · {files:,} files · All roots · "
                    f"{summary['repositories']:,} Git repos · {summary['applications']:,} apps")
            if kind == "all":
                counts = summary["by_kind"]
                note += (f"\n{counts['dependency']:,} in dependencies · {counts['venv']:,} in venvs"
                         f" · {counts['cache']:,} in caches")
        return rows, actual, total, fields, note

    @work(exclusive=True, group="search")
    async def run_search(self, position=0):
        if not self.connected:
            self.query_one("#search-note", Static).update("Offline. Press F8 to connect before searching the index.")
            return
        offset = self.offsets["results"]
        groups = self.browse_source and not self.source_group
        self.query_one("#search-title", Static).update(
            "SOURCE CODE  /  Git repository › application › files · Enter opens a group" if groups else
            "SOURCE FILES  /  Backspace returns to groups · Enter inspects" if self.source_group else
            "INDEX SEARCH  /  all indexed roots · Enter a result to inspect")
        self.query_one("#source-back", Button).disabled = not self.source_group
        self.query_one("#search-note", Static).update("Searching saved observations…")
        self.fill_table("results", [], [])
        self.query_one("#results-prev", Button).disabled = True
        self.query_one("#results-next", Button).disabled = True
        try:
            if self.browse_source:
                rows, actual, total, fields, note = await self.source_results(offset)
            else:
                category = self.search_params.get("category")
                order = {"model_order": True} if self.model_order and category in {"model", "model_candidate"} else {}
                result, actual = await self.page("search", offset=offset, **self.search_params, **order)
                rows, summary = result["nodes"], result["summary"]
                total = summary["matches"]
                fields = search_table(rows, category)
                note = f"{total:,} matches across all roots"
                if category == "model_candidate":
                    note += " · Filename and path are hints · See Models for recognized files"
                elif category == "model":
                    note += " · Hash = first 12 digits of SHA-256 · Enter for full digest"
                if order:
                    note += " · Sorted by name, hash, path"
                if category not in {"model", "model_candidate"}:
                    note += (f" · {summary.get('sources', 0):,} source files"
                             f" · AST parsed {summary.get('ast', {}).get('parsed', 0):,}")
            labels, cells = fields
            self.fill_table("results", rows, cells, labels=labels)
            if position and rows:
                self.query_one("#results", DataTable).move_cursor(row=min(position, len(rows) - 1))
            self.set_paging("results", len(rows), actual)
            self.query_one("#results-next", Button).disabled = offset + len(rows) >= total
            page = f"{offset + 1}–{offset + len(rows)} of " if rows and total > len(rows) else ""
            self.query_one("#search-note", Static).update(page + note)
        except ClientError as exc:
            self.query_one("#search-note", Static).update("Search failed: " + clean(exc))
            self.failure(exc)

    @work(exclusive=True, group="engines")
    async def load_engines(self):
        if not self.connected:
            return
        if "engines" not in self.methods:
            self.fill_table("engine-table", [], [])
            self.query_one("#engine-note", Static).update("This server does not advertise engines. Use Search with category inference_engine_candidate, or read the library dossiers.")
            return
        try:
            params = {"grouped": True} if self.engine_grouping else {}
            rows, actual = await self.page("engines", offset=self.offsets["engine-table"], **params)
            labels, cells = engine_table(rows, self.article_by_id)
            self.fill_table("engine-table", rows, cells, labels=labels)
            self.set_paging("engine-table", len(rows), actual)
            order = "By engine family · runtimes first" if self.engine_grouping else "By path"
            self.query_one("#engine-note", Static).update(
                f"{order} · {len(rows)} candidates · offset {self.offsets['engine-table']} · Enter inspects"
                "\n* Producer from Library · Version from package metadata")
        except ClientError as exc:
            self.failure(exc)

    @on(Input.Changed, "#article-query")
    @on(Select.Changed, "#article-section")
    def library_filter_changed(self):
        if not self.initializing:
            self.filter_articles()

    def filter_articles(self, *, initial=False, select=True):
        query = self.query_one("#article-query", Input).value.casefold().strip()
        section = self.query_one("#article-section", Select).value
        rows = [article for article in self.articles
                if (section == "all" or article.section == section)
                and (not query or query in (article.title + " " + article.summary + " " + article.body).casefold())]
        self.fill_table("articles", rows, [(a.title, a.section) for a in rows])
        if not select:
            return
        if rows:
            # Explicit IDs are exact; the default README lookup ignores case.
            # Later filtering preserves the reader's current selection.
            preferred = (self.start_article if initial else
                         self.current_article.id if self.current_article else None)
            selected = next((article for article in rows if article.id == preferred), None)
            if selected is None:
                selected = next((article for article in rows
                                 if initial and article.id.casefold() == "project/readme.md"), rows[0])
            self.show_article(selected.id)
        else:
            self.query_one("#article-title", Static).update("No matching articles")
            self.query_one("#article-summary", Static).update("")
            self.render_article("Try a shorter query or another section.")
            self.query_one("#portrait", Portrait).set_portrait(None)
            self.query_one("#portrait-panel").display = False
            self.query_one("#image-credits").display = False
            self.query_one("#article-source", Static).update("")

    def show_article(self, article_id, anchor="", *, scroll_y=0):
        article = self.article_by_id.get(article_id)
        if not article:
            return
        self.current_article = article
        visible = self.rows["articles"]
        position = next((i for i, entry in enumerate(visible) if entry.id == article_id), None)
        if position is not None:
            self.query_one("#articles", DataTable).move_cursor(row=position)
        self.query_one("#article-title", Static).update(Text(article.title))
        self.query_one("#article-summary", Static).update(Text(article.summary))
        self.query_one("#edition", Static).update(Text(clean(article.section.upper()) + "  •  OFFLINE EDITION"))
        portrait = self.query_one("#portrait", Portrait)
        portrait.set_portrait(article.portrait_image, article.portrait, article.portrait_caption)
        self.query_one("#portrait-panel").display = bool(article.portrait_image or article.portrait)
        self.query_one("#portrait-panel", VerticalScroll).scroll_home(animate=False)
        self.query_one("#portrait-panel").set_class(article.image_kind == "diagram", "figure")
        self.query_one("#image-credits").display = bool(article.portrait_copyright)
        self.query_one("#article-source").set_class(bool(article.portrait_copyright), "with-credits")
        body = article.body.partition("\n")[2] if article.body.startswith("# ") else article.body
        self.render_article(body, anchor, scroll_y)
        self.query_one("#article-source", Static).update(clean(article.source))

    @work(exclusive=True, group="article")
    async def render_article(self, body, anchor="", scroll_y=0):
        markdown = self.query_one("#article", Markdown)
        await markdown.update(body)
        reader = self.query_one("#article-reader", VerticalScroll)
        reader.scroll_home(animate=False)
        if anchor:
            self.call_after_refresh(markdown.goto_anchor, anchor)
        elif scroll_y:
            self.call_after_refresh(reader.scroll_to, y=scroll_y, animate=False, immediate=True)

    @on(Portrait.CreditsRequested, "#portrait")
    def portrait_credits(self, event):
        event.stop()
        if self.current_article and event.image_name == self.current_article.portrait_image:
            self.open_image_credits(preview=event.preview)

    def open_image_credits(self, *, preview: bool = False):
        article = self.current_article
        if not article or not article.portrait_copyright or isinstance(self.screen, ModalScreen):
            return
        portrait = self.query_one("#portrait", Portrait)
        if portrait.image_name == article.portrait_image:
            self.push_screen(ImageCredits(article, self.portrait_backend, portrait.render_mode, preview=preview))

    def show_engine_article(self, engine):
        article = self.article_by_id.get(engine_article_id(engine))
        if article:
            self.open_reference(article.id)
        else:
            self.notify("No dossier for this engine. Its saved evidence is available with Enter.")

    @on(Markdown.LinkClicked, "#article")
    def article_link(self, event):
        href = unquote(event.href)
        if href.startswith(("https://", "http://")):
            self.notify(href, title="Source URL — consult in your browser", timeout=12)
            return
        if href.startswith("#"):
            self.query_one("#article", Markdown).goto_anchor(href[1:])
            return
        target, _, anchor = href.removeprefix("article:").partition("#")
        article = self.article_by_id.get(target)
        if not article:
            current = getattr(self, "current_article", None)
            relative = posixpath.normpath(posixpath.join(posixpath.dirname(current.id), target)) if current else ""
            article = self.article_by_id.get(relative) or self.article_by_id.get("project/" + target)
        if article:
            self.open_reference(article.id, anchor)
        else:
            self.notify("This link is not bundled in the offline library: " + clean(href))


class AccountingScreen(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(self, report, path, page_size=30):
        super().__init__()
        self.report = report
        self.path = path
        self.page_offset = 0
        self.history = []
        self.page_size = page_size

    def compose(self):
        with Vertical(id="accounting-box"):
            yield Static("ACCOUNTING / branches, aliases, coverage gaps", classes="panel-title")
            with VerticalScroll():
                yield Static(evidence(self.report), id="accounting-data")
            with Horizontal(classes="toolbar"):
                yield Button("Previous", id="account-prev", disabled=True)
                yield Button("Next", id="account-next", disabled=not self.has_more())
                yield Button("Close [Esc]", id="account-close")

    def has_more(self):
        return self.page_offset + self.page_size < max(self.report.get(key, 0) for key in
                                                   ("branch_count", "alias_count", "gap_count"))

    @on(Button.Pressed)
    async def buttons(self, event):
        if event.button.id == "account-close":
            self.dismiss()
            return
        if event.button.id == "account-next":
            self.history.append(self.page_offset)
            self.page_offset += self.page_size
        elif event.button.id == "account-prev" and self.history:
            self.page_offset = self.history.pop()
        else:
            return
        try:
            self.report, self.page_size = await self.app.page("usage", path=self.path, metric=self.report["metric"],
                                                              offset=self.page_offset, limit=30)
            self.query_one("#accounting-data", Static).update(evidence(self.report))
            self.query_one("#account-prev", Button).disabled = not self.history
            self.query_one("#account-next", Button).disabled = not self.has_more()
        except ClientError as exc:
            self.query_one("#accounting-data", Static).update(clean(exc))
