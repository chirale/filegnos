"""Checkout launcher, service ownership and failure paths."""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from filegnos import Index
from filegnos.launcher import local_service, tui_main
from filegnos_client import Client, ConnectionError

try:
    import textual
except ImportError:
    textual = None


@unittest.skipUnless(os.name == "posix", "POSIX checkout launcher")
class LauncherTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        self.home = Path(directory)
        self.enterContext(patch.dict(os.environ, HOME=directory))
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

    def test_refused_or_unsafe_endpoint_is_never_replaced(self):
        self.path.parent.mkdir(parents=True, mode=0o700)
        self.path.parent.parent.chmod(0o700)
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(self.path))
            self.path.chmod(0o600)
        with self.assertRaisesRegex(ConnectionError, "refused"), local_service(self.client):
            self.fail("unexpected startup")
        self.assertTrue(self.path.is_socket())
        self.path.unlink()
        self.path.write_text("unrelated file")
        with self.assertRaises(PermissionError), local_service(self.client):
            self.fail("unexpected startup")
        self.assertEqual(self.path.read_text(), "unrelated file")
        self.assertFalse((self.home / ".filegnos/index.sqlite").exists())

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
