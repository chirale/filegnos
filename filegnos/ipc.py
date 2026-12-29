"""Bounded, local, read-only JSON-RPC over Unix sockets (no TCP listener)."""

from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import selectors
import socket
import stat
import threading
import time

from .source_groups import KINDS as SOURCE_KINDS
from .state import socket_path
from .usage import METRICS

MAX_FRAME = 65_536
MAX_PAGE = 200


def unix_available():
    return hasattr(socket, "AF_UNIX") or os.name == "nt"


def unix_socket(kind=socket.SOCK_STREAM):
    """Use Winsock's AF_UNIX even when a CPython build omits its constant."""
    if not unix_available():
        raise OSError("AF_UNIX is unavailable in this Python/operating system")
    return socket.socket(getattr(socket, "AF_UNIX", 1), kind)


def _windows_address_call(sock, path, operation):
    # Native Windows supports AF_UNIX stream sockets since Windows 10 1803.
    # CPython Windows builds may omit sockaddr_un conversion; only that
    # conversion uses ctypes. Data I/O remains ordinary Python socket I/O.
    import ctypes
    encoded = os.fsencode(os.path.abspath(path))
    if b"\0" in encoded or len(encoded) >= 108:
        raise ValueError("Unix socket path must be shorter than 108 encoded bytes")
    class SockaddrUnix(ctypes.Structure):
        _fields_ = [("family", ctypes.c_ushort), ("path", ctypes.c_char * 108)]
    address = SockaddrUnix(1, encoded)
    winsock = ctypes.WinDLL("ws2_32", use_last_error=True)
    function = getattr(winsock, operation)
    function.argtypes = [ctypes.c_size_t, ctypes.c_void_p, ctypes.c_int]
    function.restype = ctypes.c_int
    if function(sock.fileno(), ctypes.byref(address), ctypes.sizeof(address)) != 0:
        winsock.WSAGetLastError.restype = ctypes.c_int
        error = winsock.WSAGetLastError()
        if operation == "connect" and error in (10035, 10036, 10037):
            with selectors.DefaultSelector() as selector:
                selector.register(sock, selectors.EVENT_WRITE)
                if not selector.select(sock.gettimeout()):
                    raise TimeoutError("Unix socket connection timed out")
            error = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
            if error == 0:
                return
        raise OSError(error, f"Winsock {operation} failed ({error})", str(path))


def _unix_bind(sock, path):
    if os.name == "nt" and not hasattr(socket, "AF_UNIX"):
        _windows_address_call(sock, path, "bind")
    else:
        sock.bind(str(path))


def unix_connect(sock):
    path = socket_path()
    if os.name == "nt" and not hasattr(socket, "AF_UNIX"):
        _windows_address_call(sock, path, "connect")
    else:
        sock.connect(str(path))


def unix_accept(listener):
    if os.name == "nt" and not hasattr(socket, "AF_UNIX"):
        import ctypes
        winsock = ctypes.WinDLL("ws2_32", use_last_error=True)
        winsock.accept.argtypes = [ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
        winsock.accept.restype = ctypes.c_size_t
        descriptor = winsock.accept(listener.fileno(), None, None)
        if descriptor == ctypes.c_size_t(-1).value:
            winsock.WSAGetLastError.restype = ctypes.c_int
            error = winsock.WSAGetLastError()
            raise OSError(error, f"Winsock accept failed ({error})")
        return socket.socket(1, socket.SOCK_STREAM, fileno=descriptor)
    return listener.accept()[0]


class ServiceBusyError(FileExistsError):
    """Another owner has the service lock or a live endpoint."""


def _lock_service(path):
    """Keep the same lock inode across restarts, including a crash before listen()."""
    import fcntl

    lock = path.with_name("index.lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise PermissionError(f"Expected a private service lock: {lock}")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ServiceBusyError(f"A Filegnos server already owns {path}") from exc
        if not os.path.samestat(info, lock.lstat()):
            raise PermissionError(f"Service lock changed during startup: {lock}")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _recover_socket(path):
    """Under the service lock, remove only an unchanged, ownerless socket."""
    try:
        original = path.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISSOCK(original.st_mode) or original.st_uid != os.getuid()
            or original.st_nlink != 1 or original.st_mode & 0o077):
        raise FileExistsError(f"Refusing to replace an unsafe socket path: {path}")
    # Older servers have no lock. A bound stream can refuse connections
    # before listen() or with a full queue on macOS. A datagram probe then
    # reports EPROTOTYPE without taking a place in the accept queue. A
    # leftover inode refuses both types. Never send data or infer from a timeout.
    for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM):
        with unix_socket(kind) as probe:
            probe.settimeout(0.25)
            try:
                probe.connect(str(path))
            except ConnectionRefusedError:
                pass
            except OSError as exc:
                if exc.errno == errno.EPROTOTYPE:
                    raise ServiceBusyError(f"Socket already bound: {path}") from exc
                raise
            else:
                raise ServiceBusyError(f"Socket already in use: {path}")
        current = path.lstat()
        if (not os.path.samestat(original, current) or current.st_ctime_ns != original.st_ctime_ns
                or current.st_mode != original.st_mode or current.st_uid != original.st_uid
                or current.st_nlink != 1):
            raise FileExistsError(f"Socket changed during startup: {path}")
    path.unlink()


