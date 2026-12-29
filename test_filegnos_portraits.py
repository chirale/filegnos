"""Bounded terminal detection, PNG fallback and headless rendering checks."""

from contextlib import contextmanager
import asyncio
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import PropertyMock, patch


HAS_TEXTUAL = importlib.util.find_spec("textual") is not None
HAS_PILLOW = importlib.util.find_spec("PIL") is not None
if HAS_TEXTUAL:
    from rich.text import Text
    from textual.app import App
    from textual.widgets import Static
    from filegnos_tui import portraits


class ProbeStream(io.StringIO):
    def __init__(self):
        super().__init__()
        self.buffer = self

    def isatty(self):
        return True

    def fileno(self):
        return 1


class ProbeTerminal:
    """Only the adapter operations used during the bounded exchange."""

    def __init__(self, response):
        self.response = iter(response)
        self.restored = False
        self.timeouts = []
        self.probe_terminal = lambda: None

    @contextmanager
    def capture_mode(self):
        try:
            yield
        finally:
            self.restored = True

    def get_tiocgwinsz(self):
        return 24, 80, 800, 480

    def prepare_terminal_sequence(self, value):
        return value

    def read(self, _fd, _length, timeout):
        self.timeouts.append(timeout)
        return next(self.response, "")

    @staticmethod
    def CellSize(width, height):
        return SimpleNamespace(width=width, height=height)

    @staticmethod
    def TerminalCapabilities(cell_size, *, sixel, tgp):
        return SimpleNamespace(cell_size=cell_size, sixel=sixel, tgp=tgp)


