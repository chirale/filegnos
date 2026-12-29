"""Inference components are checkpoint context, never a compatibility test."""

import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from filegnos import Index, engines
from filegnos.core import canonical
from filegnos.engine_catalog import identify, legacy_candidates


class EngineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base / "root"
        self.index = Index(base / "index.sqlite")
        self.addCleanup(self.index.close)

    def write(self, name, data=b"\x7fELF\x02\x01\x01\x00"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_grouped_commands_prioritize_runtimes_across_pages(self):
        for item in ("a/opencode.exe", "b/unsloth.exe", "c/ollama.exe",
                     "d/llama-server.exe", "e/llama-cli.exe", "f/ollama.exe"):
            self.write(item)
        self.index.scan(self.root)
        self.assertEqual(self.index.engines(limit=1)[0]["engine"], "opencode")

        def page(offset):
            return engines.commands(self.index.db, 2, offset, grouped=True)

        rows = page(0) + page(2) + page(4)
        self.assertEqual([r["engine"] for r in rows],
                         ["llama.cpp", "llama.cpp", "ollama", "ollama", "unsloth", "opencode"])
        self.assertEqual([r["role"] for r in rows[:2]], ["cli", "server"])
        self.assertLess(rows[2]["path"], rows[3]["path"])
        with self.assertRaises(ValueError):
            engines.commands(self.index.db, 1, 0, grouped="false")

    def test_package_metadata_is_saved_and_specific_to_the_command(self):
        program = self.write("cli/bin/opencode.exe")
        package = self.write("cli/package.json", json.dumps({
            "name": "@opencode/cli", "version": "2.0.4", "author": {"name": "Example Studio"},
        }).encode())
        self.write("wrong/bin/opencode.exe")
        self.write("wrong/package.json", b'{"name":"unrelated","author":"Someone Else","version":"5"}')
        self.index.scan(self.root)
        before = self.index.engines()
        self.assertNotIn("producer", before[0])
        self.index.enrich()
        package.unlink()
        with patch("os.lstat", side_effect=AssertionError("query read the filesystem")):
            row, unrelated = self.index.engines()
            context = self.index.get(program)["engine_context"]
            for key, value in {"version": "2.0.4", "producer": "Example Studio",
                               "metadata_path": canonical(package)}.items():
                self.assertEqual(row[key], value)
                self.assertEqual(context[key], value)
                self.assertNotIn(key, unrelated)
            self.assertIn("package:package.json", row["evidence"])
        self.index.scan(self.root)
        self.assertNotIn("producer", self.index.engines()[0])

    def test_declared_python_metadata_includes_version_and_author_names(self):
        self.write("env/bin/unsloth.exe", b"#!/usr/bin/env python\n")
        metadata = self.write("env/lib/python3.13/site-packages/unsloth-2026.1.dist-info/METADATA",
                              b"Name: unsloth\nVersion: 2026.1\nAuthor: Example <private@example.test>\n\nbody text\n")
        self.write("other/pyproject.toml", b'[project]\nname="mlx-lm"\nversion="1"\n'
                   b'authors=[{name="Team A"}, {name="Team B"}]\n')
        self.write("other/MLX_LM.Server.EXE")
        self.index.scan(self.root)
        self.index.enrich(limit=2)
        distribution, project = self.index.engines()
        self.assertEqual(distribution["producer"], "Example")
        self.assertEqual(distribution["version"], "2026.1")
        self.assertNotIn("private@", str(self.index.get(metadata)))
        self.assertEqual(project["producer"], "Team A, Team B")
        self.assertEqual(project["version"], "1")

    def test_old_index_promotes_pending_packages_below_explicit_interest(self):
        self.write("bin/opencode.exe")
        package = self.write("package.json", b'{"name":"opencode","author":"Studio"}')
        other = self.write("unrelated.txt", b"other")
        self.index.scan(self.root)
        self.index.prioritize(other)
        with self.index.db:
            self.index.db.execute("DELETE FROM settings WHERE key='engine_package_priority'")
            self.index.db.execute("UPDATE nodes SET interest_ns=0 WHERE path=?", (canonical(package),))
        with Index(self.index.path) as upgraded:
            upgraded.enrich(limit=1)
            self.assertEqual(upgraded.get(other)["semantic_status"], "ready")
            self.assertNotIn("producer", upgraded.engines()[0])
            upgraded.enrich(limit=1)
            self.assertEqual(upgraded.engines()[0]["producer"], "Studio")

    def test_old_ready_engine_manifest_gets_one_targeted_refresh(self):
        self.write("bin/opencode.exe")
        package = self.write("package.json", b'{"name":"opencode","author":"Studio"}')
        other = self.write("pyproject.toml", b'[project]\nname="unrelated"')
        self.index.scan(self.root)
        self.index.enrich()
        with self.index.db:
            self.index.db.execute("DELETE FROM settings WHERE key='engine_package_priority'")
            self.index.db.execute("""UPDATE nodes SET details=json_remove(details,'$.metadata.producer')
                                      WHERE path=?""", (canonical(package),))
        with Index(self.index.path) as upgraded:
            self.assertEqual(upgraded.get(package)["semantic_status"], "pending")
            self.assertEqual(upgraded.get(other)["semantic_status"], "ready")
            self.assertEqual(upgraded.enrich()["processed"], 1)
            self.assertEqual(upgraded.engines()[0]["producer"], "Studio")
        with Index(self.index.path) as reopened:
            self.assertEqual(reopened.enrich()["processed"], 0)

    def test_commands_use_exact_names_and_distinguish_application_roles(self):
        names = {
            "ds4-server": ("dwarfstar", "server"),
            "ds4": ("dwarfstar", "cli"),
            "ds4-agent": ("dwarfstar", "agent"),
            "omlx-cli": ("omlx", "server"),
            "oMLX.app/Contents/MacOS/oMLX": ("omlx", "gui"),
            "omlx": ("omlx", "server"),
            "unsloth": ("unsloth", "server"),
            "opencode": ("opencode", "client"),
            "splash": ("splash", "cli"),
            "llama-server": ("llama.cpp", "server"),
            "mlx_lm.server_v2": ("mlx_lm", "server"),
            "mlx_lm.chat": ("mlx_lm", "cli"),
        }
        expected = {}
        for name, identity in names.items():
            path = self.write(name + (".exe" if os.name == "nt" else ""))
            path.chmod(0o755)
            expected[canonical(path)] = identity
        extra = self.write("elsewhere/MLX_LM.Server.EXE")
        expected[canonical(extra)] = ("mlx_lm", "server")
        for name in ("ds4-server-old", "omlx.bak", "mlx_lm.other", "llama-server.exe.old",
                     "splash-old", "splash.py", "splash.exe.old"):
            self.write(name).chmod(0o755)
            self.assertIsNone(identify(name))
        self.write("ollama/helper").chmod(0o755)
        self.write("excluded/bin/ollama.exe")
        if os.name != "nt":
            (self.root / "vllm").symlink_to(self.root / "ds4")
        self.index.scan(self.root, exclude=[self.root / "excluded"])

        for enriched in (False, True):
            if enriched:
                self.index.enrich()
            with patch("os.lstat", side_effect=AssertionError("query read the filesystem")):
                rows = self.index.engines()
                self.assertEqual([r["path"] for r in rows], sorted(expected))
                self.assertEqual(self.index.engines(limit=3, offset=2), rows[2:5])
                self.assertEqual(self.index.engines(offset=len(expected)), [])
                self.assertEqual({r["path"] for r in self.index.search(category="inference_engine_candidate")},
                                 {p for p, (_, role) in expected.items() if role in {"server", "cli"}})
                for row in rows:
                    node = self.index.get(row["path"])
                    self.assertEqual((row["engine"], row["role"]), expected[row["path"]])
                    self.assertEqual(node["engine_context"]["command_role"], row["role"])
                    self.assertEqual(row["runtime_compatibility"], "unknown")
                    self.assertNotIn("details", row)
                    self.assertTrue(row["evidence"])
                    for key in ("root", "kind", "mode", "size", "dev", "ino", "mtime_ns", "ctime_ns"):
                        self.assertEqual(row[key], node[key])
        for options in ({"limit": 0}, {"offset": -1}, {"limit": True}):
            with self.assertRaises(ValueError):
                self.index.engines(**options)

    def test_legacy_search_adapter_keeps_roles_and_deduplicates_paths(self):
        server = self.root / "ds4/unsloth"
        client = self.root / "opencode"
        other = self.root / "ds4/helper"
        gui = self.root / "oMLX.app/Contents/MacOS/omlx"
        llama = self.root / "llama-server"

        def search(query, *, category):
            candidates = {"inference_engine_candidate": [llama], "program": [server, other],
                          "program_candidate": [client, gui]}
            for path in candidates[category]:
                if query in str(path):
                    yield path, {"kind": "file", "path": str(path), "category": category}

        rows = list(legacy_candidates(search))
        self.assertEqual(len(rows), 4)
        self.assertEqual({p: (n["engine"], n["role"]) for p, n in rows}, {
            server: ("unsloth", "server"), client: ("opencode", "client"),
            llama: ("llama.cpp", "server"), gui: ("omlx", "gui")})
        self.assertTrue(all(n["runtime_compatibility"] == "unknown" for _, n in rows))

    def test_legacy_programs_are_visible_before_and_after_catalog_upgrade(self):
        server = self.write("ds4-server.exe")
        generic = self.write("omlx-cli.exe")
        stale_match = self.write("ollama.old")
        source = self.write("unrelated.py", b"import json\n")
        # Simulate the former stem-based classifier and a metadata-only addition.
        with patch("filegnos.semantic.is_engine", side_effect=lambda p: Path(p).stem == "ollama"):
            self.index.scan(self.root)
            self.index.enrich()
            generic.write_bytes(b"#!changed")
            self.index.scan(self.root)
        self.assertEqual(self.index.get(server)["category"], "program")
        self.assertEqual(self.index.get(generic)["category"], "program_candidate")
        self.assertEqual(self.index.get(stale_match)["category"], "inference_engine_candidate")
        with self.index.db:
            self.index.db.execute("DELETE FROM settings WHERE key='engine_catalog_version'")
        before = self.index.status()
        unrelated = self.index.get(source)
        expected = sorted([canonical(server), canonical(generic)])
        server.unlink()
        with Index(self.index.path, read_only=True) as reader:
            self.assertEqual([r["path"] for r in reader.engines()], expected)
        with Index(self.index.path) as upgraded:
            self.assertEqual([r["path"] for r in upgraded.engines()], expected)
            self.assertEqual(upgraded.get(server)["category"], "inference_engine_candidate")
            self.assertEqual(upgraded.get(server)["semantic_status"], "ready")
            self.assertEqual(upgraded.get(generic)["quick"]["category"], "inference_engine_candidate")
            self.assertEqual(upgraded.get(generic)["semantic_status"], "pending")
            self.assertEqual(upgraded.get(stale_match)["category"], "program")
            self.assertEqual(upgraded.get(source), unrelated)
            self.assertEqual(upgraded.status(), before)

    def test_splash_catalog_upgrade_reclassifies_saved_evidence_without_file_access(self):
        splash = self.write("splash.exe")
        unrelated = self.write("ordinary.exe")
        with patch("filegnos.semantic.is_engine", return_value=False):
            self.index.scan(self.root)
            self.index.enrich()
        self.assertEqual(self.index.get(splash)["category"], "program")
        with self.index.db:
            self.index.db.execute("UPDATE settings SET value='1' WHERE key='engine_catalog_version'")
        before = self.index.status()
        ordinary = self.index.get(unrelated)
        splash.unlink()
        with Index(self.index.path, read_only=True) as reader:
            self.assertEqual(reader.engines()[0]["role"], "cli")
            self.assertEqual(reader.get(splash)["category"], "program")
        with patch("filegnos.core.enrich_file", side_effect=AssertionError("unexpected extraction")):
            with Index(self.index.path) as upgraded:
                self.assertEqual(upgraded.get(splash)["category"], "inference_engine_candidate")
                self.assertEqual(upgraded.get(splash)["semantic_status"], "ready")
                self.assertEqual(upgraded.engines()[0]["runtime_compatibility"], "unknown")
                self.assertEqual(upgraded.get(unrelated), ordinary)
                self.assertEqual(upgraded.status(), before)
                self.assertEqual(upgraded.db.execute(
                    "SELECT value FROM settings WHERE key='engine_catalog_version'").fetchone()[0], "2")

    def test_installations_and_libraries_remain_distinct_from_programs(self):
        ollama = self.write("usr/bin/ollama")
        backend = self.write("usr/lib/ollama/cuda/libbackend.so.12.2")
        unrelated = self.write("usr/lib/ollama/helper")
        generic = self.write("usr/lib/libbackend.so")
        server = self.write("llama.cpp/build/bin/llama-server")
        self.write("other/build/bin/llama-server")
        library = self.write("llama.cpp/build/bin/libggml.so.0")
        self.index.scan(self.root)
        self.index.enrich()
        with patch("os.lstat", side_effect=AssertionError("query read the filesystem")):
            for program, component, directory, engine in (
                (ollama, backend, self.root / "usr/lib/ollama", "ollama"),
                (server, library, self.root / "llama.cpp/build", "llama.cpp"),
            ):
                executable = self.index.get(program)["engine_context"]
                installation = self.index.get(directory)["engine_context"]
                lib = self.index.get(component)
                self.assertEqual(lib["category"], "program")
                self.assertEqual(executable["role"], "executable")
                self.assertEqual(installation["role"], "installation")
                self.assertEqual(lib["engine_context"]["role"], "library")
                for context in (executable, installation, lib["engine_context"]):
                    self.assertEqual(context["engine"], engine)
                    self.assertEqual(context["installation"], canonical(program.parent.parent))
                    self.assertEqual(context["executables"], [canonical(program)])
                    self.assertEqual(context["runtime_compatibility"], "unknown")
                    self.assertTrue(context["evidence"])
            for item in (generic, unrelated, self.root / "usr"):
                self.assertNotIn("engine_context", self.index.get(item))
            found = self.index.search("libggml.so")[0]
            self.assertEqual(found["engine_context"], self.index.get(library)["engine_context"])

    def test_manifest_links_weights_to_store_without_assuming_runtime(self):
        data = b"GGUF" + struct.pack("<IQQ", 3, 10, 0)
        program = self.write("ollama/bin/ollama")
        store = self.root / "ollama/models"
        model = self.write("ollama/models/blobs/sha256-" + "a" * 64, data)
        other = self.write("elsewhere/blobs/sha256-" + "a" * 64, data)
        config = self.write("ollama/models/blobs/sha256-" + "b" * 64, b"{}")
        doc = {"config": {"digest": "sha256:" + "b" * 64},
               "layers": [{"mediaType": "application/vnd.ollama.image.model",
                           "digest": "sha256:" + "a" * 64}]}
        manifest = self.write("ollama/models/manifests/registry.example/team/pkg/tag",
                              json.dumps(doc).encode())
        self.index.scan(self.root)
        self.index.enrich()
        blob = self.index.get(model)["engine_context"]
        self.assertEqual(blob["role"], "weights_candidate")
        self.assertEqual(blob["engine"], "ollama")
        self.assertEqual(blob["store"], canonical(store))
        self.assertEqual(blob["executables"], [canonical(program)])
        self.assertEqual(blob["manifest_references"], [
            {"source": canonical(manifest), "role": "model", "digest": "sha256:" + "a" * 64}])
        self.assertEqual(blob["runtime_compatibility"], "unknown")
        self.assertEqual(self.index.get(manifest)["engine_context"]["role"], "manifest")
        self.assertEqual(self.index.get(config)["engine_context"]["role"], "layer")
        self.assertIsNone(self.index.get(other)["engine_context"]["engine"])
        manifest.unlink()
        self.index.scan(self.root, paths=[manifest])
        self.assertIsNone(self.index.get(model)["engine_context"]["engine"])

    def test_many_references_are_bounded_and_do_not_override_zero_tensors(self):
        data = b"GGUF" + struct.pack("<IQQ", 3, 0, 0)
        model = self.write("models/blobs/sha256-" + "a" * 64, data)
        doc = {"layers": [{"mediaType": "application/vnd.ollama.image.model",
                           "digest": "sha256:" + "a" * 64}]}
        for suffix in range(10):
            self.write(f"models/manifests/registry.example/team/pkg/tag{suffix}",
                       json.dumps(doc).encode())
        self.index.scan(self.root)
        self.index.enrich()
        context = self.index.get(model)["engine_context"]
        self.assertEqual(context["role"], "layer")
        self.assertIsNone(context["installation"])
        self.assertEqual(context["executables"], [])
        self.assertTrue(context["references_truncated"])
        self.assertEqual(len(context["manifest_references"]), 8)
