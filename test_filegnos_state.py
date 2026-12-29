"""Per-user defaults, mode checks and isolation of the RPC reader."""

from contextlib import chdir, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import unittest
from unittest.mock import patch

from filegnos import Index, cli
from filegnos.ipc import IndexServer, request
from filegnos.paths import canonical
from filegnos.state import socket_path


class StateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.state = self.home / ".filegnos"
        self.db = self.state / "index.sqlite"
        self.enterContext(patch.object(Path, "home", return_value=self.home))

    def command(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main(list(map(str, args))), 0)
        return json.loads(output.getvalue())

    def test_cli_shares_home_across_working_directories_and_keeps_db_override(self):
        a, b = self.home / "a", self.home / "b"
        a.mkdir()
        b.mkdir()
        (a / "test.py").write_text("import json")
        with chdir(a):
            self.command("scan", ".")
            self.assertFalse((a / ".filegnos").exists())
        with chdir(b):
            self.assertEqual(self.command("status")["nodes"], 2)
            self.assertEqual(self.command("--db", "other.sqlite", "status")["nodes"], 0)
            self.assertTrue((b / "other.sqlite").is_file())
            self.assertTrue(self.db.is_file())
        with Index() as index:
            index.scan(self.home)
            self.assertIsNone(index.get(self.state))
            self.assertIsNone(index.get(self.db))
        with chdir(a):
            self.assertEqual(socket_path(for_server=True), self.state / "run/index.sock")
        with chdir(b):
            self.assertEqual(socket_path(for_server=True), self.state / "run/index.sock")

    def test_socket_overrides_are_rejected(self):
        custom = str(self.home / "custom.sock")
        for args in (["serve", "--socket", custom], ["request", "--socket", custom, "{}"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                cli.parser().parse_args(args)
            self.assertEqual(cm.exception.code, 2)
        with self.assertRaises(TypeError):
            IndexServer(None, custom)
        with self.assertRaises(TypeError):
            request(custom, {})
        self.assertFalse(self.state.exists())

    def test_client_does_not_create_socket_directories(self):
        with self.assertRaises(FileNotFoundError):
            socket_path()
        self.assertFalse(self.state.exists())
        self.state.mkdir(mode=0o700)
        with self.assertRaises(FileNotFoundError):
            socket_path()
        self.assertFalse((self.state / "run").exists())

    def test_request_explains_missing_service_without_opening_index(self):
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(cli.main(["request", '{"jsonrpc":"2.0","id":1,"method":"status"}']), 2)
        self.assertIn("filegnos serve", errors.getvalue())
        self.assertFalse(self.state.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX permissions and links")
    def test_socket_rejects_untrusted_home_and_linked_directories(self):
        self.home.chmod(0o770)
        with redirect_stderr(io.StringIO()), patch.object(cli, "_serve"):
            self.assertEqual(cli.main(["serve"]), 2)
        for serving in (False, True):
            with self.assertRaises(PermissionError):
                socket_path(for_server=serving)
        self.assertFalse(self.state.exists())
        self.home.chmod(0o700)
        with patch("os.getuid", return_value=self.home.stat().st_uid + 1):
            with self.assertRaises(PermissionError):
                socket_path(for_server=True)
        other = self.home / "other"
        other.mkdir(mode=0o700)
        for directory in (self.state, self.state / "run"):
            directory.symlink_to(other, target_is_directory=True)
            for serving in (False, True):
                with self.subTest(path=directory, serving=serving), self.assertRaises(PermissionError):
                    socket_path(for_server=serving)
            self.assertEqual(list(other.iterdir()), [])
            directory.unlink()
            directory.mkdir(mode=0o700)

    def test_existing_project_database_is_opt_in_and_remains_separate(self):
        project = self.home / "project"
        project.mkdir()
        source = project / "example.py"
        source.write_text("import json")
        legacy = project / ".filegnos/index.sqlite"
        with Index(legacy) as old:
            old.scan(project)
            old.enrich()
        with Index() as current:
            self.assertEqual(current.status()["nodes"], 0)
            current.scan(project)
            current.scan(project, paths=[legacy])
            self.assertEqual(current.status()["nodes"], 2)
            self.assertIsNone(current.get(legacy))
            self.assertEqual(current.get(source)["semantic_status"], "pending")
        self.assertEqual(self.command("--db", legacy, "inspect", source)["semantic_status"], "ready")

    def test_new_database_preserves_orphan_sidecars(self):
        database = self.home / "custom.sqlite"
        for suffix in ("-wal", "-shm", "-journal"):
            with self.subTest(suffix=suffix):
                sidecar = Path(str(database) + suffix)
                sidecar.write_bytes(b"unrelated data")
                if os.name == "posix":
                    sidecar.chmod(0o644)
                mode = sidecar.stat().st_mode
                with self.assertRaises(PermissionError):
                    Index(database)
                self.assertFalse(database.exists())
                self.assertEqual(sidecar.read_bytes(), b"unrelated data")
                self.assertEqual(sidecar.stat().st_mode, mode)
                sidecar.unlink()

    def test_read_only_does_not_create_state(self):
        with self.assertRaises(FileNotFoundError):
            Index(read_only=True)
        self.assertFalse(self.state.exists())

    def test_existing_writer_never_creates_or_migrates_an_advertised_database(self):
        with self.assertRaises(FileNotFoundError):
            Index(existing=True)
        self.assertFalse(self.state.exists())
        with Index() as writer, writer.db:
            writer.db.execute("UPDATE settings SET value='old' WHERE key='extractor_version'")
        with self.assertRaisesRegex(ValueError, "Incompatible index"):
            Index(existing=True)
        with Index(read_only=True) as reader:
            version = reader.db.execute("SELECT value FROM settings WHERE key='extractor_version'").fetchone()
            self.assertEqual(version[0], "old")

    @unittest.skipUnless(os.name == "posix", "POSIX permissions and links")
    def test_read_only_rejects_nonprivate_or_linked_state_without_repair(self):
        with Index():
            pass
        for path, mode in ((self.state, 0o755), (self.db, 0o644)):
            path.chmod(mode)
            with self.assertRaises(PermissionError):
                Index(read_only=True)
            with self.assertRaises(PermissionError):
                Index(existing=True)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode)
            path.chmod(mode & 0o700)

        alias = self.home / "link.sqlite"
        alias.symlink_to(self.db)
        with self.assertRaises(PermissionError):
            Index(alias, read_only=True)
        alias.unlink()
        os.link(self.db, alias)
        with self.assertRaises(PermissionError):
            Index(read_only=True)
        alias.unlink()
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = Path(str(self.db) + suffix)
            sidecar.symlink_to(self.home / "absent")
            with self.assertRaises(PermissionError):
                Index(read_only=True)
            self.assertTrue(sidecar.is_symlink())
            sidecar.unlink()

    @unittest.skipUnless(os.name == "posix", "POSIX permissions only")
    def test_revoked_file_read_access_invalidates_old_analysis_on_refresh(self):
        source = self.home / "module.py"
        source.write_text("import json")
        with Index() as index:
            index.scan(self.home)
            index.enrich()
            self.assertTrue(index.relations(source))
            source.chmod(0)
            self.addCleanup(source.chmod, 0o600)
            if os.access(source, os.R_OK):
                self.skipTest("process can read files with mode 000")
            index.scan(self.home, paths=[source])
            result = index.enrich()
            self.assertEqual(result["bytes_read"], 0)
            self.assertEqual(result["error"], 1)
            self.assertFalse(index.relations(source))
            self.assertEqual(index.get(source)["details"]["symbols"], [])

    @unittest.skipUnless(os.name == "posix", "POSIX permissions only")
    def test_database_wal_and_shm_are_private_even_with_permissive_umask(self):
        old = os.umask(0)
        try:
            with Index() as index:
                index.scan(self.home)
                self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o700)
                for suffix in ("", "-wal", "-shm"):
                    self.assertEqual(stat.S_IMODE(os.stat(str(self.db) + suffix).st_mode), 0o600)
            self.state.chmod(0o755)
            self.db.chmod(0o644)
            with Index() as index:
                self.assertEqual(index.status()["nodes"], 1)
                self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o700)
                self.assertEqual(stat.S_IMODE(self.db.stat().st_mode), 0o600)
            custom = self.home / "custom"
            custom.mkdir(mode=0o755)
            with Index(custom / "db") as index:
                self.assertEqual(stat.S_IMODE(custom.stat().st_mode), 0o755)
                self.assertEqual(stat.S_IMODE(os.stat(index.path).st_mode), 0o600)
        finally:
            os.umask(old)

    @unittest.skipUnless(os.name == "posix", "POSIX ownership only")
    def test_state_with_different_owner_is_rejected(self):
        self.state.mkdir()
        with patch("os.getuid", return_value=self.state.stat().st_uid + 1):
            with self.assertRaises(PermissionError):
                Index()
        self.assertFalse(self.db.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX permissions only")
    def test_invalid_database_does_not_change_permissions(self):
        executable = self.home / "script"
        executable.write_text("#!/bin/sh\necho hello\n")
        executable.chmod(0o755)
        with self.assertRaises(sqlite3.DatabaseError):
            Index(executable)
        self.assertEqual(stat.S_IMODE(executable.stat().st_mode), 0o755)

    @unittest.skipUnless(os.name == "posix", "POSIX link permissions")
    def test_state_links_do_not_change_target_permissions(self):
        other = self.home / "other"
        other.mkdir()
        other.chmod(0o755)
        self.state.symlink_to(other, target_is_directory=True)
        with self.assertRaises(PermissionError):
            Index()
        self.assertEqual(stat.S_IMODE(other.stat().st_mode), 0o755)
        self.state.unlink()
        self.state.mkdir()
        target = other / "file"
        target.write_text("unchanged")
        target.chmod(0o644)
        for suffix in ("", "-shm", "-wal", "-journal"):
            link = Path(str(self.db) + suffix)
            link.symlink_to(target)
            with self.assertRaises(PermissionError):
                Index()
            link.unlink()
        os.link(target, self.db)
        with self.assertRaises(PermissionError):
            Index()
        self.assertEqual(target.read_text(), "unchanged")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)

    def test_read_only_snapshot_pins_one_generation_across_a_commit(self):
        root = self.home / "files"
        root.mkdir()
        source = root / "file.py"
        source.write_text("import os")
        with Index(self.home / "a #%.sqlite") as writer:
            writer.scan(root)
            with Index(writer.path, read_only=True) as reader:
                with self.assertRaises(sqlite3.OperationalError):
                    reader.db.execute("DELETE FROM nodes")
                with reader._snapshot():
                    self.assertEqual(reader.get(source)["generation"], 1)
                    source.unlink()
                    writer.scan(root)
                    self.assertEqual(reader.context(root)["generation"], 1)
                    self.assertEqual(reader.search("file.py")[0]["path"], canonical(source))
                self.assertIsNone(reader.get(source))
                self.assertEqual(reader.status()["roots"][0]["generation"], 2)
