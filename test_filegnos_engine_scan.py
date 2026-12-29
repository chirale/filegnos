"""Local engine search respects caller-supplied roots and bounded coverage."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from filegnos.engine_scan import (command_directories, installation_directories, omlx_locations,
                                  scan_dwarfstar, scan_dwarfstar_roots)


class EngineScanTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def program(self, name, mode=0o700):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"#!/bin/sh\nexit 1\n")
        path.chmod(mode)
        return path

    def test_suggested_directories_use_absolute_path_and_known_locations(self):
        shim, system, local = omlx_locations(self.base, self.base / "system")
        self.assertEqual(shim, self.base / ".omlx/bin/omlx")
        self.assertEqual(system, self.base / "system/oMLX.app/Contents/MacOS/omlx-cli")
        self.assertEqual(local, self.base / "Applications/oMLX.app/Contents/MacOS/omlx-cli")
        with patch("filegnos.engine_scan.command_directories", return_value=[]) as lookup:
            list(installation_directories(self.base, ["relative", self.base / "bin"]))
        folders = lookup.call_args.args[0]
        self.assertIn(self.base / "bin", folders)
        self.assertIn(shim.parent, folders)
        self.assertIn(local.parent, folders)
        self.assertNotIn(Path("relative"), folders)

    def test_literal_directories_do_not_enumerate_or_open_files(self):
        path = self.program("bin/ds4-server")
        self.program("bin/omlx-cli")
        self.program("other/nested/unsloth")
        self.program("other/splash")
        with patch("os.scandir", side_effect=AssertionError("unexpected walk")), \
                patch("io.open", side_effect=AssertionError("unexpected read")):
            folders = [path.parent, path.parent, self.base / "other"]
            self.assertEqual(list(command_directories(folders)), [path.parent, self.base / "other"])

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks")
    def test_literal_launch_links_must_point_to_known_commands(self):
        folder = self.base / "bin"
        folder.mkdir()
        program = self.program("app/omlx-cli")
        (folder / "omlx").symlink_to(program)
        (folder / "ds4-server").symlink_to(self.program("unknown/wrapper"))
        (folder / "unsloth").symlink_to(self.base / "removed")
        self.assertEqual(list(command_directories([folder])), [program.parent])

    def test_roots_share_entry_budget_and_discard_partial_directories(self):
        first = self.program("one/ds4-server")
        second = self.program("two/ds4-server")
        self.program("two/ds4")
        third = self.program("three/ds4-server")
        report = scan_dwarfstar_roots([first.parent, second.parent, third.parent], max_entries=2)
        self.assertEqual(report["candidates"], [str(first)])
        self.assertTrue(report["truncated"])
        self.assertEqual(report["truncation_reasons"], ["entry_limit"])
        self.assertEqual(report["counts"]["directories_scanned"], 2)
        self.assertEqual(report["counts"]["candidates"], 1)

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks and permissions")
    def test_explicit_alias_resolves_once_without_following_external_links(self):
        target = self.program("tools/server")
        root = target.parent
        external = self.program("outside/ds4-server")
        internal = root / "ds4-server"
        internal.symlink_to(target)
        (root / "ds4-extra").symlink_to(external)
        (root / "shortcut").symlink_to(external.parent, target_is_directory=True)
        alias = self.base / "link"
        alias.symlink_to(root, target_is_directory=True)
        self.assertEqual(scan_dwarfstar(alias, detailed=True)["truncation_reasons"], ["root_symlink"])
        report = scan_dwarfstar_roots([alias, root])
        self.assertEqual(report["roots"], [{"path": str(alias), "resolved_path": str(root)}])
        self.assertEqual(report["candidates"], [str(internal)])
        self.assertFalse(report["truncated"])

    @unittest.skipUnless(os.name == "posix", "POSIX executable bits")
    def test_missing_permissions_are_reported_separately_and_bounded(self):
        good = self.program("tools/ds4-server")
        for number in range(22):
            self.program(f"tools/ds4-alt-{number}", mode=0o600)
        self.program("tools/ds4-server.cpp")
        self.program("tools/.hidden/ds4-server")
        report = scan_dwarfstar(good.parent, detailed=True)
        self.assertEqual(report["candidates"], [str(good)])
        self.assertEqual(report["counts"]["not_executable"], 22)
        self.assertEqual(len(report["not_executable"]), 20)
        self.assertEqual(report["not_executable_omitted"], 2)

    def test_depth_and_unreadable_directories_prevent_claiming_completeness(self):
        good = self.program("tools/ds4-server")
        self.program("tools/sub/ds4-server")
        report = scan_dwarfstar(good.parent, max_depth=0, detailed=True)
        self.assertEqual(report["candidates"], [str(good)])
        self.assertTrue(report["truncated"])
        self.assertEqual(report["truncation_reasons"], ["depth_limit"])
        with patch("os.scandir", side_effect=PermissionError):
            report = scan_dwarfstar(good.parent, detailed=True)
        self.assertEqual(report["candidates"], [])
        self.assertTrue(report["truncated"])
        self.assertEqual(report["truncation_reasons"], ["directory_unreadable"])
