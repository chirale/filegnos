"""Run the terminal atlas with a local service scoped to this session."""

from contextlib import ExitStack, contextmanager
import signal
import sqlite3
import sys
import threading
import time

from filegnos_client import ClientError, ConnectionError
from filegnos_tui.__main__ import main as tui_main

from .cli import _safe
from .core import Index
from .ipc import IndexServer, ServiceBusyError


def _wait_for_service(client):
    # A simultaneous owner can still be between lock, bind, chmod and listen.
    # Retry only startup transitions, never bypass the client's access checks.
    deadline = time.monotonic() + min(client.timeout, 2)
    while True:
        try:
            caps = client.capabilities()
        except ConnectionError as exc:
            if (not isinstance(exc.__cause__, (FileNotFoundError, ConnectionRefusedError, PermissionError))
                    or time.monotonic() >= deadline):
                raise
            time.sleep(0.05)
        else:
            if caps.get("api_version") != 1:
                raise ClientError("This client requires Filegnos API v1")
            return


@contextmanager
def local_service(client):
    with ExitStack() as stack:
        # Claim the endpoint before initializing SQLite. Two simultaneous
        # launchers must not both try to create the first checkpoint.
        try:
            server = stack.enter_context(IndexServer(None))
        except ServiceBusyError:
            _wait_for_service(client)
            yield
            return
        writer = stack.enter_context(Index())
        server.index = stack.enter_context(Index(writer.path, read_only=True))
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
