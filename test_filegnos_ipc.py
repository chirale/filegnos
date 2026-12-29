"""Exercise the local wire protocol against actual Unix sockets."""

import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import stat
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, redirect_stdout
from unittest.mock import patch

from filegnos.ipc import IndexServer, MAX_FRAME, request, unix_available, unix_socket, unix_connect


class FakeIndex:
    def status(self):
        return {"nodes": 42, "coverage": "checkpoint"}

    def get(self, path):
        return {"path": path}

    def search(self, query="", category=None, limit=100, offset=0):
        return [{"path": query, "category": category}][offset:offset + limit]

    def children(self, path, limit=100, offset=0):
        return [{"path": path}][offset:offset + limit]

    def relations(self, path, limit=100, offset=0):
        return []


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.server = IndexServer(FakeIndex())
        self.addCleanup(self.server.close)

    def rpc(self, method, params=None):
        message = {"jsonrpc": "2.0", "id": 9, "method": method}
        if params is not None:
            message["params"] = params
        return json.loads(self.server.handle(json.dumps(message).encode()))

    def test_roundtrip(self):
        self.assertEqual(self.rpc("status")["result"]["nodes"], 42)
        self.assertEqual(self.rpc("search", {"query": "weights", "category": "model"})["result"],
                         [{"path": "weights", "category": "model"}])
        self.assertEqual(self.rpc("children", {"path": "root", "offset": 1})["result"], [])

    def test_engines_cli_and_read_only_rpc_use_the_same_checkpoint(self):
        from filegnos import Index, cli

        caps = self.rpc("capabilities")["result"]
        self.assertEqual(caps["api_version"], 1)
        self.assertIn("engines", caps["methods"])
        self.assertTrue(caps["engine_grouping"])
        self.assertTrue(caps["model_order"])
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp).resolve() / "index.sqlite"
            root = db.parent / "tools"
            root.mkdir()
            for name in ("ds4-server.exe", "opencode.exe"):
                (root / name).write_bytes(b"")
            with Index(db) as writer:
                writer.scan(root)
            # A checkpoint query must still work when the original files disappear.
            (root / "opencode.exe").unlink()
            with Index(db, read_only=True) as reader:
                self.server.index = reader
                rows = self.rpc("engines")["result"]
                self.assertEqual([(r["engine"], r["role"]) for r in rows],
                                 [("dwarfstar", "server"), ("opencode", "client")])
                self.assertTrue(all(r["runtime_compatibility"] == "unknown" for r in rows))
                self.assertEqual(self.rpc("engines", {"limit": 1})["result"], rows[:1])
                self.assertEqual(self.rpc("engines", {"grouped": True, "limit": 1})["result"],
                                 reader.engines(grouped=True, limit=1))
                self.assertEqual(self.rpc("engines", {"offset": 2})["result"], [])
                page = self.rpc("engines", {"limit": 1, "offset": 1})["result"]
                self.assertEqual(page, rows[1:])
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.main(["--db", str(db), "engines", "--limit", "1", "--offset", "1"]), 0)
            self.assertEqual(json.loads(output.getvalue()), page)

    def test_source_groups_are_paged_and_use_only_the_saved_checkpoint(self):
        from filegnos import Index

        self.assertIn("source_groups", self.rpc("capabilities")["result"]["methods"])
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp).resolve() / "index.sqlite"
            root = db.parent / "repo"
            root.mkdir()
            (root / ".git").touch()
            source = root / "main.py"
            source.write_bytes(b"pass")
            with Index(db) as writer:
                writer.scan(root)
            source.unlink()
            with Index(db, read_only=True) as reader:
                self.server.index = reader
                result = self.rpc("source_groups", {"kind": "git", "limit": 1})["result"]
                self.assertEqual(result["summary"]["repositories"], 1)
                self.assertEqual(result["groups"][0]["bytes"], 4)
                group = result["groups"][0]["group"]
                members = self.rpc("source_groups", {"group": group})["result"]
                self.assertEqual([f["name"] for f in members["nodes"]], ["main.py"])
                self.assertEqual(self.rpc("source_groups", {"group": group, "offset": 1})["result"],
                                 {"summary": {"matches": 1}, "nodes": []})
        for params in ({"kind": "all"}, {"group": ""}, {"group": []}, {"limit": 201},
                       {"group": "/root", "kind": "git"}, {"unknown": True}):
            with self.subTest(params=params):
                self.assertEqual(self.rpc("source_groups", params)["error"]["code"], -32602)

    def test_invalid_requests(self):
        for raw, code in ((b"{broken}", -32700), (b"x" * (MAX_FRAME + 1), -32600),
                          (b"[]", -32600), (b'{"x": NaN}', -32700),
                          (b'{"jsonrpc":"2.0","id":true,"method":"status"}', -32600)):
            with self.subTest(raw=raw[:40]):
                self.assertEqual(json.loads(self.server.handle(raw))["error"]["code"], code)
        self.assertEqual(self.rpc("scan")["error"]["code"], -32601)

    def test_parameter_bounds(self):
        for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}, {"limit": True}, {"limit": "100"},
                       {"query": "x" * 4097}, {"category": []}, {"unknown": 1},
                       {"model_order": True}, {"model_order": True, "category": "source"},
                       {"model_order": 1, "category": "model"}):
            self.assertEqual(self.rpc("search", params)["error"]["code"], -32602)
        self.assertEqual(self.rpc("get", {})["error"]["code"], -32602)
        self.assertEqual(self.rpc("context", {"path": "root", "limit": 0})["error"]["code"], -32602)
        for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}, {"offset": 1_000_000_001},
                       {"limit": True}, {"path": "."}, {"query": "ds4"}, {"scan": True},
                       {"grouped": 1}, {"grouped": "false"}):
            with self.subTest(params=params):
                self.assertEqual(self.rpc("engines", params)["error"]["code"], -32602)

    def test_notifications(self):
        self.assertIsNone(self.server.handle(b'{"jsonrpc":"2.0","method":"status"}'))

    def test_bounded_response_and_id(self):
        encoded = self.server._encode({"jsonrpc": "2.0", "id": 9, "result": "x" * MAX_FRAME})
        self.assertLessEqual(len(encoded), MAX_FRAME)
        self.assertEqual(json.loads(encoded)["error"]["code"], -32001)
        huge_id = json.dumps({"jsonrpc": "2.0", "id": "x" * 60000, "method": "status"}).encode()
        self.assertLess(len(self.server.handle(huge_id)), 1024)