class RPCError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _error(code, message, request_id=None):
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": code, "message": message}}


def _decode(raw):
    def invalid_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")
    return json.loads(raw.decode("utf-8"), parse_constant=invalid_constant)


def _integer(params, name, default, maximum):
    value = params.get(name, default)
    if type(value) is not int or not 0 <= value <= maximum:
        raise RPCError(-32602, f"{name} must be an integer in 0..{maximum}")
    return value


def _string(params, name, default=None, maximum=32768):
    value = params.get(name, default)
    if not isinstance(value, str) or len(value) > maximum or "\0" in value:
        raise RPCError(-32602, f"{name} must be a string of at most {maximum} characters")
    return value


class IndexServer:
    """One reader and bounded one-request connections.

    On POSIX a lifetime lock serializes endpoint recovery and ownership.
    On Windows existing paths are never replaced and access follows the
    directory ACL; Unix mode bits do not provide an equivalent access guarantee.
    """

    def __init__(self, index, *, datagram=False, timeout=1.0):
        self.index = index
        self.path = None
        self.datagram_requested = datagram
        self.timeout = timeout
        self.selector = selectors.DefaultSelector()
        self.sockets = []
        self.owned_paths = {}
        self._lock_fd = None
        self.datagram_error = None
        self.started = False

    def _bind(self, path, kind):
        if self._lock_fd is not None:
            _recover_socket(path)
        elif os.path.lexists(path):
            raise FileExistsError(f"Socket path already exists: {path}. Check for a running Filegnos server")
        sock = unix_socket(kind)
        try:
            _unix_bind(sock, path)
            info = path.lstat()
            self.owned_paths[path] = (info.st_dev, info.st_ino)
            if os.name != "nt":
                path.chmod(0o600)
            if kind == socket.SOCK_STREAM:
                sock.listen(16)
            sock.setblocking(False)
            self.selector.register(sock, selectors.EVENT_READ, kind)
            self.sockets.append(sock)
        except BaseException:
            sock.close()
            raise

    def start(self):
        if self.started:
            return self
        if not unix_available():
            raise OSError("AF_UNIX is unavailable in this Python/operating system")
        try:
            self.path = socket_path(for_server=True)
            if os.name == "posix":
                self._lock_fd = _lock_service(self.path)
            self._bind(self.path, socket.SOCK_STREAM)
            if self.datagram_requested:
                try:
                    self._bind(Path(str(self.path) + ".dgram"), socket.SOCK_DGRAM)
                except OSError as exc:
                    self.datagram_error = str(exc)
            self.started = True
            return self
        except BaseException:
            self.close()
            raise

    def capabilities(self):
        datagram = any(sock.type == socket.SOCK_DGRAM for sock in self.sockets)
        return {"api_version": 1, "jsonrpc": "2.0", "read_only": True,
                "database": getattr(self.index, "path", None),
                "transports": {"stream": self.started, "datagram": datagram},
                "socket": str(self.path) if self.path is not None else None,
                "datagram_socket": str(self.path) + ".dgram" if datagram else None,
                "datagram_error": self.datagram_error,
                "max_frame_bytes": MAX_FRAME, "max_page_items": MAX_PAGE,
                "access_control": "directory ACL" if os.name == "nt" else "owner-only directory",
                "metrics": list(METRICS),
                "engine_grouping": True,
                "model_order": True,
                "methods": ["capabilities", "status", "get", "children", "usage", "search",
                            "source_groups", "engines", "relations", "context"]}

    def _dispatch(self, method, params):
        if method in {"capabilities", "status"}:
            if params:
                raise RPCError(-32602, "This method accepts no parameters")
            return self.capabilities() if method == "capabilities" else self.index.status()
        allowed = {"get": {"path"}, "children": {"path", "limit", "offset", "metric"},
                   "usage": {"path", "limit", "offset", "metric"},
                   "engines": {"limit", "offset", "grouped"},
                   "source_groups": {"kind", "group", "limit", "offset"},
                   "relations": {"path", "limit", "offset"},
                   "context": {"path", "max_bytes", "limit"},
                   "search": {"query", "category", "limit", "offset", "language", "repository",
                              "manifest", "venv", "cache", "dependency", "summary", "model_order"}}
        if method not in allowed:
            raise RPCError(-32601, "Method not found")
        if set(params) - allowed[method]:
            raise RPCError(-32602, "Unknown parameter")
        if method == "get":
            return self.index.get(_string(params, "path"))
        if method == "context":
            max_bytes = _integer(params, "max_bytes", 8192, 60000)
            if max_bytes < 512:
                raise RPCError(-32602, "max_bytes must be at least 512")
            limit = _integer(params, "limit", 100, MAX_PAGE)
            if limit == 0:
                raise RPCError(-32602, "limit must be an integer in 1..200")
            return self.index.context(_string(params, "path"), max_bytes=max_bytes,
                                      limit=limit)
        limit = _integer(params, "limit", 100, MAX_PAGE)
        if limit == 0:
            raise RPCError(-32602, "limit must be an integer in 1..200")
        offset = _integer(params, "offset", 0, 1_000_000_000)
        if method == "engines":
            grouped = params.get("grouped", False)
            if type(grouped) is not bool:
                raise RPCError(-32602, "grouped must be a boolean")
            return self.index.engines(limit=limit, offset=offset, grouped=grouped)
        if method == "source_groups":
            kind = _string(params, "kind", maximum=32) if "kind" in params else None
            group = _string(params, "group") if "group" in params else None
            if kind is not None and kind not in SOURCE_KINDS:
                raise RPCError(-32602, "Unknown source kind")
            if group is not None and (not group or kind is not None):
                raise RPCError(-32602, "Expected a nonempty source group without a kind filter")
            return self.index.source_groups(limit=limit, offset=offset, kind=kind, group=group)
        options = {}
        if method == "search":
            category = params.get("category")
            if category is not None:
                category = _string(params, "category", maximum=128)
            for name in ("language", "repository", "manifest"):
                if name in params:
                    options[name] = _string(params, name, maximum=128 if name == "language" else 32768)
                    if not options[name]:
                        raise RPCError(-32602, f"{name} must not be empty")
            for name in ("venv", "cache", "dependency", "summary", "model_order"):
                if name in params:
                    if type(params[name]) is not bool:
                        raise RPCError(-32602, f"{name} must be a boolean")
                    options[name] = params[name]
            if options.get("model_order") and category not in {"model", "model_candidate"}:
                raise RPCError(-32602, "model_order requires category model or model_candidate")
            return self.index.search(query=_string(params, "query", "", 4096),
                                     category=category, limit=limit, offset=offset, **options)
        if "metric" in params:
            if params["metric"] not in METRICS:
                raise RPCError(-32602, "Unknown metric")
            options["metric"] = params["metric"]
        return getattr(self.index, method)(_string(params, "path"), limit=limit, offset=offset, **options)

    def handle(self, raw):
        if len(raw) > MAX_FRAME:
            return self._encode(_error(-32600, "Request exceeds 65536 bytes"))
        try:
            request = _decode(raw)
        except (ValueError, UnicodeError, RecursionError):
            return self._encode(_error(-32700, "Parse error"))
        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)
                or ("id" in request and type(request["id"]) not in (str, int, type(None)))
                or (isinstance(request.get("id"), str) and len(request["id"]) > 512)):
            return self._encode(_error(-32600, "Invalid Request"))
        request_id = request.get("id")
        notification = "id" not in request
        params = request.get("params", {})
        try:
            if not isinstance(params, dict):
                raise RPCError(-32602, "params must be an object")
            result = self._dispatch(request["method"], params)
            response = {"jsonrpc": "2.0", "id": request_id, "result": result}
        except RPCError as exc:
            response = _error(exc.code, str(exc), request_id)
        except (OSError, ValueError) as exc:
            response = _error(-32000, str(exc), request_id)
        except Exception:
            response = _error(-32603, "Internal error", request_id)
        return None if notification else self._encode(response)

    @staticmethod
    def _encode(response):
        raw = json.dumps(response, ensure_ascii=True, separators=(",", ":")).encode("utf-8") + b"\n"
        if len(raw) > MAX_FRAME:
            raw = json.dumps(_error(-32001, "Response exceeds 65536 bytes; reduce limit or narrow query",
                                    response.get("id")), separators=(",", ":")).encode() + b"\n"
        return raw

    def _stream(self, listener):
        connection = unix_accept(listener)
        with connection:
            connection.settimeout(self.timeout)
            data = bytearray()
            deadline = time.monotonic() + self.timeout
            try:
                while len(data) <= MAX_FRAME and b"\n" not in data:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return
                    connection.settimeout(remaining)
                    part = connection.recv(min(8192, MAX_FRAME + 1 - len(data)))
                    if not part:
                        break
                    data.extend(part)
                line, separator, _ = data.partition(b"\n")
                if separator and len(line) + 1 > MAX_FRAME:
                    response = self._encode(_error(-32600, "Request exceeds 65536 bytes"))
                elif not separator and len(data) <= MAX_FRAME:
                    response = self._encode(_error(-32600, "Stream requests require a newline terminator"))
                else:
                    response = self.handle(line if separator else data)
                if response is not None:
                    connection.sendall(response)
            except (OSError, TimeoutError):
                return

    def _datagram(self, sock):
        data, address = sock.recvfrom(MAX_FRAME + 1)
        if not address:
            return
        response = self.handle(data)
        if response is not None:
            try:
                sock.sendto(response, address)
            except OSError:
                pass

    def serve_once(self, timeout=0.2):
        for key, _ in self.selector.select(timeout):
            try:
                if key.data == socket.SOCK_STREAM:
                    self._stream(key.fileobj)
                else:
                    self._datagram(key.fileobj)
            except OSError:
                continue

    def serve_forever(self, stop_event: threading.Event | None = None):
        self.start()
        while stop_event is None or not stop_event.is_set():
            self.serve_once()

    def close(self):
        try:
            self._close_endpoints()
        finally:
            if self._lock_fd is not None:
                os.close(self._lock_fd)
                self._lock_fd = None

    def _close_endpoints(self):
        for sock in self.sockets:
            try:
                self.selector.unregister(sock)
            except (KeyError, ValueError):
                pass
            sock.close()
        self.sockets.clear()
        self.selector.close()
        for path, identity in self.owned_paths.items():
            try:
                info = path.lstat()
                if ((info.st_dev, info.st_ino) == identity
                        and (os.name == "nt" or stat.S_ISSOCK(info.st_mode))):
                    path.unlink()
            except FileNotFoundError:
                pass
        self.owned_paths.clear()
        self.started = False

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.close()


def request(message, *, timeout=5.0):
    """Send one JSON-RPC request to the server in the current user's home."""
    raw = json.dumps(message, ensure_ascii=True, allow_nan=False).encode("utf-8") + b"\n"
    if len(raw) > MAX_FRAME:
        raise ValueError("Request exceeds 65536 bytes")
    with unix_socket() as sock:
        sock.settimeout(timeout)
        unix_connect(sock)
        sock.sendall(raw)
        if isinstance(message, dict) and "id" not in message:
            return None
        data = bytearray()
        while len(data) <= MAX_FRAME and b"\n" not in data:
            part = sock.recv(min(8192, MAX_FRAME + 1 - len(data)))
            if not part:
                break
            data.extend(part)
        if len(data) > MAX_FRAME or not data.endswith(b"\n"):
            raise ValueError("Missing or oversized response frame")
        return _decode(data)
