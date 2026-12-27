"""Code search is path-sensitive and only uses checkpoint data."""

import os
from pathlib import Path
import tempfile
import unittest

from filegnos import Index
from filegnos.core import canonical


class CodeContextTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base / "mono_%"
        self.root.mkdir()
        self.index = Index(base / "index.sqlite")
        self.addCleanup(self.index.close)

    def write(self, name, text=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_monorepo_hardlink_retains_distinct_membership(self):
        self.write(".git")
        root_manifest = self.write("pyproject.toml")
        nested_manifest = self.write("packages/nested/pyproject.toml")
        code = self.write("packages/nested/src/pkg.py", "import json\nclass Example: pass\n")
        self.write("custom-env/pyvenv.cfg")
        dependency = self.root / "custom-env/Lib/site-packages/pkg.py"
        dependency.parent.mkdir(parents=True)
        try:
            os.link(code, dependency)
        except (OSError, NotImplementedError):
            self.skipTest("hardlink creation unavailable")
        self.write(".cache/pkg.py")
        self.write("packages/nested/node_modules/pkg/x.js")
        self.write("packages/nested/logo.jpg")
        self.write("packages/nested/external/.git")
        self.write("packages/nested/external/src.py")
        self.index.scan(self.root)
        self.index.enrich()
        before = self.index.status()
        own = self.index.search(repository=self.root, manifest=nested_manifest,
                                dependency=False, cache=False, venv=False, language="python")
        self.assertEqual([row["path"] for row in own], [canonical(code)])
        self.assertEqual(own[0]["repository"], canonical(self.root))
        external = self.index.search(language="python", dependency=True, venv=True)
        self.assertEqual([row["path"] for row in external], [canonical(dependency)])
        self.assertEqual(external[0]["manifest"], canonical(root_manifest))
        self.assertEqual(external[0]["ino"], own[0]["ino"])
        self.assertEqual(self.index.search(language="javascript", dependency=True)[0]["name"], "x.js")
        self.assertEqual(self.index.search(language="python", cache=True)[0]["name"], "pkg.py")
        image = self.index.get(self.root / "packages/nested/logo.jpg")
        self.assertIsNone(image["language"])
        self.assertEqual(image["manifest"], canonical(nested_manifest))
        self.assertEqual(image["category"], "image")
        self.assertEqual(self.index.status(), before)

    def test_summary_counts_filtered_ast_before_paging(self):
        self.write("ok.py", "import os\nclass A: pass\n")
        self.write("bad.py", "def !!!\n")
        self.write("large.pyi", "#" * 200)
        self.write("web.ts")
        self.write(".venv/noise.py")
        self.index.scan(self.root)
        pending = self.index.search(venv=False, category="source", summary=True)
        self.assertEqual(pending["summary"]["ast"]["pending"], 3)
        self.index.enrich(max_bytes=64)
        result = self.index.search(venv=False, category="source", limit=1, offset=1, summary=True)
        self.assertEqual(len(result["nodes"]), 1)
        self.assertEqual(result["nodes"], self.index.search(venv=False, category="source")[1:2])
        self.assertEqual(result["summary"], {
            "matches": 4, "sources": 4, "ast": {
                "eligible": 3, "parsed": 1, "truncated": 0, "symbols": 1,
                "relations": 1, "pending": 0, "stale": 0, "skipped": 1, "error": 1,
            },
        })
        beyond = self.index.search(venv=False, category="source", offset=40, summary=True)
        self.assertEqual(beyond["nodes"], [])
        self.assertEqual(beyond["summary"], result["summary"])

    def test_manifest_ties_and_markers_follow_checkpoint_only(self):
        first = self.write("src/package.json", "{}")
        second = self.write("src/pyproject.toml")
        venv = self.write("src/pyvenv.cfg")
        code = self.write("src/inner/main.py")
        self.index.scan(self.root)
        first.unlink()
        venv.unlink()
        self.assertTrue(self.index.get(code)["venv"])
        self.assertEqual(self.index.search(manifest=first, language="python")[0]["path"], canonical(code))
        self.assertEqual(self.index.search(manifest=second), [])
        self.index.scan(self.root, paths=[first])
        self.assertFalse(self.index.get(code)["venv"])
        self.assertEqual(self.index.get(code)["manifest"], canonical(second))
        self.assertEqual(self.index.search(manifest=first), [])

    def test_truncated_ast_and_script_language(self):
        self.write("large.py", "import os\n" * 520)
        self.write("launcher.js", "#!/usr/bin/env node\n")
        self.index.scan(self.root)
        self.index.enrich()
        summary = self.index.search(summary=True)["summary"]
        self.assertEqual(summary["sources"], 2)
        self.assertEqual(summary["ast"]["truncated"], 1)
        self.assertEqual(summary["ast"]["parsed"], 1)
        script = self.index.search(language="javascript")[0]
        self.assertEqual(script["language"], "javascript")
        self.assertEqual(script["category"], "program_candidate")

    def test_ollama_manifest_is_not_a_project_boundary(self):
        project = self.write("pyproject.toml")
        tag = self.write("models/manifests/registry.example/team/model/latest", '{"layers":[]}')
        self.index.scan(self.root)
        self.index.enrich()
        node = self.index.get(tag)
        self.assertEqual(node["format"], "ollama")
        self.assertEqual(node["manifest"], canonical(project))

    def test_filter_types(self):
        for key in ("venv", "cache", "dependency", "summary", "language"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.index.search(**{key: 1})