class MaintenanceTests(unittest.TestCase):
    def test_enrichment_retries_a_busy_writer_and_propagates_other_errors(self):
        from filegnos import Index, cli

        args = cli.parser().parse_args(["serve"])
        stop = threading.Event()
        with tempfile.TemporaryDirectory() as tmp, Index(Path(tmp).resolve() / "index.sqlite") as writer:
            root = Path(tmp).resolve() / "project"
            root.mkdir()
            source = root / "example.py"
            source.write_text("import json")
            writer.scan(root)
            writer.db.execute("PRAGMA busy_timeout=1")
            with Index(writer.path) as other, patch.object(cli, "time") as clock:
                other.db.execute("BEGIN IMMEDIATE")
                clock.monotonic.return_value = 0

                def advance(delay):
                    self.assertEqual(delay, 1)
                    clock.monotonic.return_value += delay
                    if clock.monotonic.return_value == 2:
                        self.assertEqual(writer.get(source)["semantic_status"], "pending")
                        other.db.rollback()
                    elif clock.monotonic.return_value == 3:
                        self.assertEqual(writer.get(source)["semantic_status"], "ready")
                        writer.db.execute("PRAGMA query_only=ON")
                    elif clock.monotonic.return_value > 3:
                        self.fail("The writer ignored a non-transient error")

                with patch.object(stop, "wait", side_effect=advance), \
                        self.assertRaises(sqlite3.OperationalError) as cm:
                    cli._maintain(writer, args, stop)
                self.assertEqual(cm.exception.sqlite_errorcode, sqlite3.SQLITE_READONLY)


