"""Exercise terminal navigation against a real read-only Unix socket service.

The optional Textual dependency is only required by this test module.
"""

import asyncio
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
    from textual.geometry import Region
    from textual.widgets import (Button, Checkbox, ContentSwitcher, DataTable, Input, Markdown,
                                 Select, Static, TabbedContent, TabPane, Tree)
    from filegnos_tui.app import AccountingScreen, FilegnosApp, Inspector
    from filegnos_tui.scan_dialog import ScanDialog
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
        # Enrichment also requires real ancestors (/tmp links to /private/tmp on macOS).
        base = Path(__file__).resolve().parent if os.name == "nt" else Path("/tmp").resolve()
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
        self.write("bin/llama-cli.exe" if os.name == "nt" else "bin/llama-cli", "").chmod(0o755)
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

    def painted(self, app, selector="#results"):
        table = app.query_one(selector, DataTable)
        region = Region(0, 0, table.size.width, table.size.height)
        return "\n".join(strip.text for strip in table.render_lines(region))

    async def test_source_groups_filter_drill_down_and_restore_position(self):
        self.write("apps/web/package.json", '{"name":"@team/frontend"}')
        self.write("apps/web/node_modules/lib/package.json", '{"name":"lib"}')
        self.write("apps/web/node_modules/lib/library.js", "let x = 1")
        self.write("apps/web/bootstrap.js", "let y = 2")
        with Index(self.database) as writer:
            writer.scan(self.root)
            writer.enrich()
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f4")
            await pilot.click("#find-source")
            await self.settle(app, pilot)
            overview = self.painted(app)
            for value in ("Git repository", "project", "Application", "@team/frontend", "Cache"):
                self.assertIn(value, overview)
            self.select_row(app, "results", lambda r: r["kind"] == "git" and r["application"] == "@team/frontend")
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertEqual([r["name"] for r in app.rows["results"]], ["bootstrap.js"])
            self.assertIn("@team/frontend", self.painted(app) + self.content(app, "#search-note"))
            await pilot.press("backspace")
            await self.settle(app, pilot)
            self.assertEqual(app.selected_row("results")["application"], "@team/frontend")
            app.query_one("#source-kind", Select).value = "dependency"
            await self.settle(app, pilot)
            self.assertIn("node_modules", self.painted(app))
            self.assertEqual(len(app.rows["results"]), 1)
            self.assertEqual(app.rows["results"][0]["application"], "@team/frontend")
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertEqual([r["name"] for r in app.rows["results"]], ["library.js"])
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertEqual(app.screen.path, self.path("apps/web/node_modules/lib/library.js"))
            await pilot.press("escape")
            await pilot.click("#source-back")
            await self.settle(app, pilot)
            self.assertEqual(app.selected_row("results")["kind"], "dependency")
            await pilot.click("#find")
            await self.settle(app, pilot)
            self.assertFalse(app.query_one("#source-tools").display)
            self.assertIn("Dependency", self.painted(app))

    async def test_dynamic_columns_fit_content_on_first_paint(self):
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f4")
            await self.settle(app, pilot)
            table = app.query_one("#results", DataTable)
            # A new page can paint before Textual gets its next idle event.
            for label, value in (("Model", "Declared Model"), ("Type", "Git + app")):
                app.fill_table("results", [{"path": "example"}], [(value, "example")],
                               labels=(label, "Path"))
                self.assertIn(value, table.render_line(1).text)

    async def test_model_identity_and_sizes_are_visible_before_long_paths(self):
        from test_filegnos_identity import gguf
        prefix = "directory-" * 12
        self.write(prefix + "/bootstrap/model.onnx", "X" * 2048)
        self.write(prefix + "/opaque.gguf").write_bytes(gguf(name="Declared Model", file_type=15))
        with Index(self.database) as writer:
            writer.scan(self.root)
            writer.enrich()
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f4")
            await pilot.click("#find-candidates")
            await self.settle(app, pilot)
            self.assertIn("2.0 KiB", self.painted(app))
            self.assertIn("bootstrap", self.painted(app))
            self.assertIn("Path", self.painted(app))
            await pilot.click("#find-models")
            await self.settle(app, pilot)
            self.assertIn("Declared Model", self.painted(app))
            self.assertIn("Q4_K_M", self.painted(app))
            self.assertIn("Metadata", self.painted(app))
            app.query_one("#category", Input).value = ""
            app.query_one("#query", Input).value = "model.onnx"
            await pilot.click("#find")
            await self.settle(app, pilot)
            self.assertIn("2.0 KiB", self.painted(app))
            self.assertIn("model.onnx", self.painted(app))
            self.assertEqual(app.selected_row("results")["path"], self.path(prefix + "/bootstrap/model.onnx"))

    async def test_engine_metadata_and_sizes_visible_without_horizontal_scrolling(self):
        prefix = "long-package-folder-" * 5
        self.write(prefix + "/bin/opencode.exe", "x" * 2048)
        self.write(prefix + "/package.json", json.dumps({
            "name": "@opencode/cli", "producer": "Example Studio", "releaseDate": "2026-03-16",
            "version": "2.0.4"}))
        with Index(self.database) as writer:
            writer.scan(self.root)
            writer.enrich()
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f5")
            await self.settle(app, pilot)
            register = self.painted(app, "#engine-table")
            for value in ("2.0 KiB", "0 B", "Producer", "Example Studio", "* Georgi Gerganov", "Version", "2.0.4"):
                self.assertIn(value, register)
            self.assertNotIn("Compatibility", register)
            self.assertNotIn("Released", register)
            self.assertNotIn("2026-03-16", register)
            self.assertEqual([r["engine"] for r in app.rows["engine-table"]], ["llama.cpp", "opencode"])
            self.select_row(app, "engine-table", lambda r: r["engine"] == "opencode")
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertIn("Example Studio (Metadata)", self.record_values(app))
            self.assertIn("2.0.4", self.record_values(app))

    def record_values(self, app):
        return [str(cell.content) for cell in app.screen.query("#record .record-value")]

    async def test_record_links_open_matching_articles_and_raw_evidence_is_second(self):
        import hashlib
        from test_filegnos_identity import gguf
        data = gguf(name="My model", finetune="1.1B-qat", file_type=15)
        self.write("test.gguf").write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        with Index(self.database) as writer:
            writer.scan(self.root)
            writer.enrich()
            writer.verify_models(hash_all=True)
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            app.query_one("#article-query", Input).value = "not-a-real-article"
            await pilot.press("f4")
            await pilot.click("#find-models")
            await self.settle(app, pilot)
            self.assertIn(digest[:12], self.painted(app))
            self.assertTrue(any(m == "search" and p.get("model_order") for m, p in self.server.calls))
            await pilot.click("#results", offset=(4, 1))
            await self.settle(app, pilot)
            tabs = app.screen.query_one(TabbedContent)
            self.assertEqual(tabs.active, "record-tab")
            self.assertEqual([pane.id for pane in tabs.query(TabPane)][:2], ["record-tab", "metadata-tab"])
            values = self.record_values(app)
            self.assertIn(digest, values)
            self.assertIn("1.1B-qat", values)
            self.assertIn("About 1.1 billion parameters", values)
            self.assertTrue(any("Q4_K_M" in v and "4-bit" in v for v in values))
            links = {button.name: button for button in app.screen.query("#record Button")}
            for key in ("gguf", "parameters", "qat", "quantization", "file-hashes"):
                self.assertIn("concepts/" + key, links)
            tabs.active = "metadata-tab"
            await pilot.pause()
            self.assertIn(digest, app.screen.query_one("#metadata", Static).content.code)
            tabs.active = "record-tab"
            await pilot.pause()
            await pilot.click(links["concepts/qat"])
            await self.settle(app, pilot)
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")
            self.assertEqual(app.current_article.id, "concepts/qat")
            self.assertEqual(app.selected_row("articles").id, "concepts/qat")

    async def test_mlx_weights_and_tensor_links_return_to_the_same_record(self):
        from test_filegnos_layout import safetensors
        data = safetensors({"__metadata__": {"format": "mlx", "modelspec.title": "Sample"},
                            "w": {"dtype": "U8", "shape": [2], "data_offsets": [0, 2]}}) + b"ab"
        self.write("sample.safetensors").write_bytes(data)
        with Index(self.database) as writer:
            writer.scan(self.root)
            writer.enrich()
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(110, 36)) as pilot:
            await self.settle(app, pilot)
            app.category_search("model")
            await self.settle(app, pilot)
            self.assertIn("MLX · safetensors", self.painted(app))
            self.select_row(app, "results", lambda row: row["name"] == "sample.safetensors")
            await pilot.press("enter")
            await self.settle(app, pilot)
            record = app.screen
            links = {button.name: button for button in record.query("#record Button")}
            for topic in ("mlx", "safetensors", "model-weights", "tensors"):
                await pilot.click(links["concepts/" + topic])
                await self.settle(app, pilot)
                self.assertEqual(app.current_article.id, "concepts/" + topic)
                await pilot.press("backspace")
                await self.settle(app, pilot)
                self.assertIs(app.screen, record)

    async def test_library_back_restores_live_record_and_search_without_new_requests(self):
        from test_filegnos_identity import gguf
        self.write("distilled.gguf").write_bytes(gguf(
            name="DeepSeek-R1-Distill-Qwen-7B", architecture="qwen2", finetune="7B-Instruct-QAT"))
        with Index(self.database) as writer:
            writer.scan(self.root)
            writer.enrich()
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f4")
            await pilot.click("#find-models")
            await self.settle(app, pilot)
            self.select_row(app, "results", lambda row: row["name"] == "distilled.gguf")
            await pilot.press("enter")
            await self.settle(app, pilot)
            record = app.screen
            self.assertIsInstance(record, Inspector)
            links = {button.name: button for button in record.query("#record Button")}
            self.assertIn("models/deepseek", links)
            button = links["models/qwen#architecture"]
            button.focus()
            await pilot.pause()
            scroll = record.query_one("#record")
            scroll.scroll_to_widget(button, top=True, animate=False)
            await pilot.pause()
            offset = scroll.scroll_y
            self.assertGreater(offset, 0)
            calls = list(self.server.calls)
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "models/qwen")
            self.assertGreater(app.query_one("#article-reader").scroll_y, 0)
            markdown = app.query_one("#article", Markdown)
            markdown.post_message(Markdown.LinkClicked(markdown, "article:concepts/attention"))
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "concepts/attention")
            await pilot.press("backspace")
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "models/qwen")
            await pilot.click("#library-back")
            await self.settle(app, pilot)
            self.assertIs(app.screen, record)
            self.assertEqual(record.query_one(TabbedContent).active, "record-tab")
            self.assertEqual(scroll.scroll_y, offset)
            self.assertIs(record.focused, button)
            # A second trip must work as well as the first.
            await pilot.click(button)
            await self.settle(app, pilot)
            await pilot.press("backspace")
            await self.settle(app, pilot)
            self.assertIs(app.screen, record)
            await pilot.press("escape")
            await self.settle(app, pilot)
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "search")
            self.assertEqual(app.selected_row("results")["name"], "distilled.gguf")
            self.assertIs(app.focused, app.query_one("#results"))
            self.assertEqual(self.server.calls, calls)

    async def test_library_back_retraces_filtered_links_without_intercepting_text_edits(self):
        app = FilegnosApp(offline=True, start_article="concepts/quantization")
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            button = app.query_one("#library-back", Button)
            self.assertTrue(button.disabled)
            query = app.query_one("#article-query", Input)
            section = app.query_one("#article-section", Select)
            section.value = "Concepts"
            query.value = "quantization"
            await self.settle(app, pilot)
            reader = app.query_one("#article-reader")
            reader.scroll_to(y=4, animate=False)
            await pilot.pause()
            self.assertEqual(reader.scroll_y, 4)
            markdown = app.query_one("#article", Markdown)
            markdown.post_message(Markdown.LinkClicked(markdown, "article:engines/llama-cpp"))
            await self.settle(app, pilot)
            self.assertEqual(app.selected_row("articles").id, "engines/llama-cpp")
            self.assertEqual(section.value, "all")
            query.focus()
            await pilot.press("l", "l", "backspace")
            await self.settle(app, pilot)
            self.assertEqual(query.value, "l")
            self.assertFalse(button.disabled)
            await pilot.click(button)
            await self.settle(app, pilot)
            self.assertEqual(section.value, "Concepts")
            self.assertEqual(query.value, "quantization")
            self.assertEqual(app.selected_row("articles").id, "concepts/quantization")
            self.assertEqual(reader.scroll_y, 4)
            self.assertTrue(button.disabled)

    async def test_explicit_view_switch_discards_suspended_record(self):
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f5")
            await self.settle(app, pilot)
            self.select_row(app, "engine-table", lambda row: row["engine"] == "llama.cpp")
            calls = list(self.server.calls)
            await pilot.click("#engine-dossier")
            await self.settle(app, pilot)
            await pilot.press("backspace")
            await self.settle(app, pilot)
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "engines")
            self.assertEqual(app.selected_row("engine-table")["engine"], "llama.cpp")
            self.assertEqual(self.server.calls, calls)
            app.query_one("#engine-table").focus()
            await pilot.press("enter")
            await self.settle(app, pilot)
            old_record = app.screen
            await pilot.click(old_record.query_one("#record Button"))
            await self.settle(app, pilot)
            await pilot.press("f4")
            await self.settle(app, pilot)
            self.assertFalse(old_record.is_attached)
            await pilot.press("f6", "backspace")
            await self.settle(app, pilot)
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "search")
            self.assertNotIsInstance(app.screen, Inspector)

    async def test_source_paging_and_fallback_on_older_service(self):
        self.server.page_caps["source_groups"] = 1
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("f4")
            await pilot.click("#find-source")
            await self.settle(app, pilot)
            await pilot.click("#results-next")
            await self.settle(app, pilot)
            self.assertEqual(app.selected_row("results")["kind"], "cache")
            app.query_one("#results", DataTable).focus()
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertEqual(app.selected_row("results")["name"], "cached.py")
            await pilot.press("backspace")
            await self.settle(app, pilot)
            self.assertEqual(app.offsets["results"], 1)
            self.assertEqual(app.selected_row("results")["kind"], "cache")
            await pilot.click("#results-prev")
            await self.settle(app, pilot)
            self.assertEqual(app.selected_row("results")["kind"], "git")
            self.server.missing_methods.add("source_groups")
            await pilot.press("f8")
            await self.settle(app, pilot)
            self.server.calls.clear()
            await pilot.click("#find-source")
            await self.settle(app, pilot)
            self.assertNotIn("source_groups", [method for method, _ in self.server.calls])
            self.assertIn("Git + app", self.painted(app))
            self.assertIn("Cache", self.painted(app))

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

    async def test_usage_failure_preserves_new_directory_without_old_totals(self):
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(100, 30)) as pilot:
            await self.settle(app, pilot)
            self.assertTrue(app.usage)
            self.server.missing_methods.add("usage")
            app.open_directory(self.path("src"))
            await self.settle(app, pilot)
            self.assertEqual(app.current_path, self.path("src"))
            self.assertIn("outer.py", [row["name"] for row in app.rows["files"]])
            self.assertFalse(app.usage)
            self.assertFalse(app.rows["categories"])
            self.assertIn("Disk usage unavailable", self.content(app, "#area-note"))
            self.server.missing_methods.clear()
            await pilot.press("f9")
            await self.settle(app, pilot)
            self.assertEqual(app.usage["path"], self.path("src"))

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

    async def test_ctrl_r_scans_an_edited_path_and_selects_the_new_root(self):
        other = self.home / "other project"
        source = other / "lib" / "example.py"
        source.parent.mkdir(parents=True)
        source.write_text("def example(): return 42\n", encoding="utf-8")
        app = FilegnosApp(client=Client(timeout=2), start_path=self.path("src/nested"))
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("ctrl+r")
            dialog = app.screen
            self.assertIsInstance(dialog, ScanDialog)
            field = dialog.query_one("#scan-path", Input)
            self.assertTrue(field.has_focus)
            self.assertEqual(field.value, self.path("src/nested"))
            self.assertEqual(self.content(dialog, "#scan-database"), self.reader.path)
            self.assertTrue(dialog.query_one("#scan-recursive", Checkbox).value)
            self.assertTrue(dialog.query_one("#scan-enrich", Checkbox).value)
            field.value = str(other)
            await pilot.press("enter")
            await self.settle(app, pilot)
            self.assertNotIsInstance(app.screen, ScanDialog)
            self.assertEqual(app.current_path, os.path.normcase(str(other)))
            self.assertEqual(app.query_one("#roots", Select).value, app.current_path)
            self.assertEqual([row["name"] for row in app.rows["files"]], ["lib"])
            self.assertEqual(self.reader.get(source)["details"]["symbols"][0]["name"], "example")
            self.assertFalse((self.home / ".filegnos" / "index.sqlite").exists())
            self.assertFalse({"scan", "enrich"} & {method for method, _ in self.server.calls})

    async def test_scan_menu_validation_cancel_and_metadata_only_shallow_refresh(self):
        direct = self.write("added.py", "import os\n")
        nested = self.write("src/added.py", "import json\n")
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            menu = app.query_one("#nav-scan", Button)
            self.assertLessEqual(menu.region.right, 80)
            painted = "".join(strip.text for strip in menu.render_lines(Region(0, 0, menu.size.width, 1)))
            self.assertIn("Ctrl+R Scan", painted)
            await pilot.click("#nav-scan")
            dialog = app.screen
            self.assertIsInstance(dialog, ScanDialog)
            self.assertEqual(dialog.query_one("#scan-path", Input).value, self.path())
            dialog.query_one("#scan-path", Input).value = str(direct)
            await pilot.press("enter")
            self.assertIs(app.screen, dialog)
            self.assertTrue(self.content(dialog, "#scan-error"))
            await pilot.press("escape")
            await self.settle(app, pilot)
            self.assertNotIsInstance(app.screen, ScanDialog)
            self.assertIsNone(self.reader.get(direct))
            await pilot.click("#nav-scan")
            await pilot.click("#scan-recursive")
            await pilot.click("#scan-enrich")
            await pilot.click("#scan-start")
            await self.settle(app, pilot)
            self.assertIn("added.py", [row["name"] for row in app.rows["files"]])
            self.assertEqual(self.reader.get(direct)["semantic_status"], "pending")
            self.assertIsNone(self.reader.get(nested))
            self.assertIsNotNone(self.reader.get(self.root / "src/outer.py"))

    async def test_first_scan_from_an_empty_index(self):
        empty = self.home / "empty.sqlite"
        with Index(empty):
            pass
        with Index(empty, read_only=True) as reader, patch.object(self.server, "index", reader):
            app = FilegnosApp(client=Client(timeout=2))
            async with app.run_test(size=(80, 24)) as pilot:
                await self.settle(app, pilot)
                self.assertIsNone(app.current_path)
                await pilot.press("ctrl+r")
                await pilot.click("#scan-cancel")
                await self.settle(app, pilot)
                self.assertEqual(reader.status()["roots"], [])
                await pilot.press("ctrl+r")
                app.screen.query_one("#scan-path", Input).value = self.path()
                await pilot.press("enter")
                await self.settle(app, pilot)
                self.assertEqual(app.current_path, self.path())
                self.assertEqual(app.query_one("#roots", Select).value, self.path())
                self.assertIn("README.md", [row["name"] for row in app.rows["files"]])

    async def test_ctrl_r_is_unavailable_offline_and_with_an_explicit_socket(self):
        for offline, socket in ((True, None), (False, self.server.path)):
            with self.subTest(offline=offline, socket=socket):
                app = FilegnosApp(client=Client(socket, timeout=2), offline=offline)
                async with app.run_test(size=(80, 24)) as pilot:
                    await self.settle(app, pilot)
                    self.assertEqual(app.connected, not offline)
                    await pilot.press("ctrl+r")
                    await self.settle(app, pilot)
                    self.assertNotIsInstance(app.screen, ScanDialog)
                    self.assertFalse({"scan", "enrich"} & {method for method, _ in self.server.calls})

    async def test_scan_is_responsive_and_escape_preserves_checkpoint(self):
        started, release = threading.Event(), threading.Event()
        original = Index._totals

        def pause_before_commit(index, *args):
            started.set()
            if not release.wait(10):
                raise TimeoutError("Scan was not released")
            return original(index, *args)

        previous = self.reader.status()
        new_file = self.write("new.py", "import os\n")
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            with patch.object(Index, "_totals", pause_before_commit):
                try:
                    await pilot.press("ctrl+r", "enter")
                    self.assertTrue(await asyncio.to_thread(started.wait, 3))
                    job = app.scan_job
                    await pilot.press("f7", "ctrl+r")
                    self.assertIs(app.scan_job, job)
                    self.assertIs(app.screen, app.default_screen)
                    self.assertEqual(app.query_one("#views", ContentSwitcher).current, "status")
                    self.assertTrue(app.query_one("#scan-bar").display)
                    self.assertIsNone(self.reader.get(new_file))
                    await pilot.press("escape")
                    self.assertTrue(job.stop.is_set())
                finally:
                    release.set()
                await self.settle(app, pilot)
            self.assertIsNone(app.scan_job)
            self.assertFalse(app.query_one("#scan-bar").display)
            self.assertEqual(self.reader.status(), previous)

    async def test_stop_during_enrichment_keeps_saved_metadata_and_reloads_view(self):
        started, release = threading.Event(), threading.Event()
        original = Index._extract

        def pause_during_extraction(index, *args):
            started.set()
            if not release.wait(10):
                raise TimeoutError("Enrichment was not released")
            return original(index, *args)

        new_file = self.write("new.py", "import os\n")
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            with patch.object(Index, "_extract", pause_during_extraction):
                try:
                    await pilot.press("ctrl+r", "enter")
                    self.assertTrue(await asyncio.to_thread(started.wait, 3))
                    self.assertIsNotNone(self.reader.get(new_file))
                    await pilot.click("#scan-stop")
                    self.assertTrue(app.scan_job.stop.is_set())
                finally:
                    release.set()
                await self.settle(app, pilot)
            self.assertEqual(self.reader.get(new_file)["semantic_status"], "pending")
            self.assertIn("new.py", [row["name"] for row in app.rows["files"]])

    async def test_scan_refuses_a_service_switch_during_confirmation(self):
        new_file = self.write("new.py")
        other_db = self.home / "other.sqlite"
        with Index(other_db):
            pass
        app = FilegnosApp(client=Client(timeout=2))
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            await pilot.press("ctrl+r")
            with Index(other_db, read_only=True) as other, patch.object(self.server, "index", other):
                await pilot.press("enter")
                await self.settle(app, pilot)
                self.assertIsNone(self.reader.get(new_file))
                self.assertEqual(other.status()["roots"], [])
                self.assertIsNone(app.scan_job)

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
            self.assertIn("Georgi Gerganov (Library)", self.record_values(app))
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
            self.assertTrue(app.query_one("#portrait", Static).display)
            self.assertEqual(app.current_article.portrait, "")
            self.assertEqual(app.current_article.portrait_image, "content/portraits/georgi-gerganov.png")
            self.assertTrue(app.query_one("#image-credits").display)
            self.assertFalse(app.screen.query("#portrait-mode"))
            reader_screen = app.screen
            self.assertTrue(await pilot.click("#image-credits"))
            await self.settle(app, pilot)
            self.assertIsNot(app.screen, reader_screen)
            app.screen.query_one("#image-tabs", TabbedContent).active = "generation-tab"
            await self.settle(app, pilot)
            self.assertIn(app.portrait_backend.reason, str(app.screen.query_one("#portrait-mode", Static).content))
            await pilot.press("escape")
            await self.settle(app, pilot)
            self.assertIs(app.screen, reader_screen)
            self.assertEqual(app.current_article.id, "people/georgi-gerganov")
            markdown.post_message(Markdown.LinkClicked(markdown, "REFERENCE.md"))
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "project/REFERENCE.md")
            self.assertFalse(app.query_one("#portrait", Static).display)
            self.assertFalse(app.query_one("#image-credits").display)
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
            self.assertIn("outer.py", self.record_values(app))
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
