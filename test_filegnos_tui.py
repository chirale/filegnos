"""Exercise terminal navigation against a real read-only Unix socket service.

The optional Textual dependency is only required by this test module.
"""

import json
import os
from pathlib import Path
import re
import tempfile
import threading
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.ipc import IndexServer, RPCError, unix_available
from filegnos_client import Client

try:
    import textual
except ImportError:
    textual = None
else:
    from textual.widgets import Button, ContentSwitcher, DataTable, Input, Markdown, Select, Static, Tree
    from filegnos_tui.app import AccountingScreen, FilegnosApp, Inspector
    from filegnos_tui.treemap import DiskMap


class RecordingServer(IndexServer):
    """Record actual wire calls and simulate advertised older API capabilities."""

    def __init__(self, index, **kwargs):
        super().__init__(index, **kwargs)
        self.calls = []
        self.missing_methods = set()
        self.page_caps = {}

    def capabilities(self):
        result = super().capabilities()
        result["methods"] = [method for method in result["methods"] if method not in self.missing_methods]
        return result

    def _dispatch(self, method, params):
        self.calls.append((method, dict(params)))
        if method in self.missing_methods:
            raise RPCError(-32601, "Method not found")
        if method in self.page_caps and params.get("limit", 100) > self.page_caps[method]:
            raise RPCError(-32001, "Response too large; reduce limit")
        return super()._dispatch(method, params)


