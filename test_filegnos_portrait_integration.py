"""Exercise packaged portraits, the offline reader and the CLI startup boundary."""

from __future__ import annotations

from contextlib import redirect_stderr
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from filegnos_tui.__main__ import main, terminal_size

try:
    import textual
except ImportError:
    textual = None
else:
    from textual.containers import VerticalScroll
    from textual.widgets import ContentSwitcher, Input, Markdown
    from filegnos_tui.app import FilegnosApp
    from filegnos_tui.library import load_articles
    from filegnos_tui.portraits import Portrait, PortraitBackend, load_portrait, prepare_portraits

try:
    from PIL import Image
except ImportError:
    Image = None


class PortraitArgumentTests(unittest.TestCase):
    def test_terminal_size_falls_back_when_redirected_unavailable_or_empty(self):
        for output in (None, io.StringIO(), object()):
            with self.subTest(output=type(output).__name__), \
                    mock.patch("filegnos_tui.__main__.sys.__stdout__", output), \
                    mock.patch("filegnos_tui.__main__.os.get_terminal_size") as dimensions:
                self.assertIsNone(terminal_size())
                dimensions.assert_not_called()
        output = mock.Mock()
        output.isatty.return_value = True
        output.fileno.return_value = 17
        with mock.patch("filegnos_tui.__main__.sys.__stdout__", output):
            for measured in ((0, 24), (80, 0), (-1, 24), (80, -1)):
                with self.subTest(measured=measured), \
                        mock.patch("filegnos_tui.__main__.os.get_terminal_size", return_value=os.terminal_size(measured)):
                    self.assertIsNone(terminal_size())
            with mock.patch("filegnos_tui.__main__.os.get_terminal_size", side_effect=OSError("No console")):
                self.assertIsNone(terminal_size())
            output.fileno.side_effect = ValueError("Closed stream")
            with mock.patch("filegnos_tui.__main__.os.get_terminal_size") as dimensions:
                self.assertIsNone(terminal_size())
                dimensions.assert_not_called()

    def test_help_does_not_import_renderer_or_probe_terminal(self):
        script = """
import sys
class RejectNativeRenderer:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith('textual_image') or fullname == 'filegnos_tui.portraits':
            raise AssertionError('Help attempted to import the terminal renderer')
sys.meta_path.insert(0, RejectNativeRenderer())
from filegnos_tui.__main__ import main
try:
    main(['--help'])
except SystemExit as error:
    assert error.code == 0
else:
    raise AssertionError('Expected argparse help exit')
"""
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                                cwd=Path(__file__).parent, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--images", result.stdout)
        self.assertIn("--article", result.stdout)


