"""Checkout launcher, service ownership and failure paths."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stdout
import errno
import io
import os
from pathlib import Path
import signal
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.ipc import IndexServer, ServiceBusyError
from filegnos.launcher import local_service, tui_main
from filegnos.state import socket_path
from filegnos_client import Client, ConnectionError

try:
    import textual
except ImportError:
    textual = None


@unittest.skipUnless(os.name == "posix", "POSIX checkout launcher")
class LauncherTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        self.home = Path(directory).resolve()
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.client = Client(timeout=2)
        self.path = self.client.socket_path

    def test_shell_help_from_another_directory_does_not_open_state(self):
        script = Path(__file__).resolve().with_name("filegnos.sh")
        self.assertTrue(os.access(script, os.X_OK))
        result = subprocess.run(["sh", str(script), "--help"], cwd=self.home, text=True,
                                capture_output=True, timeout=15, check=True)
        self.assertIn("--offline", result.stdout)
        self.assertIn("automatic startup", result.stdout)
        self.assertFalse((self.home / ".filegnos").exists())

    def test_service_lifetime_and_reuse(self):
        root = self.home / "a project"
        root.mkdir()
        (root / "data.txt").write_text("example")
        with Index() as writer:
            writer.scan(root)
        with self.assertRaisesRegex(RuntimeError, "test exit"):
            with local_service(self.client):
                self.assertEqual(self.client.status()["nodes"], 2)
                identity = self.path.stat().st_ino
                with patch("filegnos.launcher.Index", side_effect=AssertionError("second server")):
                    with local_service(self.client):
                        self.assertEqual(self.client.call("get", path=str(root))["kind"], "directory")
                self.assertEqual(self.path.stat().st_ino, identity)
                self.assertEqual(self.client.status()["semantic"]["pending"], 1)
                raise RuntimeError("test exit")
        self.assertFalse(self.path.exists())

    def stale_socket(self):
        socket_path(for_server=True)
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(self.path))
            self.path.chmod(0o600)

    def test_launcher_recovers_only_on_startup_and_keeps_checkpoint(self):
        root = self.home / "project"
        root.mkdir()
        with Index() as index:
            index.scan(root)
        self.stale_socket()
        with self.assertRaisesRegex(ConnectionError, "Connection refused.*filegnos.sh.*filegnos serve"):
            self.client.status()
        with self.assertRaisesRegex(ConnectionError, "Connection refused.*Check the service"):
            Client(self.path).status()
        request = subprocess.run([sys.executable, "-B", "-m", "filegnos", "request",
                                  '{"jsonrpc":"2.0","id":1,"method":"status"}'],
                                 text=True, capture_output=True, timeout=5)
        self.assertEqual(request.returncode, 2, request.stderr)
        self.assertIn("filegnos serve", request.stderr)
        self.assertTrue(self.path.is_socket())  # A standalone client never repairs state.
        with local_service(self.client):
            self.assertEqual(self.client.status()["roots"][0]["path"], str(root))
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertFalse(self.path.exists())

    def test_unsafe_endpoint_is_never_replaced(self):
        self.stale_socket()
        self.path.chmod(0o660)
        with self.assertRaises(FileExistsError), local_service(self.client):
            self.fail("unexpected startup")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o660)
        original = self.path.rename(self.path.with_name("original"))
        self.path.symlink_to(original)
        with self.assertRaises(FileExistsError), local_service(self.client):
            self.fail("unexpected startup")
        self.assertTrue(self.path.is_symlink())
        self.assertTrue(original.is_socket())
        self.path.unlink()
        self.path.write_text("unrelated file")
        with self.assertRaises(FileExistsError), local_service(self.client):
            self.fail("unexpected startup")
        self.assertEqual(self.path.read_text(), "unrelated file")
        self.assertFalse((self.home / ".filegnos/index.sqlite").exists())

    def test_unsafe_service_lock_prevents_recovery(self):
        self.stale_socket()
        lock = self.path.with_name("index.lock")
        target = self.home / "other"
        target.write_text("unchanged")
        target.chmod(0o600)
        lock.symlink_to(target)
        with self.assertRaises(OSError):
            IndexServer(None).start()
        self.assertTrue(lock.is_symlink())
        lock.unlink()
        lock.hardlink_to(target)
        with self.assertRaises(PermissionError):
            IndexServer(None).start()
        lock.unlink()
        lock.touch(mode=0o600)
        lock.chmod(0o644)
        with self.assertRaises(PermissionError):
            IndexServer(None).start()
        self.assertEqual(target.read_text(), "unchanged")
        self.assertTrue(self.path.is_socket())

    def test_unlocked_bound_or_unresponsive_listener_is_not_stale(self):
        socket_path(for_server=True)
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(self.path))
            self.path.chmod(0o600)
            info = self.path.stat()
            # An older server may be between bind() and listen().
            with self.assertRaises(ServiceBusyError):
                IndexServer(None).start()
            sock.listen()
            with self.assertRaisesRegex(ConnectionError, "timed out"), local_service(Client(timeout=0.1)):
                self.fail("unresponsive listener was replaced")
            self.assertTrue(os.path.samestat(info, self.path.stat()))
            self.assertFalse((self.home / ".filegnos/index.sqlite").exists())

    def test_replacement_during_probe_and_uncertain_errors_are_preserved(self):
        self.stale_socket()
        for error in (TimeoutError(), PermissionError(), BlockingIOError()):
            with self.subTest(error=error), patch("socket.socket.connect", side_effect=error):
                with self.assertRaises(type(error)):
                    IndexServer(None).start()
                self.assertTrue(self.path.is_socket())

        def replace(path):
            self.path.unlink()
            self.path.write_text("replacement")
            raise ConnectionRefusedError()

        with patch("socket.socket.connect", side_effect=replace), self.assertRaises(FileExistsError):
            IndexServer(None).start()
        self.assertEqual(self.path.read_text(), "replacement")

    def test_simultaneous_launchers_share_a_single_service(self):
        self.stale_socket()
        start = threading.Barrier(2, timeout=5)
        connected = threading.Barrier(2, timeout=5)

        def launch(_):
            start.wait()
            with local_service(self.client):
                self.assertEqual(self.client.status()["nodes"], 0)
                identity = self.path.stat()
                connected.wait()
                return identity

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(launch, range(2))
        self.assertTrue(os.path.samestat(first, second))
        self.assertFalse(self.path.exists())

    @contextmanager
    def cli_server(self):
        command = [sys.executable, "-B", "-m", "filegnos", "serve", "--enrich-batch", "0", "--datagram"]
        with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as proc:
            try:
                deadline = time.monotonic() + 8
                while True:
                    if proc.poll() is not None:
                        self.fail(proc.stderr.read())
                    try:
                        capabilities = self.client.capabilities()
                        break
                    except ConnectionError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(0.05)
                self.assertTrue(capabilities["transports"]["datagram"], capabilities["datagram_error"])
                yield proc
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)

    def test_serve_recovers_after_crash_and_excludes_a_second_server(self):
        datagram = self.path.with_name("index.sock.dgram")
        with self.cli_server():
            pass  # Simulate a crash without letting the server clean up.
        self.assertTrue(self.path.is_socket() and datagram.is_socket())
        with self.cli_server() as owner:
            before = self.path.stat()
            alternate = self.home / "other.sqlite"
            second = subprocess.run([sys.executable, "-B", "-m", "filegnos", "--db", str(alternate), "serve"],
                                    text=True, capture_output=True, timeout=5)
            self.assertEqual(second.returncode, 2, second.stderr)
            self.assertFalse(alternate.exists())
            self.assertTrue(os.path.samestat(before, self.path.stat()))
            self.assertEqual(self.client.status()["nodes"], 0)
            owner.send_signal(signal.SIGINT)
            self.assertEqual(owner.wait(timeout=5), 130)
        self.assertFalse(self.path.exists() or datagram.exists())

    @unittest.skipUnless(textual, "Install filegnos[tui] for terminal UI tests")
    def test_shell_recovers_and_renders_portrait_in_apple_terminal_pty(self):
        """Check the real launch path and emitted cells, without a display server."""
        import fcntl
        import pty
        import select
        import struct
        import termios

        self.stale_socket()
        script = Path(__file__).resolve().with_name("filegnos.sh")
        env = dict(os.environ, TERM_PROGRAM="Apple_Terminal", TERM="xterm-256color")
        for key in ("TMUX", "NO_COLOR", "COLORTERM", "TEXTUAL_COLOR_SYSTEM"):
            env.pop(key, None)
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
        with os.fdopen(slave, "rb") as terminal, subprocess.Popen(
                [str(script), "--article", "people/yann-lecun"], cwd=self.home, env=env,
                stdin=terminal, stdout=terminal, stderr=terminal) as process:
            terminal.close()
            deadline = time.monotonic() + 20
            data = bytearray()
            quit_sent = False
            try:
                while time.monotonic() < deadline:
                    if not select.select([master], [], [], 0.1)[0]:
                        if process.poll() is not None:
                            break
                        continue
                    try:
                        chunk = os.read(master, 65536)
                    except OSError as exc:
                        if exc.errno != errno.EIO:
                            raise
                        break
                    if not chunk:
                        break
                    data.extend(chunk)
                    if not quit_sent and all(token in data for token in
                                             (b"CONNECTED", b"Yann LeCun", "▀".encode(), b"38;5;")):
                        self.assertEqual(self.client.capabilities()["api_version"], 1)
                        os.write(master, b"\x11")  # Ctrl+Q, then drain the PTY until exit.
                        quit_sent = True
                self.assertTrue(quit_sent, data[-800:])
                self.assertEqual(process.wait(timeout=5), 0, data[-800:])
                self.assertNotIn(b"\x1b_Gi=42751", data)
            finally:
                if process.poll() is None:
                    process.kill()
        self.assertFalse(self.path.exists())

    def test_bad_index_is_not_rebuilt(self):
        db = self.home / ".filegnos/index.sqlite"
        db.parent.mkdir(mode=0o700)
        db.write_bytes(b"not a database")
        db.chmod(0o600)
        with self.assertRaises(sqlite3.DatabaseError), local_service(self.client):
            self.fail("unexpected startup")
        self.assertEqual(db.read_bytes(), b"not a database")
        self.assertFalse(self.path.exists())

    @unittest.skipUnless(textual, "Install filegnos[tui] for terminal UI tests")
    def test_tui_service_is_ready_before_run_and_optional(self):
        with patch("filegnos_tui.__main__._run") as run:
            for args in (["--offline"], ["--socket", str(self.home / "custom.sock")]):
                with self.subTest(args=args):
                    self.assertEqual(tui_main(args, service=local_service), 0)
                    self.assertFalse((self.home / ".filegnos").exists())
            with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
                tui_main(["--help"], service=local_service)
            self.assertEqual(run.call_count, 2)

            def check(app, images):
                self.assertEqual(app.client.timeout, 30)
                self.assertEqual(app.client.status()["roots"], [])

            run.side_effect = check
            self.assertEqual(tui_main([], service=local_service), 0)
            self.assertFalse(self.path.exists())
