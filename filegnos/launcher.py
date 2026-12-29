"""Run the terminal atlas with a local service scoped to this session."""

from contextlib import contextmanager
import signal
import sqlite3
import sys
import threading

from filegnos_client import ClientError
from filegnos_tui.__main__ import main as tui_main

from .cli import _safe
from .core import Index
from .ipc import IndexServer
from .state import socket_path


@contextmanager
def local_service(client):
    try:
        socket_path()
    except FileNotFoundError:
        # Only a missing endpoint permits startup. Never replace a refused,
        # busy or unsafe socket, or assume a slow service is dead.
        pass
    else:
        if client.capabilities().get("api_version") != 1:
            raise ClientError("This client requires Filegnos API v1")
        yield
        return

    # Initialize the schema as for 'serve', without polling or enrichment.
    with Index() as writer, Index(writer.path, read_only=True) as reader, IndexServer(reader) as server:
        stop = threading.Event()
        thread = threading.Thread(target=server.serve_forever, args=(stop,), name="filegnos-service")
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()


def _terminate(signum, frame):
    # Unwind the server context on terminal hangup and normal process termination.
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    signal.signal(signal.SIGHUP, _terminate)
    signal.signal(signal.SIGTERM, _terminate)
    try:
        sys.exit(tui_main(service=local_service))
    except KeyboardInterrupt:
        sys.exit(130)
    except (ClientError, OSError, ValueError, sqlite3.Error) as exc:
        sys.exit(f"filegnos: {_safe(exc)}")
