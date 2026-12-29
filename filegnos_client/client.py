"""Bounded JSON-RPC transport, usable without the Filegnos server package."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import selectors
import socket
import stat
import time
from typing import Any, Iterator
import uuid

MAX_FRAME = 65_536
MAX_PAGE = 200


class ClientError(Exception):
    """Base class for errors that a client interface can report to its user."""


class ConnectionError(ClientError):
    """The endpoint is unavailable, unsafe, or did not respond in time."""


class ProtocolError(ClientError):
    """A request or response does not satisfy the bounded wire protocol."""


class RemoteError(ClientError):
    """A valid JSON-RPC error returned by the server."""

    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.data = data


def _private_directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise OSError(f"Expected a directory without links or reparse points: {path}")
    if os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise PermissionError(f"Expected a private directory owned by you: {path}")


def _check_endpoint(path: Path, default: bool) -> None:
    # Read-only checks: a disconnected client must not create application state.
    if default:
        home = path.parent.parent.parent
        if os.name == "posix":
            info = home.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise PermissionError(f"Expected a home writable only by you: {home}")
        _private_directory(path.parent.parent)
    _private_directory(path.parent)
    info = path.lstat()
    # Windows AF_UNIX endpoints are reparse points themselves, with the
    # dedicated IO_REPARSE_TAG_AF_UNIX tag. They are not path redirections.
    reparse = getattr(info, "st_file_attributes", 0) & 0x400
    unix_tag = getattr(info, "st_reparse_tag", 0) == 0x80000023
    if stat.S_ISLNK(info.st_mode) or (reparse and not unix_tag):
        raise PermissionError(f"Refusing a linked socket endpoint: {path}")
    if os.name == "posix" and (not stat.S_ISSOCK(info.st_mode)
                              or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise PermissionError(f"Expected a private Unix socket owned by you: {path}")


def _connect(sock: socket.socket, path: Path) -> None:
    if os.name != "nt" or hasattr(socket, "AF_UNIX"):
        sock.connect(str(path))
        return
    # Windows 10 1803+ supports AF_UNIX. Some CPython builds omit the
    # sockaddr_un conversion; use Winsock for just that operation.
    import ctypes

    encoded = os.fsencode(path)
    if b"\0" in encoded or len(encoded) >= 108:
        raise OSError("Unix socket path must be shorter than 108 encoded bytes")

    class SockaddrUnix(ctypes.Structure):
        _fields_ = [("family", ctypes.c_ushort), ("path", ctypes.c_char * 108)]

    address = SockaddrUnix(1, encoded)
    winsock = ctypes.WinDLL("ws2_32", use_last_error=True)
    winsock.connect.argtypes = [ctypes.c_size_t, ctypes.c_void_p, ctypes.c_int]
    winsock.connect.restype = ctypes.c_int
    if winsock.connect(sock.fileno(), ctypes.byref(address), ctypes.sizeof(address)) == 0:
        return
    winsock.WSAGetLastError.restype = ctypes.c_int
    error = winsock.WSAGetLastError()
    if error in (10035, 10036, 10037):
        with selectors.DefaultSelector() as selector:
            selector.register(sock, selectors.EVENT_WRITE)
            if not selector.select(sock.gettimeout()):
                raise TimeoutError("Unix socket connection timed out")
        error = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if error == 0:
            return
    raise OSError(error, f"Winsock connect failed ({error})", str(path))


def _remaining(sock: socket.socket, deadline: float) -> None:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Request deadline exceeded")
    sock.settimeout(remaining)


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def _float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("JSON number exceeds finite range")
    return number


def _decode(raw: bytes, request_id: str) -> Any:
    try:
        response = json.loads(raw.decode("utf-8"), object_pairs_hook=_object,
                              parse_constant=_constant, parse_float=_float)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ProtocolError("Server returned invalid JSON") from exc
    if (not isinstance(response, dict) or response.get("jsonrpc") != "2.0"
            or response.get("id") != request_id
            or ("result" in response) == ("error" in response)):
        raise ProtocolError("Invalid JSON-RPC response envelope or mismatched request id")
    if "error" in response:
        error = response["error"]
        if (not isinstance(error, dict) or type(error.get("code")) is not int
                or not isinstance(error.get("message"), str)):
            raise ProtocolError("Invalid JSON-RPC error object")
        raise RemoteError(error["code"], error["message"], error.get("data"))
    return response["result"]


class Client:
    """Read a Filegnos server over a private Unix stream socket.

    ``socket_path`` defaults to ``~/.filegnos/run/index.sock``. A custom
    endpoint must also be in a private directory on POSIX. ``timeout`` is
    a deadline for the complete connect/send/receive operation, in seconds.
    Calls share no connection and can be made from different worker threads.
    The client never starts a server or changes files or permissions.
    """

    def __init__(self, socket_path: str | Path | None = None, timeout: float = 3.0):
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise ValueError("timeout must be a positive finite number")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive finite number")
        self._default_path = socket_path is None
        self.socket_path = (Path.home() / ".filegnos" / "run" / "index.sock"
                            if socket_path is None else Path(socket_path).expanduser().absolute())
        if "\0" in str(self.socket_path):
            raise ValueError("socket_path cannot contain NUL")
        self.timeout = float(timeout)

    @property
    def uses_default_socket(self) -> bool:
        """Whether this client uses the private, per-user service endpoint."""
        return self._default_path

    def call(self, method: str, **params: Any) -> Any:
        """Call an API method and return its result; raise ``ClientError`` on failure."""
        if not isinstance(method, str) or not method or "\0" in method:
            raise ValueError("method must be a nonempty string without NUL")
        request_id = uuid.uuid4().hex
        try:
            raw = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method,
                              "params": params}, ensure_ascii=True, allow_nan=False,
                             separators=(",", ":")).encode("utf-8") + b"\n"
        except (TypeError, ValueError, RecursionError) as exc:
            raise ProtocolError("Request parameters must be valid JSON") from exc
        if len(raw) > MAX_FRAME:
            raise ProtocolError(f"Request exceeds {MAX_FRAME} bytes")
        deadline = time.monotonic() + self.timeout
        try:
            _check_endpoint(self.socket_path, self._default_path)
            family = getattr(socket, "AF_UNIX", 1 if os.name == "nt" else None)
            if family is None:
                raise OSError("Unix domain sockets are unavailable")
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                _remaining(sock, deadline)
                _connect(sock, self.socket_path)
                _remaining(sock, deadline)
                sock.sendall(raw)
                received = bytearray()
                while True:
                    _remaining(sock, deadline)
                    chunk = sock.recv(min(8192, MAX_FRAME + 1 - len(received)))
                    if not chunk:
                        raise ProtocolError("Server closed before the response newline")
                    received.extend(chunk)
                    if len(received) > MAX_FRAME:
                        raise ProtocolError(f"Response exceeds {MAX_FRAME} bytes")
                    if b"\n" in chunk:
                        frame, _, trailing = received.partition(b"\n")
                        if trailing:
                            raise ProtocolError("Server returned data after the response frame")
                        return _decode(frame, request_id)
        except FileNotFoundError as exc:
            hint = "Start 'python -m filegnos serve'" if self._default_path else "Check the socket path"
            raise ConnectionError(f"Socket missing. {hint}. Cannot query {self.socket_path}") from exc
        except ConnectionRefusedError as exc:
            hint = "Check the service at this socket"
            if self._default_path and os.name == "posix":
                hint = "Start './filegnos.sh' or 'python -m filegnos serve' to recover a stale socket"
            raise ConnectionError(f"Connection refused. {hint}. Cannot query {self.socket_path}") from exc
        except TimeoutError as exc:
            raise ConnectionError(f"{method} timed out after {self.timeout:g}s. "
                                  f"Cannot query {self.socket_path}") from exc
        except OSError as exc:
            raise ConnectionError(f"Cannot query {self.socket_path}: {exc}") from exc

    def capabilities(self) -> dict:
        """Return the server's advertised version, methods, metrics and limits."""
        result = self.call("capabilities")
        if not isinstance(result, dict):
            raise ProtocolError("capabilities must return an object")
        return result

    def status(self) -> dict:
        """Return the saved inventory's coverage and enrichment status."""
        result = self.call("status")
        if not isinstance(result, dict):
            raise ProtocolError("status must return an object")
        return result

    def iter_items(self, method: str, *, page_size: int = 100, **params: Any) -> Iterator[dict]:
        """Iterate a list-returning RPC with bounded offset pagination.

        Use for ``children``, ``search`` (without summary), ``engines`` or
        ``relations``. ``usage`` has multiple independently paginated arrays
        and should be queried explicitly. Large responses are retried at the
        same offset with a smaller page. Pagination is not a pinned snapshot.
        """
        if type(page_size) is not int or not 1 <= page_size <= MAX_PAGE:
            raise ValueError("page_size must be an integer in 1..200")
        if "limit" in params:
            raise ValueError("Use page_size instead of limit")
        offset = params.pop("offset", 0)
        if type(offset) is not int or not 0 <= offset <= 1_000_000_000:
            raise ValueError("offset must be an integer in 0..1000000000")
        while True:
            try:
                page = self.call(method, limit=page_size, offset=offset, **params)
            except RemoteError as exc:
                if exc.code != -32001 or page_size == 1:
                    raise
                page_size = max(1, page_size // 2)
                continue
            if not isinstance(page, list) or any(not isinstance(row, dict) for row in page):
                raise ProtocolError("Paginated method must return a list of objects")
            if len(page) > page_size:
                raise ProtocolError("Server exceeded the requested page size")
            yield from page
            if len(page) < page_size:
                return
            offset += len(page)
            if offset > 1_000_000_000:
                raise ProtocolError("Pagination exceeded the API offset limit")