@unittest.skipUnless(HAS_TEXTUAL, "install filegnos[tui] for portrait rendering tests")
class PortraitDetectionTests(unittest.TestCase):
    def test_import_never_imports_the_image_library_or_probes_terminal(self):
        code = """
import sys
from filegnos_tui import portraits
assert 'textual_image' not in sys.modules
assert 'PIL' not in sys.modules
assert portraits.PortraitBackend().mode == 'unicode'
"""
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, b"")

    def test_unicode_and_redirected_streams_never_load_or_query_image_backend(self):
        with patch.object(portraits, "import_module", side_effect=AssertionError("unexpected import")):
            self.assertEqual(portraits.prepare_portraits("unicode").mode, "unicode")
            with patch.object(portraits, "_interactive_streams", return_value=False):
                for mode in ("auto", "sixel", "kitty"):
                    result = portraits.prepare_portraits(mode)
                    self.assertEqual(result.mode, "unicode")
                    self.assertIn("redirected", result.reason)
        with self.assertRaises(ValueError):
            portraits.prepare_portraits("arbitrary")

    def test_dumb_terminal_is_not_probed_in_automatic_mode(self):
        with patch.object(portraits, "_interactive_streams", return_value=True), \
                patch.dict(os.environ, {"TERM": "dumb"}), \
                patch.object(portraits, "import_module", side_effect=AssertionError("unexpected import")):
            self.assertEqual(portraits.prepare_portraits().mode, "unicode")

    def test_apple_terminal_uses_unicode_without_unsupported_queries(self):
        with patch.object(portraits, "_interactive_streams", return_value=True), \
                patch.dict(os.environ, {"TERM": "xterm-256color", "TERM_PROGRAM": "Apple_Terminal", "TMUX": ""}), \
                patch.object(portraits, "MACOS_PREVIEW", True), \
                patch.object(portraits, "_probe") as probe:
            backend = portraits.prepare_portraits()
            self.assertEqual(backend.mode, "unicode")
            self.assertIn("Apple Terminal", backend.reason)
            self.assertIn("Open PNG in Preview", backend.reason)
            probe.assert_not_called()

    def test_protocol_selection_and_cache_are_ready_before_widget_import(self):
        terminal = ProbeTerminal("")
        sentinel = object()

        def widget_class(mode):
            self.assertIs(terminal.probe_terminal._result, caps)
            self.assertIn(mode, {"sixel", "kitty"})
            return sentinel

        with patch.object(portraits, "_interactive_streams", return_value=True), \
                patch.dict(os.environ, {"TERM": "xterm-256color", "TERM_PROGRAM": ""}), \
                patch.object(portraits, "import_module", return_value=terminal), \
                patch.object(portraits, "_widget_class", side_effect=widget_class):
            for sixel, tgp, expected in ((True, True, "sixel"), (False, True, "kitty"),
                                         (False, False, "unicode")):
                caps = terminal.TerminalCapabilities(terminal.CellSize(9, 18), sixel=sixel, tgp=tgp)
                with patch.object(portraits, "_probe", return_value=caps):
                    backend = portraits.prepare_portraits()
                    self.assertEqual(backend.mode, expected)
                    self.assertEqual((backend.cell_width, backend.cell_height), (9, 18))
                    if expected != "unicode":
                        self.assertIs(backend.widget_class, sentinel)
            with patch.object(portraits, "_probe", return_value=caps):
                backend = portraits.prepare_portraits("sixel")
                self.assertEqual(backend.mode, "sixel")
                self.assertIn("override", backend.reason)

    def test_probe_parses_interleaved_replies_and_restores_input_mode(self):
        terminal = ProbeTerminal("\x1b_Gi=42751;OK\x1b\\\x1b[6;24;12t\x1b[?64;4;22c")
        stdin, stdout = ProbeStream(), ProbeStream()
        with patch.object(sys, "__stdin__", stdin), patch.object(sys, "__stdout__", stdout), \
                patch.object(portraits.time, "monotonic", return_value=1_000_000_000.0):
            caps = portraits._probe(terminal)
        self.assertTrue(caps.sixel)
        self.assertTrue(caps.tgp)
        self.assertEqual((caps.cell_size.width, caps.cell_size.height), (12, 24))
        self.assertTrue(terminal.restored)
        self.assertEqual(stdout.getvalue().count("\x1b[c"), 1)
        self.assertTrue(all(0 < timeout <= portraits.PROBE_TIMEOUT for timeout in terminal.timeouts))

    def test_eof_deadline_and_reply_budget_bound_uncooperative_terminals(self):
        stdin, stdout = ProbeStream(), ProbeStream()
        with patch.object(sys, "__stdin__", stdin), patch.object(sys, "__stdout__", stdout):
            terminal = ProbeTerminal("")
            caps = portraits._probe(terminal)
            self.assertFalse(caps.sixel or caps.tgp)
            self.assertEqual(len(terminal.timeouts), 1)
            self.assertTrue(terminal.restored)
            terminal = ProbeTerminal("a" * 100)
            with patch.object(portraits, "MAX_REPLY", 8):
                portraits._probe(terminal)
            self.assertEqual(len(terminal.timeouts), 8)
            terminal = ProbeTerminal("a" * 100)
            with patch.object(portraits.time, "monotonic", side_effect=(0.0, 0.1, 0.7)):
                portraits._probe(terminal)
            self.assertEqual(len(terminal.timeouts), 1)
            self.assertTrue(terminal.restored)

    def test_failures_degrade_and_warp_partial_support_is_not_selected(self):
        terminal = ProbeTerminal("")
        caps = terminal.TerminalCapabilities(terminal.CellSize(10, 20), sixel=False, tgp=True)
        with patch.object(portraits, "_interactive_streams", return_value=True), \
                patch.dict(os.environ, {"TERM": "xterm-256color", "TERM_PROGRAM": "WarpTerminal"}), \
                patch.object(portraits, "import_module", return_value=terminal), \
                patch.object(portraits, "_probe", return_value=caps):
            self.assertEqual(portraits.prepare_portraits().mode, "unicode")
        with patch.object(portraits, "_interactive_streams", return_value=True), \
                patch.dict(os.environ, {"TERM": "xterm-256color", "TERM_PROGRAM": ""}), \
                patch.object(portraits, "import_module", side_effect=ImportError("image package absent")):
            backend = portraits.prepare_portraits()
            self.assertEqual(backend.mode, "unicode")
            self.assertIn("unavailable", backend.reason)


