"""A user-confirmed local scan. Socket requests remain read-only."""

from dataclasses import dataclass, field
import os
import sqlite3
import threading

from filegnos_client import Client, ClientError
from .presentation import clean
from .scan_dialog import ScanRequest


def scan_database(client: Client, capabilities: dict) -> str | None:
    """Never use a custom socket's response to choose a local write target."""
    path = capabilities.get("database")
    if (getattr(client, "uses_default_socket", False) and capabilities.get("api_version") == 1
            and isinstance(path, str) and os.path.isabs(path) and clean(path) == path):
        return path
    return None


class ScanCancelled(Exception):
    pass


@dataclass
class ScanJob:
    request: ScanRequest
    database: str
    stop: threading.Event = field(default_factory=threading.Event)
    progress: str = "Preparing scan…"
    result: dict | None = None

    def _check_stop(self):
        if self.stop.is_set():
            raise ScanCancelled()

    def _scan_progress(self, counts):
        self._check_stop()
        self.progress = (f"Scanning · {counts['directories']:,} directories"
                         f" · {counts['enumerated']:,} entries")

    def _enrich_progress(self, count):
        self._check_stop()
        self.progress = f"Index saved · Enriching · {count} files checked"

    def run(self, client: Client):
        # Only the worker opens a writer, and only after explicit confirmation.
        from filegnos import Index

        if scan_database(client, client.capabilities()) != self.database:
            raise ClientError("The service changed. Reconnect with F8 before scanning.")
        self._check_stop()
        with Index(self.database, existing=True) as index:
            # Also interrupt long queries, e.g. when computing aggregate sizes.
            index.db.set_progress_handler(self.stop.is_set, 2000)
            try:
                self.result = index.scan(self.request.path, recursive=self.request.recursive,
                                         progress=self._scan_progress)
                if self.request.enrich:
                    self._enrich_progress(0)
                    self.result["enrichment"] = index.enrich(limit=100, progress=self._enrich_progress)
            except sqlite3.OperationalError as exc:
                if self.stop.is_set() and getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_INTERRUPT:
                    raise ScanCancelled() from exc
                raise
