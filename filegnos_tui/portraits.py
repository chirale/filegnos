"""Local portrait display with opt-in, bounded terminal capability probing.

Importing this module never touches the terminal. The CLI calls
``prepare_portraits`` before Textual starts its input thread; callers embedding
the app can omit it and get a Unicode representation of the same PNGs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import import_module
from importlib.resources import files
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any

from rich.style import Style
from rich.text import Text
from textual import events
from textual.binding import Binding
from textual.message import Message
from textual.widgets import Static

from .presentation import clean


PROBE_TIMEOUT = 0.6
MAX_REPLY = 4096
MAX_PNG_BYTES = 8 * 1024 * 1024
MAX_PNG_PIXELS = 4 * 1024 * 1024
MAX_IMAGE_COLUMNS = 140
MACOS_PREVIEW = sys.platform == "darwin"
# Terminal.app supports xterm's indexed grayscale ramp without 24-bit RGB.
_INDEXED_GRAY = tuple(f"color({i})" for i in range(232, 256))
_RGB_GRAY = tuple(f"rgb({v},{v},{v})" for v in range(0, 256, 17))
_IMAGE_NAME = re.compile(r"(?:content/portraits/)?([a-z0-9][a-z0-9_-]*\.png)\Z")
_DA = re.compile(r"\x1b\[\?([0-9;]*)c")
_CELL = re.compile(r"\x1b\[6;(\d+);(\d+)t")
_TGP = re.compile(r"\x1b_G([^\x1b]*)\x1b\\")


@dataclass(frozen=True)
class PortraitBackend:
    """A selection made before the UI starts; safe Unicode is the default."""

    mode: str = "unicode"
    reason: str = "Unicode display; no terminal graphics query was requested"
    cell_width: int = 10
    cell_height: int = 20
    widget_class: Any = field(default=None, repr=False, compare=False)


def _interactive_streams() -> bool:
    """Do not query a pipe, pytest capture stream, closed stream or notebook."""
    streams = (sys.stdin, sys.stdout, sys.__stdin__, sys.__stdout__)
    try:
        return (all(stream is not None and stream.isatty() for stream in streams)
                and sys.stdin.fileno() == sys.__stdin__.fileno()
                and sys.stdout.fileno() == sys.__stdout__.fileno())
    except (AttributeError, OSError, ValueError):
        return False


def _apple_terminal() -> bool:
    return os.environ.get("TERM_PROGRAM") == "Apple_Terminal" and not os.environ.get("TMUX")


def _probe(terminal):
    """Probe with one overall deadline and a response-byte budget.

    textual-image 0.14's default probe timeout is per character. Keeping the
    bounded exchange here avoids an indefinitely extended startup if the input
    stream keeps producing unrelated characters. Its platform adapter restores
    the terminal's previous input mode in a finally block.
    """
    width, height = 10, 20
    try:
        rows, columns, pixel_width, pixel_height = terminal.get_tiocgwinsz()
        if rows > 0 and columns > 0 and pixel_width > 0 and pixel_height > 0:
            width, height = pixel_width // columns, pixel_height // rows
    except OSError:
        pass
    response = ""
    deadline = time.monotonic() + PROBE_TIMEOUT
    stdin = sys.__stdin__.buffer.fileno()
    with terminal.capture_mode():
        # A harmless one-pixel capability query, not an uploaded portrait.
        query = "\x1b_Gi=42751,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\"
        sys.__stdout__.write(terminal.prepare_terminal_sequence(query) + "\x1b[16t\x1b[c")
        sys.__stdout__.flush()
        while not _DA.search(response) and len(response) < MAX_REPLY:
            # Adding a fractional timeout to a large monotonic clock can
            # round up by an ULP; never pass more than the declared budget.
            remaining = min(PROBE_TIMEOUT, deadline - time.monotonic())
            if remaining <= 0:
                break
            try:
                chunk = terminal.read(stdin, 1, remaining)
            except TimeoutError:
                break
            if not chunk:
                break
            response += chunk
    da = _DA.search(response)
    sixel = bool(da and "4" in da[1].split(";"))
    tgp = any("i=42751" in match[1].split(";")[0].split(",")
              and match[1].rsplit(";", 1)[-1] == "OK" for match in _TGP.finditer(response))
    cell = _CELL.search(response)
    if cell:
        parsed_height, parsed_width = int(cell[1]), int(cell[2])
        if 1 <= parsed_width <= 512 and 1 <= parsed_height <= 512:
            width, height = parsed_width, parsed_height
    width, height = max(1, min(512, width)), max(1, min(512, height))
    return terminal.TerminalCapabilities(terminal.CellSize(width, height), sixel=sixel, tgp=tgp)


def _widget_class(mode):
    # Import only after populating the terminal cache: both renderable and
    # widget package initializers otherwise issue their own terminal query.
    widgets = import_module("textual_image.widget")
    if mode == "sixel":
        return widgets.SixelImage
    tgp = import_module("textual_image.renderable.tgp")

    class ReleasingTGP(tgp.Image):
        def cleanup(self):
            if self.terminal_image_id is not None:
                # textual-image 0.14.4 uses a=d,I=id, which neither selects
                # this uploaded image ID nor frees its data. Target that ID
                # with the uppercase deletion selector, including on redraw.
                # https://sw.kovidgoyal.net/kitty/graphics-protocol/#deleting-images
                tgp._send_tgp_message(a="d", d="I", i=self.terminal_image_id, q=2)
                self.terminal_image_id = None

    class KittyImage(widgets.TGPImage, Renderable=ReleasingTGP):
        pass

    return KittyImage


def prepare_portraits(mode: str = "auto") -> PortraitBackend:
    """Select PNG rendering before ``App.run``; never probe for Unicode mode.

    ``auto`` prefers Sixel when advertised, then Kitty graphics. Explicit
    ``sixel`` / ``kitty`` overrides the reported graphics capability, but still
    requires an interactive terminal. Failed probes or unavailable optional
    dependencies degrade to Unicode without preventing the TUI from starting.
    The tested native renderer requires Python 3.12+; Python 3.11 keeps the
    same local PNG assets and displays them through Pillow-derived Unicode.
    """
    if mode not in {"auto", "unicode", "sixel", "kitty"}:
        raise ValueError("images must be auto, unicode, sixel or kitty")
    if mode == "unicode":
        return PortraitBackend(reason="Unicode display selected")
    if not _interactive_streams():
        return PortraitBackend(reason="Unicode display: terminal input/output is redirected or unavailable")
    if mode == "auto" and os.environ.get("TERM", "").lower() == "dumb":
        return PortraitBackend(reason="Unicode display: terminal declares TERM=dumb")
    if mode == "auto" and _apple_terminal():
        # Terminal.app cannot interpret Kitty or Sixel. Probing can leave
        # literal fragments of their escape sequences in the input buffer.
        reason = "Apple Terminal uses high-contrast Unicode."
        if MACOS_PREVIEW:
            reason += " For full resolution choose Image → Open PNG in Preview."
        return PortraitBackend(reason=reason)
    try:
        terminal = import_module("textual_image._terminal")
        capabilities = _probe(terminal)
        # Pin the tested 0.14 cache contract. No graphics query may run later
        # while Textual owns stdin (including when a portrait is first opened).
        terminal.probe_terminal._result = capabilities
        selected = mode
        if mode == "auto":
            selected = "sixel" if capabilities.sixel else "kitty" if capabilities.tgp else "unicode"
            if (selected == "kitty" and
                    os.environ.get("TERM_PROGRAM", "").casefold() in {"warpterminal", "warp"}):
                selected = "unicode"  # Warp reports TGP but lacks the required Unicode placeholders.
        if selected == "unicode":
            return PortraitBackend(reason="Unicode display: no supported image protocol reported",
                                   cell_width=capabilities.cell_size.width,
                                   cell_height=capabilities.cell_size.height)
        native = _widget_class(selected)
        reason = (f"PNG via {selected}: terminal capability detected" if mode == "auto"
                  else f"PNG via {selected}: explicit --images override")
        return PortraitBackend(selected, reason, capabilities.cell_size.width,
                               capabilities.cell_size.height, native)
    except Exception:
        # Optional display support must never stop browsing the index. This
        # also covers platform console-adapter exceptions, not just OSError.
        return PortraitBackend(reason="Unicode display: graphics detection or renderer unavailable")


def _portrait_resource(image_name: str):
    match = _IMAGE_NAME.fullmatch(image_name)
    if not match:
        raise ValueError("Portrait must be a PNG in the bundled portraits directory")
    return files("filegnos_tui").joinpath("content", "portraits", match[1])


def load_portrait(image_name: str):
    """Decode one bounded PNG from the package, never an arbitrary local path."""
    resource = _portrait_resource(image_name)
    with resource.open("rb") as stream:
        data = stream.read(MAX_PNG_BYTES + 1)
    if len(data) > MAX_PNG_BYTES or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Portrait is not a bounded PNG")
    from PIL import Image

    with Image.open(io.BytesIO(data)) as original:
        if original.format != "PNG" or original.width * original.height > MAX_PNG_PIXELS:
            raise ValueError("Portrait dimensions exceed the display limit")
        original.load()
        # The source stays untouched. This also keeps any accidentally colored
        # packaged illustration monochrome when it is displayed.
        return original.convert("L")


def open_in_preview(image_name: str) -> None:
    """Open only a validated, locally installed portrait after explicit activation."""
    if not MACOS_PREVIEW:
        raise OSError("Preview is only available on macOS")
    path = _portrait_resource(image_name)
    if (not isinstance(path, Path) or not path.is_file()
            or any(item.is_symlink() for item in (path, path.parent, path.parent.parent))):
        raise ValueError("Expected a bundled PNG file")
    # Keep the byte, pixel and format limits even on a failed inline decode.
    load_portrait(image_name).close()
    subprocess.run(["/usr/bin/open", "-b", "com.apple.Preview", str(path.absolute())],
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=True)


def unicode_portrait(image, columns: int = 30, *, monochrome: bool = False,
                     apple_terminal: bool = False) -> Text:
    """Render the PNG as grayscale half cells, or shaded glyphs without color."""
    from PIL import Image

    columns = max(1, min(MAX_IMAGE_COLUMNS, columns))
    sample_height = max(2, min(256, round(columns * image.height / image.width)))
    if sample_height % 2:
        sample_height += 1
    sampled = image.resize((columns, sample_height // 2 if monochrome else sample_height), Image.Resampling.BOX)
    if apple_terminal:
        from PIL import ImageOps
        # Restore contrast lost when averaging a dithered PNG into a small panel.
        sampled = ImageOps.autocontrast(sampled, cutoff=1)
    if monochrome:
        ramp = "█▓▒░ "
        lines = ["".join(ramp[min(4, sampled.getpixel((x, y)) * 5 // 256)] for x in range(columns))
                 for y in range(sampled.height)]
        return Text("\n".join(lines), style="#161616 on #f0eee6", no_wrap=True)
    result = Text(no_wrap=True)
    styles = {}
    palette = _INDEXED_GRAY if apple_terminal else _RGB_GRAY
    levels = len(palette) - 1
    for y in range(0, sample_height, 2):
        if y:
            result.append("\n")
        for x in range(columns):
            top = round(sampled.getpixel((x, y)) * levels / 255)
            bottom = round(sampled.getpixel((x, y + 1)) * levels / 255)
            key = top, bottom
            if key not in styles:
                styles[key] = Style(color=palette[top], bgcolor=palette[bottom])
            result.append("▀", styles[key])
    return result


class PortraitCaption(Static, can_focus=True):
    """A local credit marker, operable by mouse or keyboard."""

    BINDINGS = [Binding("enter", "credits", "Image credits", show=False)]

    def __init__(self, portrait: Portrait):
        text = Text(portrait.caption)
        self._portrait = portrait
        has_credits = portrait.caption.endswith("*")
        if has_credits:
            text.stylize(Style(bold=True, underline=True, meta={"@click": "credits"}), len(text) - 1)
        super().__init__(text, markup=False, classes="portrait-caption")
        self.can_focus = has_credits
        self.tooltip = "Read image credits (Enter)" if has_credits else None

    def action_credits(self):
        if self.can_focus:
            self.post_message(Portrait.CreditsRequested(self._portrait))


class Portrait(Static):
    """A PNG portrait with deterministic Unicode and legacy-text fallbacks.

    ``Static`` compatibility preserves the encyclopedia's current DOM contract.
    Native image widgets are never constructed by Textual's headless driver.
    """

    DEFAULT_CSS = """
    Portrait { height: auto; layout: vertical; }
    Portrait > .portrait-unicode { width: 100%; height: auto; }
    Portrait > .portrait-raster { width: 100%; height: auto; }
    Portrait > .portrait-caption { height: auto; color: #333333; text-align: center; }
    """

    class CreditsRequested(Message):
        """Open the displayed image's record, optionally on the enlarged view."""

        def __init__(self, portrait: Portrait, *, preview: bool = False):
            super().__init__()
            self.portrait = portrait
            self.image_name = portrait.image_name
            self.preview = preview

        @property
        def control(self) -> Portrait:
            return self.portrait

    def __init__(self, backend: PortraitBackend | None = None, **kwargs):
        super().__init__("", markup=False, **kwargs)
        self.backend = backend or PortraitBackend()
        self.render_mode = "unicode"
        self.image_name = ""
        self.caption = ""
        self._legacy = ""
        self._image = None
        self._native = None
        self._unicode = None
        self._failed = False
        self._suspended = False
        self._columns = 30

    def set_portrait(self, image_name: str | None, fallback_text: str = "", caption: str = ""):
        self._dispose_native()
        self.image_name = image_name or ""
        self._legacy = fallback_text
        self.caption = clean(caption)
        self._failed = False
        self._image = None
        self.render_mode = "unicode"
        if image_name:
            try:
                self._image = load_portrait(image_name)
            except Exception:
                # Pillow's decompression-bomb and plugin exceptions are not
                # all OSError subclasses. A bad optional asset stays local.
                self._failed = True
        self.update(self._unicode_content())
        self.display = bool(self._image is not None or fallback_text or self.caption)
        self.tooltip = self.caption or "Grayscale portrait"
        self.refresh(recompose=True)

    def _unicode_content(self, *, include_caption=True):
        if self._image is None:
            return Text(self._legacy)
        apple = _apple_terminal()
        term = os.environ.get("TERM", "")
        monochrome = "NO_COLOR" in os.environ or term == "dumb" or (apple and "256color" not in term)
        result = unicode_portrait(self._image, self._columns, monochrome=monochrome, apple_terminal=apple)
        if self.caption and include_caption:
            result.append("\n\n" + self.caption, style="#333333 on #f0eee6")
            result.no_wrap = False
        return result

    def _fallback_widget(self, _error):
        self.render_mode = "unicode"
        self._failed = True
        return Static(self._unicode_content(include_caption=False), markup=False)

    def compose(self):
        self._native = None
        self._unicode = None
        if (self._image is not None and not self._failed and not self._suspended
                and self.backend.widget_class is not None
                and self.backend.mode in {"sixel", "kitty"} and not self.app.is_headless):
            try:
                options = {}
                if self.backend.mode == "sixel":
                    from textual_image.widget import SixelOptions
                    options["sixel_options"] = SixelOptions(colors=32, smooth=None)
                self._native = self.backend.widget_class(self._image, classes="portrait-raster",
                                                        on_error=self._fallback_widget, **options)
                # The dependency's auto-height calculation consults its last
                # content width, which is zero for a fresh child after a tab
                # is shown. Give the raster a measured cell height up front.
                self._native.styles.height = self._raster_height()
                if self._failed:
                    self._native = None
                else:
                    self.render_mode = self.backend.mode
            except Exception:
                self._failed = True
                self.render_mode = "unicode"
            else:
                if self._native is not None:
                    yield self._native
        else:
            self.render_mode = "unicode"
        if self._native is None:
            # A layout container's auto height is measured from its children.
            # Keeping fallback text solely in Static.render collapses to zero
            # inside a scrolling portrait panel, despite nonempty .content.
            self._unicode = Static(self._body_content(self.content), markup=False, classes="portrait-unicode")
            yield self._unicode
        if self.caption:
            yield PortraitCaption(self)

    def _body_content(self, content):
        # Keep the existing Static.content API (including its caption), while
        # showing that caption once in a shared, independently focusable child.
        suffix = "\n\n" + self.caption
        if self.caption and isinstance(content, Text) and content.plain.endswith(suffix):
            return content[:-len(suffix)]
        return content

    def update(self, content=""):
        super().update(content)
        fallback = getattr(self, "_unicode", None)
        if fallback is not None:
            fallback.update(self._body_content(content))

    def render(self):
        return ""

    def on_click(self, event: events.Click) -> None:
        if event.button != 1 or self._image is None or event.widget is None:
            return
        # Sixel can deliver clicks from a child of the raster widget. The
        # caption is its sibling and handles its own credit marker.
        image = self._native or self._unicode
        if image is not None and image in event.widget.ancestors_with_self:
            event.stop()
            self.post_message(self.CreditsRequested(self, preview=True))

    def on_resize(self, event):
        columns = max(1, min(MAX_IMAGE_COLUMNS, self.content_size.width))
        if columns != self._columns:
            self._columns = columns
            if self._image is not None:
                self.update(self._unicode_content())
                if self._native is not None:
                    self._native.styles.height = self._raster_height()

    def _raster_height(self):
        ratio = self._image.height / self._image.width if self._image is not None else 1
        return max(1, min(128, round(self._columns * self.backend.cell_width
                                    / self.backend.cell_height * ratio)))

    def _dispose_native(self):
        if self._native is not None:
            try:
                # The dependency's setter releases Kitty image IDs. It must
                # happen before removing a widget or replacing an article.
                self._native.image = None
            except Exception:
                pass
            self._native = None

    def on_unmount(self):
        self._dispose_native()

    def on_hide(self):
        # A ContentSwitcher hide does not unmount its children. Release Kitty
        # image IDs here as well, so switching tabs cannot leave raster data
        # behind in the terminal or accumulate it across article changes.
        # Recomposition can briefly give an auto-sized container no geometry.
        # That Hide is not a view change; disposing then would recursively
        # trigger another recomposition every time the portrait is measured.
        if self.display and all(getattr(parent, "display", True) for parent in self.ancestors):
            return
        self._suspended = self._suspended or self._native is not None
        self._dispose_native()

    def on_show(self):
        if self._suspended:
            self._suspended = False
            self.refresh(recompose=True)
