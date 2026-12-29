"""Terminal atlas. Inventory access is exclusively through the public UDS client."""

from __future__ import annotations

import asyncio
import posixpath
from urllib.parse import unquote

from rich.syntax import Syntax
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.worker import WorkerCancelled, WorkerFailed
from textual.widgets import (Button, ContentSwitcher, DataTable, Footer, Input,
                             Markdown, Select, Static, TabbedContent, TabPane, Tree)

from filegnos_client import Client, ClientError, RemoteError
from .library import load_articles
from .presentation import accounting_note, clean, dump, size
from .portraits import Portrait, PortraitBackend
from .treemap import DiskMap


HELP = """# The Filegnos terminal atlas

**F2 Tree · F3 Areas · F4 Search · F5 Engines · F6 Library · F7 Status**

Use **Tab / Shift+Tab** to move between panels, arrow keys inside lists,
and **Enter** to open a directory, inspect a file or read an article.
Tree branches expand with **Space**. Use **Backspace** to go to the parent
directory while browsing. Buttons and tabs also accept mouse clicks.
In wide tables, **Left / Right** scroll horizontally to reveal clipped columns.

**F8** reconnects to the socket. **F9** refreshes the current view from the
saved index. **F10 / Ctrl+Q** quits. **Escape** closes this window or an inspector.

## Inventory

Choose an indexed root in the top bar. The directory table and area view
share a current path and byte metric. Previous/next buttons page through
large results. Category selection opens a search across **all indexed roots**;
the search API has no subtree filter. Search supports the existing language,
repository, manifest, virtual environment, cache and dependency filters.

The inspector displays metadata, model identity, symbols, relationships and
a bounded context map. Nothing here opens indexed file contents, launches an
engine, scans a directory or changes the database. Engine candidates are
saved observations; runtime compatibility remains unknown.

## Space is an observation

**logical-paths** counts each path. **logical-unique** counts known file
identities once. **allocated-unique** uses reported allocation, when known.
Areas use regular-file category totals for the whole selected subtree,
not just the visible page. Watch coverage and measurement notices. A zero
with unavailable allocation is not proof that a file occupies no space.

## The encyclopedia

The library works offline. Search titles and article text, choose a section,
and follow internal article or project-document links. Source URLs are
displayed for reference; the client never fetches web content. Photo portraits
are credited grayscale newspaper adaptations. Compatible terminals show PNGs;
other terminals show a Unicode rendition of the same image. The library
footer reports the selected display mode. Use `--images unicode` to disable
graphics detection, or `--images sixel` / `--images kitty` to override it.
Native PNG protocols require Python 3.12+; Python 3.11 uses Unicode.
Use `--article engines/splash` to start on a specific Library card, or combine
it with `--offline` to read without connecting to the service.

## License notices

Filegnos software uses Apache-2.0; image credits retain each photograph's
separate terms. Click a caption's asterisk to read those credits.
The optional native renderer **textual-image**, by Simon Hayessen, uses
**LGPL-3.0-or-later** and remains separately replaceable. The distribution
includes `licenses/DEPENDENCIES.txt`, `licenses/LGPL-3.0.txt` and
`licenses/GPL-3.0.txt` with its notices, license copies and source links.

Start a service in another terminal with `python -m filegnos serve`.
If the index is empty, first use `python -m filegnos scan PATH`.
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


class Inspector(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(self, path):
        super().__init__()
        self.path = path
        self.page_offset = 0
        self.history = []
        self.page_size = 30

    def compose(self):
        with Vertical(id="inspector-box"):
            yield Static(Text("INSPECT  " + clean(self.path)), id="inspect-title")
            yield Static("Loading saved evidence…", id="inspect-message", markup=False)
            with TabbedContent():
                with TabPane("Metadata & symbols"):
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

    @work(exclusive=True)
    async def load(self):
        try:
            node = await self.app.rpc("get", path=self.path)
            self.query_one("#metadata", Static).update(evidence(node))
            self.query_one("#inspect-message", Static).update(
                "Saved checkpoint evidence · no file contents opened" if node else "Path is no longer indexed")
        except ClientError as exc:
            self.query_one("#inspect-message", Static).update("Metadata unavailable; other evidence is requested independently.")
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
        if event.button.id == "close-inspector":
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
        self._article_render = None
        self.start_path = start_path
        self.start_article = start_article
        self.offline = offline
        self.portrait_backend = portrait_backend or PortraitBackend()
        self.connected = False
        self.methods = set()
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
        self.tree_loaded = set()
        self.tree_epoch = 0
        self.initializing = True

    def compose(self) -> ComposeResult:
        yield Static(" FILEGNOS  ▪  TERMINAL ATLAS                              LOCAL INDEX / READ ONLY", id="masthead")
        with Horizontal(id="menu"):
            for key, label in (("tree", "F2 Tree"), ("areas", "F3 Areas"), ("search", "F4 Search"),
                               ("engines", "F5 Engines"), ("library", "F6 Library"), ("status", "F7 Status")):
                yield Button(label, id="nav-" + key)
        yield Static("OFFLINE · Connecting to the local socket…", id="connection", markup=False)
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
                yield Static("INDEX SEARCH  /  all indexed roots · Enter a result to inspect", classes="panel-title")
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
                yield Static("Search paths and existing classifications. No files are read.", id="search-note", markup=False)
                yield DataTable(id="results", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("Previous", id="results-prev", disabled=True)
                    yield Button("Next", id="results-next", disabled=True)
                    yield Button("Models", id="find-models")
                    yield Button("Model candidates", id="find-candidates")
                    yield Button("Source code", id="find-source")
            with Vertical(id="engines"):
                yield Static("ENGINE REGISTER  /  indexed candidates & related commands", classes="panel-title")
                yield Static("Compatibility is unknown. A saved command is not proof of an installed, runnable engine.", id="engine-note", markup=False)
                yield DataTable(id="engine-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("Previous", id="engine-table-prev", disabled=True)
                    yield Button("Next", id="engine-table-next", disabled=True)
                    yield Button("Read engine dossier", id="engine-dossier")
            with Horizontal(id="library"):
                with Vertical(id="library-index"):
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
                    yield Static("", id="article-source", markup=False)
                    yield Static("", id="portrait-mode", markup=False)
            with VerticalScroll(id="status"):
                yield Static("CHECKPOINT & SERVICE  /  F8 reconnect · F9 refresh", classes="panel-title")
                yield Static("Not connected. The encyclopedia is available offline with F6.", id="status-data", markup=False)
        yield Footer()

    def on_mount(self):
        self.theme = "textual-dark"
        self.screen.set_class(self.size.width < 100 or self.size.height < 30, "compact")
        columns = {"files": ("Name", "Category", "Bytes", "State"),
                   "results": ("Path", "Kind", "Category", "Logical bytes"),
                   "engine-table": ("Engine", "Role", "Path", "Compatibility"),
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
            self.action_view("library")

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
    async def action_connect(self):
        self.query_one("#connection", Static).update("CONNECTING · waiting for the local service…")
        try:
            caps = await self.rpc("capabilities")
            if not isinstance(caps, dict) or caps.get("api_version") != 1:
                raise ClientError("This client requires Filegnos API v1")
            self.methods = set(caps.get("methods", []))
            status = await self.rpc("status")
            self.connected = True
            self.query_one("#connection", Static).update(
                f"CONNECTED · API v1 · {status.get('nodes', 0):,} indexed nodes · saved checkpoint · F9 refresh")
            self.query_one("#status-data", Static).update(evidence({"capabilities": caps, "status": status}))
            roots = [r["path"] for r in status.get("roots", [])]
            select = self.query_one("#roots", Select)
            with self.prevent(Select.Changed):
                select.set_options([(clean(path), path) for path in roots])
            self.reset_tree(roots)
            if roots:
                previous = self.current_path or ""
                owner = next((root for root in roots if previous == root or
                              previous.startswith(root.rstrip("/\\") + "/") or
                              previous.startswith(root.rstrip("/\\") + "\\")), None)
                target = self.start_path or (previous if owner else roots[0])
                with self.prevent(Select.Changed):
                    select.value = owner or roots[0]
                self.start_path = None
                self.open_directory(target)
            else:
                self.current_path = None
                self.clear_inventory()
                self.query_one("#files-note", Static).update("The index has no roots. Run: python -m filegnos scan PATH")
        except (ClientError, KeyError, TypeError, ValueError) as exc:
            self.connected = False
            self.failure(exc)
            self.query_one("#status-data", Static).update("Connection unavailable.\n" + clean(exc) +
                "\nStart the service: python -m filegnos serve\nF8 retries. The library remains available with F6.")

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

    def fill_table(self, key, rows, cells):
        table = self.query_one("#" + key, DataTable)
        table.clear()
        self.rows[key] = rows
        for number, row in enumerate(cells):
            table.add_row(*(Text(clean(cell)) for cell in row), key=str(number))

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
                self.push_screen(Inspector(node["path"]))
                return
            path = node["path"]
            rows, actual = await self.page("children", path=path, metric=self.metric, offset=self.offsets["files"])
            report, self.usage_page_size = await self.page("usage", path=path, metric=self.metric, limit=30)
            self.current_path, self.current_node, self.usage = path, node, report
            if node.get("root"):
                with self.prevent(Select.Changed):
                    self.query_one("#roots", Select).value = node["root"]
            self.query_one("#breadcrumb", Static).update(" " + clean(path) + "  /  " + self.metric)
            self.fill_table("files", rows, [(r["name"] + ("/" if r["kind"] == "directory" else ""),
                r.get("category", "unknown"), size(r.get("usage_bytes")),
                "INACCESSIBLE" if r.get("inaccessible") else "PARTIAL" if not r.get("coverage_complete")
                else r.get("semantic_status", "")) for r in rows])
            self.set_paging("files", len(rows), actual)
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
            self.push_screen(Inspector(data["path"]))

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
        self.query_one("#views", ContentSwitcher).current = view
        # Inventory controls have no effect on the offline encyclopedia.
        self.query_one("#scope").display = view != "library"
        self.query_one("#breadcrumb").display = view != "library"
        for button in self.query("#menu Button"):
            button.set_class(button.id == "nav-" + view, "active")
        if view == "engines" and self.connected:
            self.load_engines()
        targets = {"tree": "files", "areas": "disk-map", "search": "query", "engines": "engine-table",
                   "library": "articles", "status": "status"}
        self.query_one("#" + targets[view]).focus()

    def action_help(self):
        self.push_screen(HelpScreen())

    def action_up(self):
        if self.query_one("#views", ContentSwitcher).current in {"tree", "areas"}:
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
        if key.startswith("nav-"):
            self.action_view(key[4:])
        elif key == "parent":
            self.action_up()
        elif key == "inspect-current" and self.current_path:
            self.push_screen(Inspector(self.current_path))
        elif key == "find":
            self.submit_search()
        elif key == "find-models":
            self.category_search("model")
        elif key == "find-candidates":
            self.category_search("model_candidate")
        elif key == "find-source":
            self.category_search("source")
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
            self.show_article(row.id)
        elif key == "categories":
            self.category_search(row)
        elif key == "files" and row.get("kind") == "directory":
            self.open_directory(row["path"])
        else:
            self.push_screen(Inspector(row["path"]))

    @on(DiskMap.CategorySelected)
    def map_selected(self, event):
        self.category_search(event.category)

    def category_search(self, category):
        for key in ("query", "language", "repository", "manifest"):
            self.query_one("#" + key, Input).value = ""
        for key in ("venv", "cache", "dependency"):
            self.query_one("#filter-" + key, Select).value = "any"
        self.query_one("#category", Input).value = category
        self.action_view("search")
        self.submit_search()

    @on(Input.Submitted)
    def input_submitted(self, event):
        if event.input.id == "article-query":
            self.filter_articles()
        elif event.input.id in {"query", "category", "language", "repository", "manifest"}:
            self.submit_search()

    def submit_search(self):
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
        self.offsets["results"] = 0
        self.histories["results"].clear()
        self.run_search()

    @work(exclusive=True, group="search")
    async def run_search(self):
        if not self.connected:
            self.query_one("#search-note", Static).update("Offline. Press F8 to connect before searching the index.")
            return
        self.query_one("#search-note", Static).update("Searching saved observations…")
        try:
            result, actual = await self.page("search", offset=self.offsets["results"], **self.search_params)
            rows = result["nodes"]
            summary = result["summary"]
            self.fill_table("results", rows, [(r["path"], r["kind"], r.get("category", "unknown"), size(r.get("size"))) for r in rows])
            self.set_paging("results", len(rows), actual)
            self.query_one("#results-next", Button).disabled = self.offsets["results"] + len(rows) >= summary["matches"]
            self.query_one("#search-note", Static).update(
                f"{summary['matches']:,} matches across all roots · offset {self.offsets['results']} · "
                f"{summary.get('sources', 0):,} source files · AST parsed {summary.get('ast', {}).get('parsed', 0):,} · saved checkpoint")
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
            rows, actual = await self.page("engines", offset=self.offsets["engine-table"])
            self.fill_table("engine-table", rows, [(r["engine"], r["role"], r["path"], r.get("runtime_compatibility", "unknown")) for r in rows])
            self.set_paging("engine-table", len(rows), actual)
            self.query_one("#engine-note", Static).update(
                f"{len(rows)} candidates · offset {self.offsets['engine-table']} · compatibility unknown · Enter inspects; dossier explains the project")
        except ClientError as exc:
            self.failure(exc)

    @on(Input.Changed, "#article-query")
    @on(Select.Changed, "#article-section")
    def library_filter_changed(self):
        if not self.initializing:
            self.filter_articles()

    def filter_articles(self, *, initial=False):
        query = self.query_one("#article-query", Input).value.casefold().strip()
        section = self.query_one("#article-section", Select).value
        rows = [article for article in self.articles
                if (section == "all" or article.section == section)
                and (not query or query in (article.title + " " + article.summary + " " + article.body).casefold())]
        self.fill_table("articles", rows, [(a.title, a.section) for a in rows])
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
            self._article_render = self.render_article("Try a shorter query or another section.")
            self.query_one("#portrait", Portrait).set_portrait(None)
            self.query_one("#portrait-panel").display = False
            self.query_one("#article-source", Static).update("")

    def show_article(self, article_id, anchor=""):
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
        self.query_one("#portrait-mode", Static).update(self.portrait_backend.reason)
        body = article.body.partition("\n")[2] if article.body.startswith("# ") else article.body
        self._article_render = self.render_article(body, anchor)
        self.query_one("#article-source", Static).update(clean(article.source))

    @work(exclusive=True, group="article")
    async def render_article(self, body, anchor=""):
        markdown = self.query_one("#article", Markdown)
        await markdown.update(body)
        self.query_one("#article-reader", VerticalScroll).scroll_home(animate=False)
        if anchor:
            self.call_after_refresh(markdown.goto_anchor, anchor)

    @on(Portrait.CreditsRequested, "#portrait")
    async def portrait_credits(self, event):
        event.stop()
        article, rendered = self.current_article, self._article_render
        if (not article or not article.portrait_copyright or not rendered
                or event.image_name != article.portrait_image):
            return
        try:
            await rendered.wait()
        except (WorkerCancelled, WorkerFailed):
            return
        self.call_after_refresh(self._scroll_portrait_credits, article, rendered)

    def _scroll_portrait_credits(self, article, rendered):
        # A queued click must not target an article selected in the meantime.
        if (self.current_article is not article or self._article_render is not rendered
                or self.query_one("#portrait", Portrait).image_name != article.portrait_image):
            return
        headings = [heading for heading in self.query_one("#article", Markdown).query("MarkdownH2")
                    if str(heading.content).strip() == "* Image copyright"]
        if headings:
            reader = self.query_one("#article-reader", VerticalScroll)
            reader.focus(scroll_visible=False)
            reader.scroll_to_widget(headings[-1], top=True, animate=False, immediate=True)

    def show_engine_article(self, engine):
        normalized = engine.replace("_", "-").casefold()
        article = next((a for a in self.articles if "engine" in a.section.casefold() and
                        (normalized in a.id.casefold() or engine.casefold() in a.title.casefold())), None)
        if article:
            self.action_view("library")
            self.show_article(article.id)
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
            self.show_article(article.id, anchor)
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