@unittest.skipUnless(HAS_TEXTUAL and HAS_PILLOW, "install filegnos[tui] for PNG display tests")
class PortraitImageTests(unittest.TestCase):
    def setUp(self):
        from PIL import Image

        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.package = Path(self.directory.name)
        self.assets = self.package / "content" / "portraits"
        self.assets.mkdir(parents=True)
        self.image = Image.new("L", (16, 16), 0)
        for y in range(8, 16):
            for x in range(16):
                self.image.putpixel((x, y), 255)
        self.image.save(self.assets / "fixture.png")
        self.enterContext(patch.object(portraits, "files", return_value=self.package))

    def test_package_png_decode_and_source_integrity(self):
        original = (self.assets / "fixture.png").read_bytes()
        decoded = portraits.load_portrait("content/portraits/fixture.png")
        self.assertEqual(decoded.mode, "L")
        self.assertEqual(decoded.size, (16, 16))
        self.assertEqual(decoded.getpixel((0, 0)), 0)
        self.assertEqual(decoded.getpixel((0, 15)), 255)
        self.assertEqual((self.assets / "fixture.png").read_bytes(), original)

    def test_decode_rejects_path_escape_corruption_and_resource_limits(self):
        for name in ("../fixture.png", "/tmp/fixture.png", "content/portraits/../../fixture.png",
                     "https://example.com/image.png", "fixture.jpg"):
            with self.assertRaises(ValueError):
                portraits.load_portrait(name)
        (self.assets / "corrupt.png").write_bytes(b"not an image")
        with self.assertRaises(ValueError):
            portraits.load_portrait("corrupt.png")
        with patch.object(portraits, "MAX_PNG_BYTES", 16), self.assertRaises(ValueError):
            portraits.load_portrait("fixture.png")
        with patch.object(portraits, "MAX_PNG_PIXELS", 128), self.assertRaises(ValueError):
            portraits.load_portrait("fixture.png")

    def test_unicode_fallback_preserves_shape_and_handles_no_color(self):
        original = self.image.tobytes()
        halfcells = portraits.unicode_portrait(self.image, columns=16)
        self.assertIsInstance(halfcells, Text)
        self.assertEqual(len(halfcells.plain.splitlines()), 8)
        self.assertEqual(set(halfcells.plain), {"▀", "\n"})
        self.assertIn("rgb(0,0,0)", str(halfcells.spans[0].style))
        self.assertIn("rgb(255,255,255)", str(halfcells.spans[-1].style))
        monochrome = portraits.unicode_portrait(self.image, columns=16, monochrome=True)
        self.assertEqual(monochrome.plain.splitlines()[0], "█" * 16)
        self.assertEqual(monochrome.plain.splitlines()[-1], " " * 16)
        self.assertEqual(self.image.tobytes(), original)

    def test_apple_terminal_contrast_survives_small_grayscale_range(self):
        from PIL import Image

        # A low-contrast image should still be distinguishable after rounding.
        image = Image.new("L", (16, 16), 122)
        image.paste(124, (0, 8, 16, 16))
        with patch.dict(os.environ, {"TERM_PROGRAM": "Apple_Terminal", "TERM": "xterm-256color",
                                     "TMUX": ""}), App()._context():
            os.environ.pop("NO_COLOR", None)
            widget = portraits.Portrait()
            widget._image = image
            body = widget._unicode_content()
            self.assertEqual(body.spans[0].style.color.number, 232)
            self.assertEqual(body.spans[-1].style.color.number, 255)
            for name, value in (("NO_COLOR", "1"), ("TERM", "xterm")):
                with patch.dict(os.environ, {name: value}):
                    lines = widget._unicode_content().plain.splitlines()
                    self.assertEqual(lines[0], "█" * 30)
                    self.assertEqual(lines[-1], " " * 30)

    def test_preview_uses_only_validated_bundled_png_files(self):
        with patch.object(portraits, "MACOS_PREVIEW", True), patch.object(subprocess, "run") as run:
            (self.assets / "invalid.png").write_bytes(b"not an image")
            for name in ("../../fixture.png", "/tmp/fixture.png", "invalid.png", "unknown.png"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    portraits.open_in_preview(name)
            if os.name == "posix":
                (self.assets / "link.png").symlink_to(self.assets / "fixture.png")
                with self.assertRaises(ValueError):
                    portraits.open_in_preview("link.png")
            run.assert_not_called()
            portraits.open_in_preview("content/portraits/fixture.png")
            run.assert_called_once_with(
                ["/usr/bin/open", "-b", "com.apple.Preview", str(self.assets / "fixture.png")],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=True)
            with patch.object(portraits, "MACOS_PREVIEW", False), self.assertRaises(OSError):
                portraits.open_in_preview("fixture.png")
            run.assert_called_once()

    @unittest.skipUnless(importlib.util.find_spec("textual_image") is not None,
                         "install textual-image to check Kitty resource cleanup")
    def test_kitty_cleanup_deletes_only_its_id_and_frees_data_without_uploading(self):
        from textual_image import _terminal

        previous = getattr(_terminal.probe_terminal, "_result", None)
        _terminal.probe_terminal._result = _terminal.TerminalCapabilities(
            _terminal.CellSize(10, 20), sixel=False, tgp=True)
        if previous is not None:
            self.addCleanup(setattr, _terminal.probe_terminal, "_result", previous)
        else:
            self.addCleanup(delattr, _terminal.probe_terminal, "_result")
        output = io.StringIO()
        with patch.object(sys, "__stdout__", output):
            widget_class = portraits._widget_class("kitty")
            from textual_image.renderable import tgp

            self.enterContext(patch.object(tgp, "prepare_terminal_sequence", side_effect=lambda value: value))
            widget = widget_class(self.image)
            renderable = widget.render()
            self.assertEqual(output.getvalue(), "")
            # Simulate one already-uploaded image without sending PNG bytes
            # or requiring a native terminal during the test.
            renderable.terminal_image_id = 4242
            widget.image = None
            renderable.cleanup()
        self.assertEqual(output.getvalue(), "\x1b_Ga=d,d=I,i=4242,q=2\x1b\\")
        self.assertIsNone(renderable.terminal_image_id)


@unittest.skipUnless(HAS_TEXTUAL and HAS_PILLOW, "install filegnos[tui] for PNG display tests")
class PortraitWidgetTests(unittest.IsolatedAsyncioTestCase):
    async def wait_for_portrait_width(self, pilot, widget, width):
        # Pilot.pause ends by refreshing the screen, which may enqueue a new
        # Resize (and another one when scrollbars disappear). Wait for the
        # observable layout and pixels together, rather than a fixed sleep.
        deadline = asyncio.get_running_loop().time() + 2.0
        while asyncio.get_running_loop().time() < deadline:
            await pilot.pause()
            if (widget.content_size.width == width and
                    len(widget.content.plain.splitlines()[0]) == width):
                return
        self.fail(f"Portrait did not finish resizing to {width} columns")

    async def test_delayed_resize_uses_current_geometry_instead_of_stale_event(self):
        from PIL import Image
        from textual.events import Resize
        from textual.geometry import Size

        widget = portraits.Portrait()
        widget._image = Image.new("L", (32, 32), 90)
        # A queued event can precede a later compositor pass. Resampling
        # should match the geometry being displayed, not the obsolete width.
        with App()._context(), \
                patch.object(portraits.Portrait, "content_size", new_callable=PropertyMock,
                             return_value=Size(20, 10)):
            widget.on_resize(Resize(Size(30, 15), Size(30, 15)))
        self.assertEqual(len(widget.content.plain.splitlines()[0]), 20)

    async def test_credit_marker_supports_mouse_and_enter_in_all_render_paths(self):
        from PIL import Image
        from textual.geometry import Region

        class NativeRaster(Static):
            def __init__(self, image, **kwargs):
                kwargs.pop("on_error", None)
                super().__init__("Native raster", **kwargs)
                self.image = image

        for mode in ("unicode", "native", "missing-pillow"):
            with self.subTest(mode=mode):
                backend = (portraits.PortraitBackend("kitty", "test", widget_class=NativeRaster)
                           if mode == "native" else portraits.PortraitBackend())

                class CaptionApp(App):
                    CSS = "Portrait { width: 20; height: auto; }"

                    @property
                    def is_headless(self):
                        return False  # The fake native widget never writes graphics.

                    def compose(self):
                        yield portraits.Portrait(backend, id="portrait")

                    def on_portrait_credits_requested(self, event):
                        self.requests.append(event)

                app = CaptionApp()
                app.requests = []
                error = ImportError("Pillow unavailable") if mode == "missing-pillow" else None
                with patch.object(portraits, "load_portrait", return_value=Image.new("L", (16, 16), 90),
                                  side_effect=error):
                    async with app.run_test(size=(80, 24)) as pilot:
                        widget = app.query_one(portraits.Portrait)
                        widget.set_portrait("hinton.png", "", "Photo.*")
                        await pilot.pause()
                        await pilot.pause()
                        caption = widget.query_one(portraits.PortraitCaption)
                        self.assertTrue(widget.display)
                        self.assertTrue(caption.can_focus)
                        self.assertEqual(caption.content.plain, "Photo.*")
                        self.assertEqual(len(widget.query(".portrait-caption")), 1)
                        if mode != "missing-pillow":
                            self.assertIn("Photo.*", widget.content.plain)
                        caption.focus()
                        await pilot.press("enter")
                        self.assertEqual(len(app.requests), 1)
                        self.assertIs(app.requests[0].control, widget)
                        self.assertEqual(app.requests[0].image_name, "hinton.png")
                        lines = caption.render_lines(Region(0, 0, caption.size.width, caption.size.height))
                        x, y = next((strip.text.index("*"), y) for y, strip in enumerate(lines)
                                    if "*" in strip.text)
                        await pilot.click(caption, offset=(x, y))
                        await pilot.pause()
                        self.assertEqual(len(app.requests), 2)
                        self.assertFalse(any(request.preview for request in app.requests))
                        if mode != "missing-pillow":
                            await pilot.click(".portrait-raster" if mode == "native" else ".portrait-unicode")
                            await pilot.pause()
                            self.assertTrue(app.requests.pop().preview)
                        widget.set_portrait("hinton.png", "legacy", "Public domain.")
                        await pilot.pause()
                        caption = widget.query_one(portraits.PortraitCaption)
                        self.assertFalse(caption.can_focus)
                        caption.action_credits()
                        await pilot.pause()
                        self.assertEqual(len(app.requests), 2)

    @unittest.skipUnless(importlib.util.find_spec("textual_image") is not None,
                         "install textual-image to check the native portrait lifecycle")
    async def test_native_portrait_has_height_and_releases_images_when_view_is_hidden(self):
        from PIL import Image
        from textual.containers import VerticalScroll
        from textual.widgets import ContentSwitcher
        from textual_image import _terminal

        previous = getattr(_terminal.probe_terminal, "_result", None)
        _terminal.probe_terminal._result = _terminal.TerminalCapabilities(
            _terminal.CellSize(10, 20), sixel=True, tgp=False)
        if previous is not None:
            self.addCleanup(setattr, _terminal.probe_terminal, "_result", previous)
        else:
            self.addCleanup(delattr, _terminal.probe_terminal, "_result")
        from textual_image.widget import SixelImage

        backend = portraits.PortraitBackend("sixel", "test", widget_class=SixelImage)
        requests = []

        class NativePortraitApp(App):
            CSS = """
            #portrait-panel { width: 32; height: 12; }
            Portrait { width: 100%; height: auto; }
            """

            @property
            def is_headless(self):
                # The driver remains HeadlessDriver: allow only this actual
                # Sixel widget to produce compositor strips, never stdout.
                return False

            def compose(self):
                with ContentSwitcher(initial="portrait-panel", id="switcher"):
                    with VerticalScroll(id="portrait-panel"):
                        yield portraits.Portrait(backend=backend, id="portrait")
                    yield Static("Other view", id="other")

            def on_portrait_credits_requested(self, event):
                requests.append((event.image_name, event.preview))

        app = NativePortraitApp()
        capture = io.StringIO()
        with patch.object(portraits, "load_portrait", return_value=Image.new("L", (32, 32), 119)), \
                patch.object(sys, "__stdout__", capture):
            async with app.run_test(size=(80, 24)) as pilot:
                widget = app.query_one(portraits.Portrait)
                widget.set_portrait("hinton.png", "legacy", "Editorial portrait")
                await pilot.pause()
                self.assertEqual(widget.render_mode, "sixel")
                self.assertGreaterEqual(widget.region.height, 8)
                native = widget.query_one(SixelImage)
                self.assertGreaterEqual(native.region.height, 8)
                self.assertIsNotNone(native.image)
                await pilot.click(native, offset=(2, 2))
                await pilot.pause()
                self.assertEqual(requests, [("hinton.png", True)])
                app.query_one(ContentSwitcher).current = "other"
                await pilot.pause()
                self.assertIsNone(native.image)
                self.assertIsNone(widget._native)
                app.query_one(ContentSwitcher).current = "portrait-panel"
                await pilot.pause(0.05)
                self.assertEqual(widget.render_mode, "sixel")
                self.assertIsNotNone(widget._native)
                self.assertIsNotNone(widget._native.image)
                self.assertGreaterEqual(widget.region.height, 8)
        self.assertEqual(capture.getvalue(), "")

    @unittest.skipUnless(importlib.util.find_spec("textual_image") is not None,
                         "install textual-image to check the native Sixel encoder")
    async def test_native_sixel_widget_encodes_grayscale_pixels_without_terminal_writes(self):
        from PIL import Image
        from textual.geometry import Region
        from textual_image import _terminal

        previous = getattr(_terminal.probe_terminal, "_result", None)
        _terminal.probe_terminal._result = _terminal.TerminalCapabilities(
            _terminal.CellSize(10, 20), sixel=True, tgp=False)
        if previous is not None:
            self.addCleanup(setattr, _terminal.probe_terminal, "_result", previous)
        else:
            self.addCleanup(delattr, _terminal.probe_terminal, "_result")
        from textual_image.widget import SixelImage, SixelOptions

        class SixelApp(App):
            def compose(self):
                widget = SixelImage(Image.new("L", (32, 32), 119),
                                    sixel_options=SixelOptions(colors=32, smooth=None))
                widget.styles.width = 8
                widget.styles.height = 4
                yield widget

        app = SixelApp()
        capture = io.StringIO()
        with patch.object(sys, "__stdout__", capture):
            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                image = app.query_one(SixelImage).children[0]
                strips = image.render_lines(Region(0, 0, 8, 4))
                sequences = "".join(segment.text for strip in strips for segment in strip)
                self.assertIn("\x1bP", sequences)
                # Sixel palette percentages are equal R/G/B for grayscale.
                self.assertIn(";2;47;47;47", sequences)
        self.assertEqual(capture.getvalue(), "")

    async def test_headless_never_emits_native_graphics_and_switching_clears_portrait(self):
        from PIL import Image

        def forbidden_native(*args, **kwargs):
            raise AssertionError("A headless UI must not instantiate a native graphics widget")

        backend = portraits.PortraitBackend("kitty", "test", widget_class=forbidden_native)

        class PortraitApp(App):
            CSS = "Portrait { width: 30; height: auto; }"

            def compose(self):
                yield portraits.Portrait(backend=backend, id="portrait")

        image = Image.new("L", (32, 32), 100)
        app = PortraitApp()
        with patch.object(portraits, "load_portrait", return_value=image) as load:
            async with app.run_test(size=(80, 24)) as pilot:
                widget = app.query_one("#portrait", Static)
                widget.set_portrait("hinton.png", "legacy portrait", "Original editorial illustration")
                await pilot.pause()
                self.assertEqual(widget.render_mode, "unicode")
                self.assertTrue(widget.display)
                self.assertIn("Original editorial illustration", widget.content.plain)
                self.assertNotIn("\x1b", widget.content.plain)
                self.assertEqual(len(widget.children), 2)
                self.assertTrue(widget.children[0].has_class("portrait-unicode"))
                self.assertTrue(widget.children[1].has_class("portrait-caption"))
                previous_native = SimpleNamespace(image=image)
                widget._native = previous_native
                widget.display = False
                widget.on_hide()
                self.assertIsNone(previous_native.image)
                self.assertTrue(widget._suspended)
                widget.display = True
                widget.on_show()
                await pilot.pause()
                self.assertFalse(widget._suspended)
                self.assertEqual(widget.render_mode, "unicode")
                widget.styles.width = 20
                await self.wait_for_portrait_width(pilot, widget, 20)
                self.assertEqual(len(widget.content.plain.splitlines()[0]), 20)
                load.side_effect = OSError("missing asset")
                widget.set_portrait("missing.png", "legacy fallback", "not displayed")
                await pilot.pause()
                self.assertEqual(widget.content.plain, "legacy fallback")
                self.assertEqual(widget.render_mode, "unicode")
                widget.set_portrait("", "", "")
                await pilot.pause()
                self.assertFalse(widget.display)
                self.assertEqual(widget.content.plain, "")

    async def test_unicode_has_visible_measured_height_in_fixed_scroll_panel(self):
        from PIL import Image
        from textual.containers import VerticalScroll

        class PanelApp(App):
            CSS = """
            #portrait-panel { width: 32; height: 12; }
            Portrait { width: 100%; height: auto; }
            """

            def compose(self):
                with VerticalScroll(id="portrait-panel"):
                    yield portraits.Portrait(id="portrait")

        app = PanelApp()
        with patch.object(portraits, "load_portrait", return_value=Image.new("L", (32, 32), 90)):
            async with app.run_test(size=(80, 24)) as pilot:
                widget = app.query_one(portraits.Portrait)
                widget.set_portrait("hinton.png", "legacy", "Editorial portrait")
                await pilot.pause()
                panel = app.query_one("#portrait-panel", VerticalScroll)
                fallback = widget.query_one(".portrait-unicode", Static)
                self.assertGreaterEqual(widget.region.height, 8)
                self.assertGreaterEqual(fallback.region.height, 8)
                self.assertGreater(widget.region.intersection(panel.content_region).height, 0)
                visible = "".join(strip.text for strip in fallback.render_lines(
                    fallback.region.intersection(panel.content_region).translate((-fallback.region.x, -fallback.region.y))))
                self.assertTrue(any(glyph in visible for glyph in "▀█▓▒░"))
                panel.styles.width = 16
                await self.wait_for_portrait_width(pilot, widget, 16)
                self.assertGreaterEqual(widget.region.height, 4)
                self.assertEqual(len(widget.content.plain.splitlines()[0]), widget.content_size.width)
                self.assertEqual(fallback.content.plain, widget.content.plain.partition("\n\n")[0])


if __name__ == "__main__":
    unittest.main()
