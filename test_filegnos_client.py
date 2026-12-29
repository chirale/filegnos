"""Independent client interoperability, framing and disconnected behavior."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import selectors
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from filegnos_client import Client, ConnectionError, ProtocolError, RemoteError
from filegnos_client.client import MAX_FRAME
from filegnos.ipc import IndexServer, RPCError, _unix_bind, unix_accept, unix_available, unix_socket


class ClientConfigurationTests(unittest.TestCase):
    def test_import_needs_neither_server_nor_terminal_dependencies(self):
        code = ("import sys; import filegnos_client; "
                "assert 'filegnos' not in sys.modules; "
                "assert 'sqlite3' not in sys.modules; "
                "assert 'textual' not in sys.modules")
        subprocess.run([sys.executable, "-B", "-c", code], check=True,
                       cwd=Path(__file__).resolve().parent, capture_output=True)

    def test_default_path_does_not_create_state(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)):
            client = Client()
            self.assertEqual(client.socket_path, Path(tmp) / ".filegnos/run/index.sock")
            with self.assertRaisesRegex(ConnectionError, "Socket missing.*filegnos serve"):
                client.status()
            with self.assertRaisesRegex(ConnectionError, "Check the socket path"):
                Client(Path(tmp) / "missing.sock").status()
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_invalid_configuration_and_non_json_requests(self):
        for timeout in (0, -1, float("nan"), float("inf"), True, "3"):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                Client(timeout=timeout)
        client = Client()
        for value in (float("nan"), object(), "x" * MAX_FRAME):
            with self.subTest(value=type(value)), self.assertRaises(ProtocolError):
                client.call("search", query=value)
        for method in (None, "", "bad\0method"):
            with self.assertRaises(ValueError):
                client.call(method)


@unittest.skipUnless(unix_available(), "AF_UNIX unavailable")
class ClientWireTests(unittest.TestCase):
    def setUp(self):
        # macOS /tmp is a symlink. The extractor rejects any linked ancestor.
        base = Path(__file__).resolve().parent if os.name == "nt" else Path("/tmp").resolve()
        self.directory = tempfile.TemporaryDirectory(prefix=".fc-", dir=base)
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name)
        self.enterContext(patch.object(Path, "home", return_value=self.home))

    @contextmanager
    def responder(self, response):
        """One actual stream exchange; response can inspect the complete request."""
        path = self.home / "wire.sock"
        listener = unix_socket()
        thread_errors = []
        try:
            try:
                _unix_bind(listener, path)
            except OSError as exc:
                self.skipTest(f"AF_UNIX stream unavailable: {exc}")
            if os.name == "posix":
                path.chmod(0o600)
            listener.listen(1)
            listener.settimeout(1)

            def serve():
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(listener, selectors.EVENT_READ)
                        if not selector.select(1):
                            return
                    with unix_accept(listener) as connection:
                        connection.settimeout(1)
                        raw = bytearray()
                        while b"\n" not in raw:
                            chunk = connection.recv(8192)
                            if not chunk:
                                return
                            raw.extend(chunk)
                        request = json.loads(raw)
                        data = response(request) if callable(response) else response
                        if isinstance(data, dict):
                            data = json.dumps(data).encode() + b"\n"
                        if isinstance(data, bytes):
                            data = [data]
                        for chunk in data:
                            if isinstance(chunk, float):
                                time.sleep(chunk)
                            else:
                                connection.sendall(chunk)
                except OSError:
                    # The client closes deliberately on protocol errors/timeouts.
                    pass
                except Exception as exc:
                    thread_errors.append(exc)

            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            try:
                yield Client(socket_path=path, timeout=0.5)
            finally:
                thread.join(2)
                self.assertFalse(thread.is_alive(), "Responder thread did not finish")
                self.assertFalse(thread_errors, thread_errors)
        finally:
            listener.close()
            path.unlink(missing_ok=True)

    def test_fragmented_unicode_response_and_one_request_per_connection(self):
        def response(request):
            self.assertEqual(request["method"], "get")
            self.assertEqual(request["params"]["path"], "café")
            frame = json.dumps({"jsonrpc": "2.0", "id": request["id"],
                                "result": {"name": "世界"}}, ensure_ascii=False).encode() + b"\n"
            return [frame[:9], 0.01, frame[9:-3], 0.01, frame[-3:]]

        with self.responder(response) as client:
            self.assertEqual(client.call("get", path="café"), {"name": "世界"})

    def test_remote_errors_preserve_code_and_data(self):
        def response(request):
            return {"jsonrpc": "2.0", "id": request["id"],
                    "error": {"code": -32001, "message": "Too large", "data": {"limit": 2}}}

        with self.responder(response) as client, self.assertRaises(RemoteError) as caught:
            client.call("search")
        self.assertEqual(caught.exception.code, -32001)
        self.assertEqual(caught.exception.data, {"limit": 2})

    def test_rejects_bad_frames_and_json(self):
        frames = [b"", b"{}", b"\xff\n", b"[]\n", b"{broken}\n", b"x" * (MAX_FRAME + 1),
                  b"{}\n{}\n"]
        for frame in frames:
            with self.subTest(frame=frame[:30]), self.responder(frame) as client:
                with self.assertRaises(ProtocolError):
                    client.status()

    def test_rejects_bad_envelopes_and_nonstandard_numbers(self):
        def cases(request):
            base = {"jsonrpc": "2.0", "id": request["id"], "result": {}}
            return [dict(base, id="someone-else"), dict(base, jsonrpc="1.0"),
                    dict(base, error={"code": -1, "message": "both"}),
                    {"jsonrpc": "2.0", "id": request["id"]},
                    {"jsonrpc": "2.0", "id": request["id"], "error": {"code": True, "message": "x"}},
                    json.dumps(base).replace('"result": {}', '"result": NaN').encode() + b"\n",
                    json.dumps(base).replace('"result": {}', '"result": 1e500').encode() + b"\n",
                    json.dumps(base).replace('"result": {}', '"result": {}, "result": {}').encode() + b"\n"]

        for index in range(8):
            with self.subTest(index=index), self.responder(lambda r: cases(r)[index]) as client:
                with self.assertRaises(ProtocolError):
                    client.status()

    def test_complete_frame_size_includes_newline(self):
        def response(request):
            envelope = json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": ""}).encode()
            padding = b"x" * (MAX_FRAME - len(envelope) - 1)
            return envelope[:-2] + padding + b'"}\n'

        with self.responder(response) as client:
            self.assertGreater(len(client.call("get", path="x")), 65000)

    def test_timeout_is_total_deadline_even_when_bytes_arrive(self):
        def response(request):
            return [0.03, b"{", 0.03, b'"', 0.03, b"x", 0.03, b'"']

        with self.responder(response) as client:
            client.timeout = 0.07
            started = time.monotonic()
            with self.assertRaisesRegex(ConnectionError, "status timed out after 0.07s"):
                client.status()
            self.assertLess(time.monotonic() - started, 0.5)

    @unittest.skipUnless(os.name == "posix", "POSIX permissions only")
    def test_custom_socket_rejects_shared_permissions_without_repair(self):
        with self.responder(b"{}\n") as client:
            client.socket_path.chmod(0o660)
            with self.assertRaises(ConnectionError):
                client.status()
            self.assertEqual(client.socket_path.stat().st_mode & 0o777, 0o660)

    @contextmanager
    def index_server(self, index):
        server = IndexServer(index, timeout=0.5)
        try:
            server.start()
        except OSError as exc:
            server.close()
            self.skipTest(f"AF_UNIX stream unavailable: {exc}")
        stop = threading.Event()
        thread = threading.Thread(target=server.serve_forever, args=(stop,), daemon=True)
        thread.start()
        try:
            yield Client()
        finally:
            stop.set()
            thread.join(2)
            server.close()
            self.assertFalse(thread.is_alive())

    def test_real_checkpoint_interoperability_and_pagination(self):
        from filegnos import Index

        root = self.home / "project"
        root.mkdir()
        for i in range(5):
            (root / f"sample_{i}.py").write_text("import json\n", encoding="utf-8")
        database = self.home / "index.sqlite"
        with Index(database) as writer:
            writer.scan(root)
            writer.enrich(limit=10)
        with Index(database, read_only=True) as reader, self.index_server(reader) as client:
            self.assertEqual(client.capabilities()["api_version"], 1)
            self.assertEqual(client.status()["roots"][0]["path"], os.path.normcase(str(root)))
            children = list(client.iter_items("children", page_size=2, path=str(root)))
            self.assertEqual(len(children), 5)
            matches = list(client.iter_items("search", page_size=2, query="sample_"))
            self.assertEqual({row["path"] for row in children}, {row["path"] for row in matches})
            path = matches[0]["path"]
            self.assertEqual(client.call("get", path=path)["kind"], "file")
            self.assertTrue(list(client.iter_items("relations", page_size=1, path=path)))
            with self.assertRaises(RemoteError) as caught:
                client.call("scan", root=str(root))
            self.assertEqual(caught.exception.code, -32601)

    def test_pagination_retries_oversized_page_at_same_offset(self):
        calls = []

        class Index:
            def children(self, path, limit=100, offset=0):
                calls.append((limit, offset))
                if limit > 2:
                    raise RPCError(-32001, "Reduce limit")
                return [{"path": f"{path}/{i}"} for i in range(5)][offset:offset + limit]

        with self.index_server(Index()) as client:
            items = list(client.iter_items("children", page_size=8, path="root"))
        self.assertEqual(len(items), 5)
        self.assertEqual(calls, [(8, 0), (4, 0), (2, 0), (2, 2), (2, 4)])


if __name__ == "__main__":
    unittest.main()