@unittest.skipUnless(textual is not None, "Install filegnos[tui] for terminal UI tests")
class PortraitStartupTests(unittest.TestCase):
    def test_article_cli_passes_exact_id_with_online_offline_and_custom_docs(self):
        with tempfile.TemporaryDirectory() as temporary:
            docs = Path(temporary)
            (docs / "REFERENCE.md").write_text("# Custom reference\n\nProject notes.", encoding="utf-8")
            cases = [(["--article", "engines/splash"], "engines/splash", False, None),
                     (["--offline", "--article", "engines/splash"], "engines/splash", True, None),
                     (["--docs", str(docs), "--article", "project/REFERENCE.md"],
                      "project/REFERENCE.md", False, docs)]
            for arguments, identifier, offline, docs_dir in cases:
                with self.subTest(arguments=arguments), \
                        mock.patch("filegnos_tui.app.FilegnosApp", wraps=FilegnosApp) as construct, \
                        mock.patch.object(FilegnosApp, "run", autospec=True) as run, \
                        mock.patch("filegnos_tui.portraits.prepare_portraits", return_value=PortraitBackend()) as prepare, \
                        mock.patch("filegnos_tui.__main__.terminal_size", return_value=None):
                    self.assertEqual(main(arguments), 0)
                    construct.assert_called_once()
                    self.assertEqual(construct.call_args.kwargs["start_article"], identifier)
                    self.assertEqual(construct.call_args.kwargs["offline"], offline)
                    self.assertEqual(construct.call_args.kwargs["docs_dir"], docs_dir)
                    run.assert_called_once()
                    application = run.call_args.args[0]
                    self.assertIn(identifier, application.article_by_id)
                    prepare.assert_called_once_with("auto")

    def test_invalid_article_ids_and_conflicting_destination_fail_before_probe(self):
        with tempfile.TemporaryDirectory() as temporary:
            docs = Path(temporary)
            (docs / "REFERENCE.md").write_text("# Reference", encoding="utf-8")
            cases = [["--article", identifier] for identifier in
                     ("engines/missing", "", "Engines/splash", " engines/splash")]
            cases += [["--docs", str(docs), "--article", "project/reference.md"],
                      ["/indexed/path", "--article", "engines/splash"]]
            for arguments in cases:
                with self.subTest(arguments=arguments), \
                        mock.patch("filegnos_tui.portraits.prepare_portraits") as probe, \
                        mock.patch.object(FilegnosApp, "run") as run, \
                        redirect_stderr(io.StringIO()) as errors:
                    with self.assertRaises(SystemExit) as stopped:
                        main(arguments)
                    self.assertEqual(stopped.exception.code, 2)
                    self.assertIn("article", errors.getvalue().casefold())
                    probe.assert_not_called()
                    run.assert_not_called()

    def test_image_modes_are_prepared_before_textual_run(self):
        for mode in ("auto", "unicode", "sixel", "kitty"):
            with self.subTest(mode=mode):
                events = []
                backend = PortraitBackend(mode=mode, reason="test selection")
                application = SimpleNamespace(portrait_backend=None)

                def construct(*args, **kwargs):
                    events.append("construct")
                    self.assertTrue(kwargs["offline"])
                    return application

                def prepare(requested):
                    events.append("prepare")
                    self.assertEqual(requested, mode)
                    return backend

                def run():
                    events.append("run")
                    self.assertIs(application.portrait_backend, backend)

                application.run = run
                with mock.patch("filegnos_tui.app.FilegnosApp", side_effect=construct), \
                        mock.patch("filegnos_tui.portraits.prepare_portraits", side_effect=prepare), \
                        mock.patch("filegnos_tui.__main__.terminal_size", return_value=None):
                    self.assertEqual(main(["--offline", "--images", mode]), 0)
                self.assertEqual(events, ["construct", "prepare", "run"])

    def test_real_console_dimensions_reach_textual_even_with_term_dumb(self):
        output = mock.Mock()
        output.isatty.return_value = True
        output.fileno.return_value = 17
        application = mock.Mock()
        with mock.patch("filegnos_tui.app.FilegnosApp", return_value=application), \
                mock.patch("filegnos_tui.portraits.prepare_portraits", return_value=PortraitBackend()), \
                mock.patch("filegnos_tui.__main__.sys.__stdout__", output), \
                mock.patch("filegnos_tui.__main__.os.get_terminal_size", return_value=os.terminal_size((80, 24))) as dimensions, \
                mock.patch.dict(os.environ, {"TERM": "dumb"}):
            self.assertEqual(main(["--offline", "--images", "unicode"]), 0)
        # argparse may also measure help width while creating its parser.
        dimensions.assert_any_call(17)
        application.run.assert_called_once_with(size=(80, 24))

    def test_invalid_docs_are_reported_before_terminal_probe(self):
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch("filegnos_tui.portraits.prepare_portraits") as probe, \
                redirect_stderr(io.StringIO()) as errors:
            with self.assertRaises(SystemExit) as stopped:
                main(["--offline", "--docs", str(Path(temporary) / "missing")])
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn("Documentation directory does not exist", errors.getvalue())
            probe.assert_not_called()

    def test_programmatic_app_import_and_headless_start_never_query_terminal(self):
        script = """
import asyncio
import sys
from unittest import mock
class RejectNativeRenderer:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith('textual_image'):
            raise AssertionError('Programmatic app imported a probing renderer')
sys.meta_path.insert(0, RejectNativeRenderer())
from filegnos_tui.app import FilegnosApp
async def check():
    with mock.patch('filegnos_tui.portraits._probe') as probe:
        app = FilegnosApp(offline=True)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            await app.workers.wait_for_complete()
            assert app.portrait_backend.mode == 'unicode'
            probe.assert_not_called()
    assert not any(name.startswith('textual_image') for name in sys.modules)
asyncio.run(check())
"""
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                                cwd=Path(__file__).parent, timeout=25)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(textual is not None, "Install filegnos[tui] for terminal UI tests")
class PortraitReaderTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipUnless(Image is not None, "Pillow is required to decode packaged PNG portraits")
    def test_every_registered_image_decodes_within_the_terminal_renderer_limits(self):
        names = {a.portrait_image for a in load_articles() if a.section != "Project"}
        self.assertEqual(len(names), 72)
        for name in sorted(names):
            with self.subTest(image=name), load_portrait(name) as image:
                self.assertEqual(image.mode, "L")
                darkest, lightest = image.getextrema()
                self.assertLess(darkest, lightest, "Image rendered as a solid rectangle")

    async def settle(self, app, pilot):
        for _ in range(2):
            await pilot.pause()
            await app.workers.wait_for_complete()
        await pilot.pause()

    async def test_explicit_splash_article_opens_library_and_only_selects_initially(self):
        app = FilegnosApp(offline=True, start_article="engines/splash")
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")
            self.assertEqual(app.current_article.id, "engines/splash")
            self.assertEqual(app.current_article.title, "Splash")
            self.assertEqual(app.selected_row("articles").id, "engines/splash")
            app.show_article("people/alan-turing")
            await self.settle(app, pilot)
            await pilot.press("f2", "f6")
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "people/alan-turing")
            query = app.query_one("#article-query", Input)
            query.value = "Alan Turing"
            await self.settle(app, pilot)
            query.value = ""
            await self.settle(app, pilot)
            await pilot.press("f9")
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "people/alan-turing")

    async def test_explicit_custom_document_uses_file_id_and_preserves_later_selection(self):
        with tempfile.TemporaryDirectory() as temporary:
            docs = Path(temporary)
            (docs / "README.md").write_text("# Project overview\n\nStart here.", encoding="utf-8")
            (docs / "REFERENCE.md").write_text("# Custom API guide\n\nSelected by filename.", encoding="utf-8")
            app = FilegnosApp(offline=True, docs_dir=docs, start_article="project/REFERENCE.md")
            async with app.run_test(size=(120, 40)) as pilot:
                await self.settle(app, pilot)
                self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")
                self.assertEqual(app.current_article.id, "project/REFERENCE.md")
                self.assertEqual(app.current_article.title, "Custom API guide")
                self.assertEqual(app.current_article.source, "Project documentation · REFERENCE.md")
                self.assertNotIn(str(docs), str(app.query_one("#article-source").content))
                self.assertEqual(app.selected_row("articles").id, "project/REFERENCE.md")
                self.assertFalse(app.query_one("#portrait-panel").display)
                app.show_article("project/README.md")
                await self.settle(app, pilot)
                await pilot.press("f2", "f6", "f9")
                await self.settle(app, pilot)
                self.assertEqual(app.current_article.id, "project/README.md")

    async def test_project_readme_opens_first_without_resetting_later_navigation(self):
        with tempfile.TemporaryDirectory() as temporary:
            docs = Path(temporary)
            (docs / "rEaDmE.md").write_text("# Getting started\n\nWelcome to this project.", encoding="utf-8")
            (docs / "REFERENCE.md").write_text("# Reference\n\nOther documentation.", encoding="utf-8")
            app = FilegnosApp(offline=True, docs_dir=docs)
            async with app.run_test(size=(120, 40)) as pilot:
                await self.settle(app, pilot)
                self.assertEqual(app.query_one("#views", ContentSwitcher).current, "library")
                self.assertEqual(app.current_article.id, "project/rEaDmE.md")
                self.assertEqual(app.current_article.title, "Getting started")
                self.assertNotEqual(app.rows["articles"][0].id, app.current_article.id)
                self.assertEqual(app.selected_row("articles").id, app.current_article.id)
                app.show_article("people/geoffrey-hinton")
                await self.settle(app, pilot)
                await pilot.press("f2", "f6")
                await self.settle(app, pilot)
                self.assertEqual(app.current_article.id, "people/geoffrey-hinton")
                query = app.query_one("#article-query", Input)
                query.value = "Geoffrey Hinton"
                await self.settle(app, pilot)
                query.value = ""
                await self.settle(app, pilot)
                await pilot.press("f9")
                await self.settle(app, pilot)
                self.assertEqual(app.current_article.id, "people/geoffrey-hinton")

    async def test_initial_article_falls_back_when_project_has_no_readme(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = FilegnosApp(offline=True, docs_dir=temporary)
            async with app.run_test(size=(80, 24)) as pilot:
                await self.settle(app, pilot)
                self.assertEqual(app.current_article.id, app.rows["articles"][0].id)

    async def test_bundled_project_readme_is_the_initial_article(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "filegnos_tui"
            content = package / "content"
            project = content / "project"
            project.mkdir(parents=True)
            (content / "catalog.json").write_text("[]", encoding="utf-8")
            (project / "A.md").write_text("# Another document\n\nFirst alphabetically.", encoding="utf-8")
            (project / "README.md").write_text("# Packaged overview\n\nBundled project introduction.", encoding="utf-8")
            with mock.patch("filegnos_tui.library.files", return_value=package):
                app = FilegnosApp(offline=True)
            async with app.run_test(size=(80, 24)) as pilot:
                await self.settle(app, pilot)
                self.assertEqual(app.current_article.id, "project/README.md")
                self.assertEqual(app.current_article.title, "Packaged overview")
                self.assertEqual(app.rows["articles"][0].id, "project/A.md")
                self.assertIn("Bundled project documentation", app.current_article.source)

    def assert_visible_portrait(self, portrait, panel, app):
        """Content and display=True alone do not prove a portrait was laid out."""
        region, viewport, screen = portrait.region, panel.content_region, app.screen.region
        visible_width = max(0, min(region.right, viewport.right, screen.right)
                            - max(region.x, viewport.x, screen.x))
        visible_height = max(0, min(region.bottom, viewport.bottom, screen.bottom)
                             - max(region.y, viewport.y, screen.y))
        self.assertGreaterEqual(region.height, 4, "Portrait has no usable measured height")
        self.assertGreaterEqual(visible_width, 8, "Portrait is horizontally clipped out of its panel")
        self.assertGreaterEqual(visible_height, 4, "Portrait is vertically clipped out of its panel")

    def assert_visible_paragraphs(self, app, reader):
        viewport = reader.content_region
        visible_rows = set()
        for paragraph in app.query_one("#article", Markdown).query("MarkdownParagraph"):
            region = paragraph.region
            if min(region.right, viewport.right) <= max(region.x, viewport.x):
                continue
            visible_rows.update(range(max(region.y, viewport.y), min(region.bottom, viewport.bottom)))
        self.assertGreaterEqual(len(visible_rows), 2, "Article viewport shows too little paragraph text")

    @unittest.skipUnless(Image is not None, "Pillow is required to decode packaged PNG portraits")
    async def test_real_png_renders_as_unicode_with_caption_and_documents_hide_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            docs = Path(temporary)
            (docs / "REFERENCE.md").write_text("# Reference\n\n" + "Some project documentation.\n\n" * 50,
                                               encoding="utf-8")
            app = FilegnosApp(offline=True, docs_dir=docs)
            async with app.run_test(size=(120, 40)) as pilot:
                await self.settle(app, pilot)
                app.show_article("people/geoffrey-hinton")
                await self.settle(app, pilot)
                portrait = app.query_one("#portrait", Portrait)
                panel = app.query_one("#portrait-panel", VerticalScroll)
                reader = app.query_one("#article-reader", VerticalScroll)
                self.assertEqual(portrait.image_name, "content/portraits/hinton.png")
                self.assertIsNotNone(portrait._image)
                self.assertEqual(portrait._image.mode, "L")
                self.assertEqual(portrait.render_mode, "unicode")
                self.assertIn(app.current_article.portrait_caption, portrait.content.plain)
                self.assertIn("Geoffrey Hinton", portrait.content.plain)
                self.assertNotIn("Symbolic portrait", portrait.content.plain)
                self.assertTrue(app.query_one("#image-credits").display)
                self.assertFalse(app.screen.query("#portrait-mode"))
                self.assertNotIn("Image copyright", app.query_one("#article", Markdown).source)
                self.assertTrue(panel.display)
                self.assert_visible_portrait(portrait, panel, app)
                self.assert_visible_paragraphs(app, reader)
                with_portrait = reader.region.width
                app.show_article("project/REFERENCE.md")
                await self.settle(app, pilot)
                self.assertFalse(panel.display)
                self.assertFalse(portrait.display)
                self.assertIsNone(portrait._image)
                self.assertEqual(portrait.image_name, "")
                self.assertFalse(app.query_one("#image-credits").display)
                self.assertGreater(reader.region.width, with_portrait)
                self.assertTrue(app.query_one("#article", Markdown).query("MarkdownParagraph"))
                app.show_article("people/geoffrey-hinton")
                await self.settle(app, pilot)
                self.assertTrue(panel.display)
                self.assertIsNotNone(portrait._image)
                self.assertTrue(app.query_one("#image-credits").display)
                self.assert_visible_portrait(portrait, panel, app)

    async def test_unavailable_png_decoder_preserves_legacy_art_and_independent_credits(self):
        with mock.patch("filegnos_tui.portraits.load_portrait", side_effect=ValueError("Invalid PNG")):
            app = FilegnosApp(offline=True, start_article="people/alan-turing")
            async with app.run_test(size=(80, 24)) as pilot:
                await self.settle(app, pilot)
                portrait = app.query_one("#portrait", Portrait)
                self.assertIsNone(portrait._image)
                self.assertEqual(portrait.image_name, "content/portraits/alan-turing.png")
                self.assertIn("ALAN TURING", portrait.content.plain)
                self.assertTrue(app.query_one("#image-credits").display)
                app.show_article("concepts/qat")
                await self.settle(app, pilot)
                self.assertNotIn("ALAN TURING", portrait.content.plain)
                self.assertEqual(portrait.image_name, "content/portraits/qat.png")
                self.assertTrue(app.query_one("#image-credits").display)

    @unittest.skipUnless(Image is not None, "Pillow is required to decode packaged PNG portraits")
    async def test_article_scroll_keeps_portrait_fixed_and_small_layout_readable(self):
        app = FilegnosApp(offline=True)
        async with app.run_test(size=(120, 40)) as pilot:
            await self.settle(app, pilot)
            app.show_article("people/geoffrey-hinton")
            await self.settle(app, pilot)
            portrait = app.query_one("#portrait", Portrait)
            panel = app.query_one("#portrait-panel", VerticalScroll)
            reader = app.query_one("#article-reader", VerticalScroll)
            portrait_region = portrait.region
            panel_scroll = panel.scroll_y
            self.assert_visible_portrait(portrait, panel, app)
            self.assert_visible_paragraphs(app, reader)
            reader.scroll_end(animate=False)
            await pilot.pause()
            self.assertGreater(reader.scroll_y, 0)
            self.assertEqual(portrait.region, portrait_region)
            self.assertEqual(panel.scroll_y, panel_scroll)
            await pilot.resize_terminal(80, 24)
            await self.settle(app, pilot)
            self.assertTrue(panel.display)
            self.assertGreaterEqual(panel.region.width, 14)
            self.assertGreaterEqual(reader.region.width, 24)
            self.assertGreaterEqual(reader.region.height, 3)
            self.assertLessEqual(reader.region.right, app.screen.size.width)
            self.assertLessEqual(reader.region.bottom, app.screen.size.height)
            self.assertLessEqual(panel.region.right, reader.region.x)
            self.assertIsNotNone(portrait._image)
            self.assertTrue(app.query_one("#article", Markdown).query("MarkdownParagraph"))
            self.assert_visible_portrait(portrait, panel, app)
            reader.scroll_home(animate=False)
            await pilot.pause()
            self.assert_visible_paragraphs(app, reader)

    async def test_unavailable_native_renderer_keeps_offline_reader_usable(self):
        with mock.patch("filegnos_tui.portraits._interactive_streams", return_value=True), \
                mock.patch("filegnos_tui.portraits.import_module", side_effect=ModuleNotFoundError("textual_image")), \
                mock.patch.dict(os.environ, {"TERM": "xterm-256color", "TERM_PROGRAM": ""}):
            backend = prepare_portraits("auto")
        self.assertEqual(backend.mode, "unicode")
        self.assertIn("renderer unavailable", backend.reason)
        app = FilegnosApp(offline=True, portrait_backend=backend)
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            app.show_article("people/geoffrey-hinton")
            await self.settle(app, pilot)
            portrait = app.query_one("#portrait", Portrait)
            self.assertEqual(portrait.render_mode, "unicode")
            self.assertTrue(portrait.display)
            self.assertTrue(str(portrait.content))
            self.assertTrue(app.query_one("#article", Markdown).children)
            self.assert_visible_portrait(portrait, app.query_one("#portrait-panel", VerticalScroll), app)


if __name__ == "__main__":
    unittest.main()
