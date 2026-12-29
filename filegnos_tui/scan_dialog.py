"""Confirm a directory and scan options before starting a local job."""

import asyncio
from dataclasses import dataclass
import os
from pathlib import Path
import stat

from textual import on
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Static

from .presentation import clean


@dataclass(frozen=True)
class ScanRequest:
    path: str
    recursive: bool
    enrich: bool


class ScanDialog(ModalScreen[ScanRequest | None]):
    BINDINGS = [("escape", "dismiss", "Cancel")]
    AUTO_FOCUS = "#scan-path"
    DEFAULT_CSS = """
    ScanDialog { align: center middle; background: #000000 65%; }
    #scan-box {
        width: 72; max-width: 94%; height: auto; padding: 1 2;
        background: #101a36; border: double #61c2c2;
        border-title-color: #ffe28a; border-title-style: bold;
    }
    #scan-box .scan-label { height: 1; color: #ffe28a; text-style: bold; }
    #scan-box Checkbox {
        height: 1; border: none; padding: 0; background: #101a36;
    }
    #scan-box Checkbox:focus { border: none; }
    #scan-box Checkbox:focus > .toggle--label { background: #ffe28a; color: #08142b; }
    #scan-box Checkbox > .toggle--button { background: #294c69; color: #294c69; }
    #scan-box Checkbox.-on > .toggle--button { color: #91e0d3; }
    #scan-recursive, #scan-destination, #scan-buttons { margin-top: 1; }
    #scan-hint { height: auto; padding-left: 4; color: #aac3d4; }
    #scan-database { height: auto; max-height: 3; color: #91e0d3; }
    #scan-error { height: auto; max-height: 2; color: #ffad95; }
    #scan-buttons { height: 1; align-horizontal: center; }
    #scan-buttons Button { width: 18; }
    #scan-start { margin-right: 2; }
    """

    def __init__(self, path: str, database: str):
        super().__init__()
        self.initial_path = path if clean(path) == path else ""
        self.database = database

    def compose(self):
        with Vertical(id="scan-box") as box:
            box.border_title = "Scan directory"
            yield Static("Directory", classes="scan-label")
            yield Input(self.initial_path, placeholder="Enter a local directory", id="scan-path",
                        restrict=r"[^\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]*")
            yield Static("", id="scan-error", markup=False)
            yield Checkbox("Include subdirectories", value=True, id="scan-recursive")
            yield Checkbox("Semantic enrichment", value=True, id="scan-enrich")
            yield Static("Reads up to 100 pending files across the index.", id="scan-hint")
            yield Static("Destination index", classes="scan-label", id="scan-destination")
            yield Static(clean(self.database), id="scan-database", markup=False)
            with Horizontal(id="scan-buttons"):
                yield Button("Scan · Enter", id="scan-start")
                yield Button("Cancel · Esc", id="scan-cancel")

    @on(Button.Pressed, "#scan-cancel")
    def cancel_scan(self):
        self.dismiss(None)

    @on(Input.Changed, "#scan-path")
    def clear_error(self):
        self.query_one("#scan-error", Static).update("")

    @on(Input.Submitted, "#scan-path")
    @on(Button.Pressed, "#scan-start")
    async def submit_scan(self, event):
        event.stop()
        field = self.query_one("#scan-path", Input)
        try:
            if not field.value.strip():
                raise ValueError("Enter the directory to scan.")
            if clean(field.value) != field.value:
                raise ValueError("Remove control characters from the path.")
            path = os.path.abspath(Path(field.value).expanduser())
            info = await asyncio.to_thread(os.lstat, path)
            if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("Choose an existing directory. Files and links cannot be scan roots.")
        except (OSError, RuntimeError, ValueError) as exc:
            message = exc.strerror if isinstance(exc, OSError) and exc.strerror else str(exc)
            self.query_one("#scan-error", Static).update(clean(message))
            field.focus()
            return
        self.dismiss(ScanRequest(path, self.query_one("#scan-recursive", Checkbox).value,
                                 self.query_one("#scan-enrich", Checkbox).value))