@unittest.skipUnless(unix_available(), "AF_UNIX unavailable")
class IPCTests(unittest.TestCase):
    def setUp(self):
        # Keep sockaddr_un paths short. On POSIX use a native temporary tree,
        # including when the checkout is on a Windows mount under WSL.
        base = Path(__file__).resolve().parent if os.name == "nt" else Path("/tmp").resolve()
        self.directory = tempfile.TemporaryDirectory(prefix=".fg-", dir=base)
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name)
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.path = self.home / ".filegnos/run/index.sock"
        self.running = self.enterContext(ExitStack())
        self.server = IndexServer(FakeIndex(), datagram=True, timeout=0.25)
        self.running.callback(self.server.close)
        try:
            self.server.start()
        except OSError as exc:
            self.skipTest(f"AF_UNIX stream unavailable: {exc}")
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.server.serve_forever, args=(self.stop,), daemon=True)
        self.thread.start()
        self.running.callback(self._stop)

    def _stop(self):
        self.stop.set()
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())

    def rpc(self, method, params=None):
        message = {"jsonrpc": "2.0", "id": 9, "method": method}
        if params is not None:
            message["params"] = params
        return request(message)

    def test_roundtrip_and_pagination(self):
        result = self.rpc("status")
        self.assertEqual(result["id"], 9)
        self.assertEqual(result["result"]["nodes"], 42)
        self.assertEqual(self.rpc("children", {"path": "root", "offset": 1})["result"], [])
        self.assertEqual(self.rpc("get", {"path": "root"})["result"], {"path": "root"})
        caps = self.rpc("capabilities")["result"]
        self.assertTrue(caps["read_only"])
        self.assertEqual(caps["socket"], str(self.path))

    def test_cli_request_uses_home_socket_without_opening_a_database(self):
        from filegnos import cli

        with patch.object(cli, "_json") as output:
            self.assertEqual(cli.main(["request", '{"jsonrpc":"2.0","id":1,"method":"status"}']), 0)
        self.assertEqual(output.call_args.args[0]["result"]["nodes"], 42)
        self.assertFalse((self.home / ".filegnos/index.sqlite").exists())

    def test_watch_and_enrichment_serve_last_committed_checkpoint(self):
        from filegnos import Index, cli

        self.running.close()
        base = self.home
        root = base / "project"
        root.mkdir()
        module = root / "example.py"
        module.write_text("import json")
        args = cli.parser().parse_args(["serve", "--watch", str(root), "--interval", "60"])
        stop, scanning, parsing = threading.Event(), threading.Event(), threading.Event()
        commit_scan, finish_parse = threading.Event(), threading.Event()

        def rpc(method, **params):
            message = dict(jsonrpc="2.0", id=1, method=method, params=params)
            return request(message, timeout=3)["result"]

        with IndexServer(None) as server, Index(base / "live.sqlite") as writer, ThreadPoolExecutor(1) as pool:
            writer.scan(root)
            module.write_text("import pathlib")
            totals, extract = writer._totals, writer._extract

            def paused_scan(path):
                scanning.set()  # Updated nodes are still uncommitted.
                self.assertTrue(commit_scan.wait(10))
                totals(path)

            def paused_parse(row, budget):
                parsing.set()
                self.assertTrue(finish_parse.wait(10))
                return extract(row, budget)

            with patch.object(writer, "_totals", paused_scan), patch.object(writer, "_extract", paused_parse), \
                    patch.object(cli, "_json"):
                job = pool.submit(cli._serve, server, writer, args, stop)
                try:
                    self.assertTrue(scanning.wait(5))
                    self.assertEqual(rpc("capabilities")["socket"], str(self.path))
                    self.assertEqual(rpc("status")["roots"][0]["generation"], 1)
                    self.assertEqual(rpc("search", query="example.py")[0]["generation"], 1)
                    commit_scan.set()
                    self.assertTrue(parsing.wait(5))
                    self.assertEqual(rpc("context", path=str(root))["generation"], 2)
                    self.assertEqual(rpc("get", path=str(module))["semantic_status"], "pending")
                finally:
                    stop.set()
                    commit_scan.set()
                    finish_parse.set()
                    job.result(timeout=5)
            self.assertEqual(writer.get(module)["semantic_status"], "ready")
        self.assertFalse(self.path.exists())

    def test_real_index_search_get_and_relations(self):
        from filegnos.core import Index
        source = Path(self.directory.name) / "project"
        source.mkdir()
        module = source / "example.py"
        (source / "omlx-cli.exe").write_bytes(b"\x7fELF\x02\x01\x01\x00")
        module.write_text("import json\n\ndef parse(value):\n    return json.loads(value)\n", encoding="utf-8")
        with Index(Path(self.directory.name) / "index.sqlite") as index:
            index.scan(source)
            index.enrich(limit=10)
            self.server.index = index
            try:
                engine, = self.rpc("engines")["result"]
                self.assertEqual((engine["engine"], engine["role"]), ("omlx", "server"))
                result = self.rpc("search", {"query": "example.py"})["result"]
                self.assertEqual(len(result), 1)
                node = self.rpc("get", {"path": str(module)})["result"]
                self.assertEqual(node["category"], "source")
                self.assertEqual(node["semantic_status"], "ready")
                relations = self.rpc("relations", {"path": str(module)})["result"]
                self.assertTrue(any("json" in str(edge) for edge in relations))
                context = self.rpc("context", {"path": str(source), "max_bytes": 8192})["result"]
                self.assertIn("parse", json.dumps(context))
                self.assertLessEqual(len(json.dumps(context, ensure_ascii=True,
                                                   separators=(",", ":")).encode()), 8192)
            finally:
                self.server.index = FakeIndex()

    def test_invalid_method_and_parameters(self):
        self.assertEqual(self.rpc("scan")["error"]["code"], -32601)
        self.assertEqual(self.rpc("search", {"limit": 201})["error"]["code"], -32602)
        self.assertEqual(self.rpc("search", {"limit": True})["error"]["code"], -32602)
        self.assertEqual(self.rpc("search", {"offset": -1})["error"]["code"], -32602)
        self.assertEqual(self.rpc("get", {})["error"]["code"], -32602)

    def test_malformed_and_oversized_wire_input(self):
        for data, code, send_eof in (
                (b"{broken}\n", -32700, False),
                (b"x" * (MAX_FRAME + 1), -32600, False),
                (b'{"jsonrpc":"2.0","id":1,"method":"status"}', -32600, True)):
            with self.subTest(length=len(data), code=code):
                with unix_socket() as sock:
                    sock.settimeout(3)
                    unix_connect(sock)
                    sock.sendall(data)
                    # Only the unterminated frame needs EOF. For complete or
                    # oversized frames the server may already have closed;
                    # shutdown then races with it and can fail on macOS.
                    if send_eof:
                        sock.shutdown(socket.SHUT_WR)
                    with sock.makefile("rb") as stream:
                        received = stream.readline(MAX_FRAME + 1)
                self.assertLessEqual(len(received), MAX_FRAME)
                self.assertTrue(received.endswith(b"\n"))
                self.assertEqual(json.loads(received)["error"]["code"], code)
        self.assertEqual(self.rpc("status")["result"]["nodes"], 42)

    def test_notifications_and_invalid_json_values(self):
        self.assertIsNone(self.server.handle(b'{"jsonrpc":"2.0","method":"status"}'))
        for raw in (b"[]", b'{"jsonrpc":"2.0","id":true,"method":"status"}'):
            self.assertEqual(json.loads(self.server.handle(raw))["error"]["code"], -32600)
        self.assertEqual(json.loads(self.server.handle(b'{"x": NaN}'))["error"]["code"], -32700)

    def test_active_service_and_unrelated_files_are_never_removed(self):
        collision = IndexServer(FakeIndex())
        with self.assertRaises(FileExistsError):
            collision.start()
        self.assertTrue(self.path.exists())
        self.assertEqual(self.rpc("status")["result"]["nodes"], 42)
        self.running.close()
        self.path.write_text("keep", encoding="utf-8")
        if os.name == "posix":
            self.path.chmod(0o600)
            with self.assertRaises(PermissionError):
                self.rpc("status")
        collision = IndexServer(FakeIndex())
        with self.assertRaises(FileExistsError):
            collision.start()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "keep")

    def test_large_response_has_bounded_error(self):
        encoded = self.server._encode({"jsonrpc": "2.0", "id": 9, "result": "x" * MAX_FRAME})
        self.assertLessEqual(len(encoded), MAX_FRAME)
        self.assertEqual(json.loads(encoded)["error"]["code"], -32001)

    def test_datagram_when_supported(self):
        caps = self.server.capabilities()
        if not caps["transports"]["datagram"]:
            self.assertIsNotNone(caps["datagram_error"])
            self.skipTest(f"AF_UNIX datagram unavailable: {caps['datagram_error']}")
        self.assertEqual(caps["datagram_socket"], str(self.path) + ".dgram")
        client_path = Path(self.directory.name) / "client.sock"
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.settimeout(3)
            sock.bind(str(client_path))
            try:
                sock.sendto(b'{"jsonrpc":"2.0","id":1,"method":"status"}', caps["datagram_socket"])
                data = sock.recv(MAX_FRAME)
                self.assertEqual(json.loads(data)["result"]["nodes"], 42)
                sock.sendto(b"{broken}", caps["datagram_socket"])
                self.assertEqual(json.loads(sock.recv(MAX_FRAME))["error"]["code"], -32700)
                sock.sendto(b'{"jsonrpc":"2.0","id":2,"method":"scan"}', caps["datagram_socket"])
                self.assertEqual(json.loads(sock.recv(MAX_FRAME))["error"]["code"], -32601)
            finally:
                client_path.unlink(missing_ok=True)

    @unittest.skipIf(os.name == "nt", "POSIX permissions only")
    def test_socket_permissions_are_private(self):
        self.assertEqual(stat.S_IMODE(self.path.parent.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        caps = self.server.capabilities()
        if caps["transports"]["datagram"]:
            self.assertEqual(stat.S_IMODE(Path(caps["datagram_socket"]).stat().st_mode), 0o600)

    @unittest.skipIf(os.name == "nt", "POSIX permissions only")
    def test_shared_socket_parent_is_rejected(self):
        self.path.parent.chmod(0o755)
        with self.assertRaises(PermissionError):
            self.rpc("status")
        self.running.close()
        with self.assertRaises(PermissionError):
            IndexServer(FakeIndex()).start()
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o755)

    @unittest.skipUnless(os.name == "posix", "POSIX permissions and links")
    def test_client_rejects_unsafe_state_and_socket_without_repair(self):
        for path, mode in ((self.path.parent.parent, 0o755), (self.path, 0o660)):
            with self.subTest(path=path):
                original = stat.S_IMODE(path.stat().st_mode)
                path.chmod(mode)
                with self.assertRaises(PermissionError):
                    self.rpc("status")
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode)
                path.chmod(original)
        target = self.path.with_name("moved.sock")
        self.path.rename(target)
        self.path.symlink_to(target)
        with self.assertRaises(PermissionError):
            self.rpc("status")


if __name__ == "__main__":
    unittest.main()