@unittest.skipUnless(textual is not None, "Install filegnos[tui] for terminal UI tests")
@unittest.skipUnless(unix_available(), "AF_UNIX unavailable")
class TerminalSocketTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Windows sockaddr_un has a 108-byte address budget; keep fixture short.
        base = Path(__file__).resolve().parent if os.name == "nt" else Path("/tmp")
        self.directory = tempfile.TemporaryDirectory(prefix=".ft-", dir=base)
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name)
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.root = self.home / "project"
        self.root.mkdir()
        self.write(".git")
        self.write("pyproject.toml", "[project]\nname = 'example'\nversion = '0.1'\n")
        self.write("README.md", "# Test fixture\n")
        self.write("src/outer.py", "import json\nclass Outer: pass\n")
        self.write("src/nested/inner.py", "import pathlib\ndef calculate(): return 42\n")
        self.write(".cache/cached.py", "import os\n")
        self.write("weights.gguf", "GGUF")
        self.write("bin/llama-cli.exe" if os.name == "nt" else "bin/llama-cli", "")
        self.database = self.home / "index.sqlite"
        with Index(self.database) as writer:
            writer.scan(self.root)
            writer.enrich(limit=50)
        self.reader = Index(self.database, read_only=True)
        self.addCleanup(self.reader.close)
        self.server = None
        self.thread = None
        self.addCleanup(self.stop_server)
        self.start_server()

    def write(self, name, text=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def start_server(self):
        self.server = RecordingServer(self.reader, timeout=1)
        try:
            self.server.start()
        except OSError as exc:
            self.server.close()
            self.skipTest(f"AF_UNIX stream unavailable: {exc}")
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       args=(self.stop_event,), daemon=True)
        self.thread.start()

    def stop_server(self):
        if self.thread is not None:
            self.stop_event.set()
            self.thread.join(3)
            self.assertFalse(self.thread.is_alive())
            self.thread = None
        if self.server is not None:
            self.server.close()

    async def settle(self, app, pilot):
        # Mount and selection messages can schedule workers on the next turn.
        for _ in range(2):
            await pilot.pause()
            await app.workers.wait_for_complete()
        await pilot.pause()

    def path(self, relative=""):
        return os.path.normcase(str(self.root / relative))

    def select_row(self, app, table_id, predicate):
        position = next(i for i, row in enumerate(app.rows[table_id]) if predicate(row))
        table = app.query_one("#" + table_id, DataTable)
        table.move_cursor(row=position)
        table.focus()

    def content(self, app, selector):
        return str(app.query_one(selector, Static).content)

    async def test_nested_navigation_tree_and_file_inspector_use_wire_evidence(self):
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            self.assertTrue(app.connected)
            self.assertEqual(app.current_path, self.path())
            tree = app.query_one("#directory-tree", Tree)
            root = tree.root.children[0]
            root.expand()
            await self.settle(app, pilot)
            src = next(node for node in root.children if node.data.get("name") == "src")
            src.expand()
            await self.settle(app, pilot)
            self.assertTrue(any(node.data.get("name") == "nested" for node in src.children))
            tree.select_node(src)
            await self.settle(app, pilot)
            self.assertEqual(app.current_path, self.path("src"))
            self.select_row(app, "files", lambda row: row["name"] == "nested")
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertEqual(app.current_path, self.path("src/nested"))
            self.select_row(app, "files", lambda row: row["name"] == "inner.py")
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertIsInstance(app.screen, Inspector)
            metadata = json.loads(app.screen.query_one("#metadata", Static).content.code)
            relations = json.loads(app.screen.query_one("#relations", Static).content.code)
            context = json.loads(app.screen.query_one("#context", Static).content.code)
            self.assertEqual(metadata["path"], self.path("src/nested/inner.py"))
            self.assertTrue(relations["relations"])
            self.assertEqual(context["path"], metadata["path"])
            self.assertTrue({"get", "children", "usage", "relations", "context"}.issubset(
                {method for method, _ in self.server.calls}))
            await pilot.press("escape", "backspace")
            await self.settle(app, pilot)
            self.assertEqual(app.current_path, self.path("src"))

    async def test_category_map_opens_existing_search_and_filters_go_over_socket(self):
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f3")
            disk_map = app.query_one("#disk-map", DiskMap)
            self.assertEqual(disk_map.categories, app.usage["categories"])
            disk_map.selected_category = "source"
            disk_map.focus()
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "search")
            self.assertEqual(app.search_params["category"], "source")
            self.assertTrue(app.rows["results"])
            self.assertTrue(all(row["category"] == "source" for row in app.rows["results"]))
            app.query_one("#language", Input).value = "python"
            app.query_one("#repository", Input).value = str(self.root)
            app.query_one("#manifest", Input).value = str(self.root / "pyproject.toml")
            for name in ("venv", "cache", "dependency"):
                app.query_one("#filter-" + name, Select).value = "no"
            app.query_one("#query", Input).focus()
            await pilot.press("enter")
            await self.settle(app, pilot)
            params = [params for method, params in self.server.calls if method == "search"][-1]
            for key, value in {"language": "python", "category": "source", "cache": False,
                               "dependency": False, "venv": False, "summary": True}.items():
                self.assertEqual(params[key], value)
            self.assertEqual(params["repository"], str(self.root))
            self.assertEqual(params["manifest"], str(self.root / "pyproject.toml"))
            self.assertEqual({row["name"] for row in app.rows["results"]}, {"outer.py", "inner.py"})

    async def test_byte_metric_and_engine_capability_are_respected(self):
        self.server.missing_methods.add("engines")
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            app.query_one("#metric", Select).value = "logical-unique"
            await self.settle(app, pilot)
            self.assertEqual(app.usage["metric"], "logical-unique")
            self.assertEqual([params for method, params in self.server.calls if method == "usage"][-1]["metric"], "logical-unique")
            await pilot.press("f5")
            await self.settle(app, pilot)
            self.assertEqual(app.rows["engine-table"], [])
            self.assertIn("does not advertise engines", self.content(app, "#engine-note"))
            self.assertNotIn("engines", [method for method, _ in self.server.calls])
            await pilot.press("f6")
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id.casefold(), "project/readme.md")
            app.query_one("#article-query", Input).value = "Hinton"
            await self.settle(app, pilot)
            self.assertTrue(any("Hinton" in article.title for article in app.rows["articles"]))

    async def test_initial_article_stays_visible_after_connection_and_reconnect(self):
        app = FilegnosApp(client=Client(timeout=2), start_article="engines/splash")
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            self.assertTrue(app.connected)
            self.assertEqual(app.current_path, self.path())
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")
            self.assertEqual(app.current_article.id, "engines/splash")
            self.assertEqual(app.selected_row("articles").id, "engines/splash")
            app.show_article("concepts/transformers")
            await pilot.press("f8")
            await self.settle(app, pilot)
            self.assertTrue(app.connected)
            self.assertEqual(app.current_article.id, "concepts/transformers")
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")

    async def test_initial_article_remains_available_when_socket_connection_fails(self):
        self.stop_server()
        app = FilegnosApp(client=Client(timeout=0.1), start_article="engines/splash")
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            self.assertFalse(app.connected)
            self.assertIn("REQUEST FAILED", self.content(app, "#connection"))
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")
            self.assertEqual(app.current_article.id, "engines/splash")

    async def test_offline_library_and_reconnect_after_service_restart(self):
        app = FilegnosApp(client=Client(timeout=0.5), offline=True)
        async with app.run_test(size=(100, 30)) as pilot:
            await self.settle(app, pilot)
            self.assertFalse(app.connected)
            self.assertEqual(self.server.calls, [])
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")
            self.assertTrue(app.rows["articles"])
            await pilot.press("f8")
            await self.settle(app, pilot)
            self.assertTrue(app.connected)
            self.stop_server()
            await pilot.press("f8")
            await self.settle(app, pilot)
            self.assertFalse(app.connected)
            self.assertIn("REQUEST FAILED", self.content(app, "#connection"))
            self.assertTrue(app.rows["articles"])
            self.start_server()
            await pilot.press("f8")
            await self.settle(app, pilot)
            self.assertTrue(app.connected)
            self.assertEqual(app.current_path, self.path())

    async def test_reduced_directory_pages_keep_offsets_and_previous_navigation(self):
        self.server.page_caps["children"] = 2
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            self.assertEqual(app.page_sizes["files"], 1)
            first = app.rows["files"][0]["path"]
            self.assertFalse(app.query_one("#files-next", Button).disabled)
            await pilot.click("#files-next")
            await self.settle(app, pilot)
            self.assertEqual(app.offsets["files"], 1)
            self.assertNotEqual(app.rows["files"][0]["path"], first)
            await pilot.click("#files-prev")
            await self.settle(app, pilot)
            self.assertEqual(app.offsets["files"], 0)
            self.assertEqual(app.rows["files"][0]["path"], first)
            self.assertTrue(app.query_one("#files-prev", Button).disabled)
            calls = [params for method, params in self.server.calls if method == "children"]
            self.assertTrue(any(params["limit"] == 1 and params["offset"] == 1 for params in calls))

    async def test_start_path_selects_nested_directory(self):
        app = FilegnosApp(client=Client(timeout=2), start_path=self.path("src/nested"))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            self.assertEqual(app.current_path, self.path("src/nested"))
            self.assertEqual([row["name"] for row in app.rows["files"]], ["inner.py"])

    async def test_accounting_reduced_page_does_not_skip_branches(self):
        self.server.page_caps["usage"] = 2
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            self.assertEqual(len(app.usage["branches"]), 1)
            self.assertGreater(app.usage["branch_count"], 1)
            first = app.usage["branches"][0]["path"]
            await pilot.press("f3")
            await pilot.click("#accounting")
            await self.settle(app, pilot)
            self.assertIsInstance(app.screen, AccountingScreen)
            self.assertFalse(app.screen.query_one("#account-next", Button).disabled)
            await pilot.click("#account-next")
            await self.settle(app, pilot)
            usage_calls = [params for method, params in self.server.calls if method == "usage"]
            self.assertEqual(usage_calls[-1]["offset"], 1)
            self.assertEqual(usage_calls[-1]["limit"], 1)
            self.assertNotEqual(app.screen.report["branches"][0]["path"], first)
            await pilot.click("#account-prev")
            await self.settle(app, pilot)
            self.assertEqual(app.screen.report["branches"][0]["path"], first)
            await pilot.press("escape")
            self.assertNotIsInstance(app.screen, AccountingScreen)

    async def test_engine_register_dossier_and_optional_inspector_capabilities(self):
        self.server.missing_methods.update({"relations", "context"})
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f5")
            await self.settle(app, pilot)
            self.assertTrue(app.rows["engine-table"])
            self.select_row(app, "engine-table", lambda row: row["engine"] == "llama.cpp")
            self.assertEqual(app.selected_row("engine-table")["runtime_compatibility"], "unknown")
            await pilot.click("#engine-dossier")
            await self.settle(app, pilot)
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")
            self.assertIn("llama.cpp", app.current_article.title)
            await pilot.press("f5")
            await self.settle(app, pilot)
            self.select_row(app, "engine-table", lambda row: row["engine"] == "llama.cpp")
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertIsInstance(app.screen, Inspector)
            for name in ("relations", "context"):
                self.assertIn("does not advertise", str(app.screen.query_one("#" + name, Static).content))
                self.assertNotIn(name, [method for method, _ in self.server.calls])

    async def test_start_path_in_second_root_keeps_root_selector_in_sync(self):
        other = self.home / "z-other"
        nested = other / "nested"
        nested.mkdir(parents=True)
        (nested / "other.txt").write_text("Another indexed root", encoding="utf-8")
        with Index(self.database) as writer:
            writer.scan(other)
        app = FilegnosApp(client=Client(timeout=2), start_path=str(nested))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            self.assertEqual(app.current_path, os.path.normcase(str(nested)))
            self.assertEqual(app.query_one("#roots", Select).value, os.path.normcase(str(other)))
            self.assertEqual([row["name"] for row in app.rows["files"]], ["other.txt"])
            await pilot.press("f8")
            await self.settle(app, pilot)
            self.assertEqual(app.current_path, os.path.normcase(str(nested)))
            self.assertEqual(app.query_one("#roots", Select).value, os.path.normcase(str(other)))
            app.query_one("#roots", Select).value = self.path()
            await self.settle(app, pilot)
            self.assertEqual(app.current_path, self.path())

    async def test_offline_related_and_project_markdown_links_navigate_without_network(self):
        app = FilegnosApp(client=Client(timeout=0.5), offline=True)
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            app.show_article("engines/llama-cpp")
            await self.settle(app, pilot)
            markdown = app.query_one("#article", Markdown)
            href = next(href for href in re.findall(r"\]\(([^)]+)\)", markdown.source)
                        if "people/georgi-gerganov" in href)
            markdown.post_message(Markdown.LinkClicked(markdown, href))
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "people/georgi-gerganov")
            self.assertFalse(app.query_one("#portrait", Static).display)
            self.assertEqual(app.current_article.portrait, "")
            self.assertEqual(app.current_article.portrait_image, "")
            markdown.post_message(Markdown.LinkClicked(markdown, "REFERENCE.md"))
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "project/REFERENCE.md")
            self.assertFalse(app.query_one("#portrait", Static).display)
            with patch("webbrowser.open") as browser:
                markdown.post_message(Markdown.LinkClicked(markdown, "https://example.com/source"))
                await self.settle(app, pilot)
                browser.assert_not_called()
            self.assertEqual(self.server.calls, [])

    async def test_large_metadata_keeps_other_evidence_and_library_rendering_available(self):
        app = FilegnosApp(client=Client(timeout=2), start_path=self.path("src"))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f6")
            app.show_article("engines/llama-cpp")
            await self.settle(app, pilot)
            markdown = app.query_one("#article", Markdown)
            # Inspect mounted blocks, not merely the Markdown source property:
            # update() must actually finish composing the reader's content.
            headings = [block.content.plain for block in markdown.query("MarkdownH2")]
            paragraphs = [block.content.plain for block in markdown.query("MarkdownParagraph")]
            self.assertIn("The portable workshop", headings)
            self.assertTrue(any("Created by Georgi Gerganov" in text for text in paragraphs))
            await pilot.press("f2")
            self.select_row(app, "files", lambda row: row["name"] == "outer.py")
            self.server.calls.clear()
            self.server.page_caps["get"] = 0
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertIsInstance(app.screen, Inspector)
            self.assertIn("Metadata unavailable", str(app.screen.query_one("#inspect-message", Static).content))
            self.assertIn("Response too large", str(app.screen.query_one("#metadata", Static).content))
            relations = json.loads(app.screen.query_one("#relations", Static).content.code)
            context = json.loads(app.screen.query_one("#context", Static).content.code)
            self.assertTrue(relations["relations"])
            self.assertEqual(context["path"], self.path("src/outer.py"))
            methods = [method for method, _ in self.server.calls]
            self.assertEqual(methods, ["get", "relations", "context"])
            await pilot.press("escape", "f6")
            app.show_article("people/georgi-gerganov")
            await self.settle(app, pilot)
            headings = [block.content.plain for block in markdown.query("MarkdownH2")]
            self.assertIn("The small-tool tradition", headings)
            self.assertNotIn("The portable workshop", headings)


if __name__ == "__main__":
    unittest.main()
