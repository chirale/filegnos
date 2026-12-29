"""Offline library integrity and project-document navigation contracts."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from filegnos_tui.library import Article, ImageCredit, engine_article_id, load_articles, producer_for


CONTENT = Path(__file__).parent / "filegnos_tui/content"


class LibraryTests(unittest.TestCase):
    def test_engine_producers_are_attributed_to_the_exact_dossier(self):
        articles = {article.id: article for article in load_articles()}
        for engine in ("llama.cpp", "ollama", "vllm", "mlx_lm", "unsloth", "dwarfstar",
                       "omlx", "opencode", "splash", "whisper.cpp"):
            with self.subTest(engine=engine):
                article = articles[engine_article_id(engine)]
                self.assertTrue(article.producer)
                self.assertIn(article.producer, article.body)
                self.assertEqual(producer_for({"engine": engine}, articles), (article.producer, "Library"))
        self.assertEqual(engine_article_id("LLAMA.cpp"), "engines/llama-cpp")
        self.assertEqual(engine_article_id("mlx_lm"), "engines/mlx-lm")
        self.assertEqual(producer_for({"engine": "llama"}, articles), ("—", "—"))
        self.assertEqual(producer_for({}, articles), ("—", "—"))

    def test_engine_package_credit_overrides_library_attribution(self):
        articles = {article.id: article for article in load_articles()}
        row = {"engine": "opencode", "producer": "CLI distributor"}
        self.assertEqual(producer_for(row, articles), ("CLI distributor", "Metadata"))
        for missing in (None, "", "  ", "unknown", "—"):
            row["producer"] = missing
            self.assertEqual(producer_for(row, articles), ("Anomaly", "Library"))
        self.assertEqual(producer_for(row, {}), ("—", "—"))

    def test_curated_articles_have_sources_portraits_and_valid_related_links(self):
        articles = load_articles()
        by_id = {article.id: article for article in articles}
        self.assertEqual(len(by_id), len(articles))
        curated = [a for a in articles if a.section != "Project"]
        self.assertEqual(len(curated), 73)
        self.assertEqual(len({a.portrait_image for a in curated}), 72)
        self.assertIn("people/geoffrey-hinton", by_id)
        self.assertIn("concepts/transformers", by_id)
        self.assertIn("engines/llama-cpp", by_id)
        for article in articles:
            if article.section == "Project":
                self.assertEqual(article.portrait_copyright, ())
                continue
            with self.subTest(article=article.id):
                self.assertRegex(article.body, r"\]\(https://")
                self.assertTrue(article.title)
                self.assertTrue(article.summary)
                self.assertRegex(article.portrait_image, r"^content/portraits/[a-z0-9_-]+\.png$")
                self.assertTrue(article.portrait_caption.endswith("*"))
                self.assertTrue(article.portrait_copyright)
                self.assertNotIn("Image copyright", article.body)
                self.assertLessEqual(max(map(len, article.portrait.splitlines()), default=0), 30)
                for related in article.related:
                    self.assertIn(related, by_id)
                    self.assertIn(f"](article:{related})", article.body)
                for link in re.findall(r"\]\(article:([^\)#]+)", article.body):
                    self.assertIn(link, by_id)
        for identifier in ("engines/llama-cpp", "people/georgi-gerganov"):
            article = by_id[identifier]
            self.assertEqual(article.portrait, "")
            self.assertEqual(article.portrait_image, f"content/portraits/{identifier.split('/')[-1]}.png")
            self.assertIn("Georgi Gerganov", article.body)
        self.assertFalse((CONTENT / "portraits/gerganov.txt").exists())
        self.assertIn("Editorial icon", by_id["engines/vllm"].portrait)

    def test_splash_dossier_identifies_inco_engine_and_official_sources(self):
        article = next(article for article in load_articles() if article.id == "engines/splash")
        self.assertEqual(article.title, "Splash")
        self.assertIn("Inco AI", article.summary)
        for feature in ("Apple silicon", "Inco AI team", "Metal", "speculative decoding",
                        "OpenAI-compatible", "Anthropic Messages", "splash serve"):
            self.assertIn(feature, article.body)
        self.assertIn("](https://github.com/incoai/splash#readme)", article.body)
        self.assertIn("](https://inco.ai/blog/splash/)", article.body)
        self.assertNotIn("ambiguous", article.body)
        self.assertNotIn("unclassified", article.body)
        self.assertIn("concepts/inference", article.related)
        self.assertIn("Editorial icon", article.portrait)
        self.assertEqual(article.portrait_image, "content/portraits/splash.png")
        self.assertTrue(article.portrait_copyright)

    def test_library_import_does_not_load_ui_server_or_database(self):
        script = (
            "import sys; from filegnos_tui.library import load_articles; load_articles(); "
            "assert not any(k == 'textual' or k.startswith('textual.') or "
            "k == 'filegnos' or k.startswith('filegnos.') or k == 'sqlite3' or "
            "k == 'PIL' or k.startswith('PIL.') or k == 'textual_image' or k.startswith('textual_image.') "
            "for k in sys.modules)"
        )
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                                cwd=Path(__file__).parent, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_portrait_fields_preserve_existing_positional_article_api(self):
        article = Article("id", "Title", "People", "Summary", "Body", "Legacy art", ("other",), "Source")
        self.assertEqual(article.portrait, "Legacy art")
        self.assertEqual(article.related, ("other",))
        self.assertEqual(article.source, "Source")
        self.assertEqual(article.portrait_image, "")
        self.assertEqual(article.portrait_caption, "")
        self.assertEqual(article.portrait_copyright, ())
        self.assertEqual(article.portrait_generation, ())

    def test_portrait_resources_are_optional_shared_and_package_relative(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "filegnos_tui"
            content = package / "content"
            portraits = content / "portraits"
            portraits.mkdir(parents=True)
            catalog = [dict(id="people/creator", title="Creator", section="People", summary="A creator",
                            file="person.md", portrait="creator", related=["engines/tool"],
                            portrait_caption="A creator at work."),
                       dict(id="engines/tool", title="Tool", section="Engines", summary="An engine",
                            file="engine.md", portrait="creator", related=["people/creator"],
                            portrait_caption="A creator at work.")]
            (content / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
            (content / "person.md").write_text("# Creator\n[Tool](../engines/tool)", encoding="utf-8")
            (content / "engine.md").write_text("# Tool", encoding="utf-8")
            (portraits / "creator.txt").write_text("LEGACY ART\n", encoding="utf-8")
            with mock.patch("filegnos_tui.library.files", return_value=package), \
                    mock.patch("filegnos_tui.library.__file__", str(package / "library.py")):
                before = load_articles()
                self.assertTrue(all(article.portrait == "LEGACY ART" for article in before))
                self.assertTrue(all(article.portrait_image == "" for article in before))
                self.assertTrue(all(article.portrait_caption == "" for article in before))
                self.assertTrue(all(article.portrait_copyright == () for article in before))
                # The loader only resolves resources. PNG decoding/validation is
                # the optional renderer's responsibility, not a library import.
                (portraits / "creator.png").write_bytes(b"not decoded by the metadata loader")
                after = load_articles()
                self.assertTrue(all(article.portrait_image == "content/portraits/creator.png" for article in after))
                self.assertTrue(all(article.portrait_caption == "A creator at work." for article in after))
                self.assertTrue(all(article.portrait_copyright == () for article in after))
                self.assertEqual([article.body for article in before], [article.body for article in after])
                self.assertIn("](article:engines/tool)", after[0].body)
                (portraits / "creator.txt").unlink()
                image_only = load_articles()
                self.assertTrue(all(article.portrait == "" for article in image_only))
                self.assertTrue(all(article.portrait_image for article in image_only))

    def assert_credit_rows(self, article, source):
        rows = article.portrait_copyright
        self.assertIsInstance(rows, tuple)
        self.assertTrue(rows)
        self.assertEqual(article.portrait_caption, source["caption"] + "*")
        for row in rows:
            self.assertTrue(row.label.strip())
            self.assertTrue(row.value.strip())
            self.assertIsInstance(row.url, str)
            if row.url:
                self.assertRegex(row.url, r"^https?://")
        for field, label in (("title", "Original work"), ("author", "Creator"), ("date", "Date"),
                             ("copyright_notice", "Copyright"), ("source_edits", "Source edits"),
                             ("source_notes", "Notes"), ("changes", "Adaptation")):
            if source.get(field):
                self.assertIn(ImageCredit(label, source[field]), rows)
        for link in source["source_links"]:
            self.assertIn(ImageCredit("Source", link["label"], link["url"]), rows)
        rights = source["rights_status"]
        label = {"cc-by": "License", "cc0": "CC0", "public-domain": "Public domain"}[rights]
        self.assertIn(ImageCredit(label, source["license_name"], source["license_url"]), rows)
        if rights in {"cc-by", "cc0"}:
            self.assertIn(source["license_url"].rstrip("/") + "/legalcode", {r.url for r in rows})
        attribution = next(row.value for row in rows if row.label == "Attribution")
        self.assertEqual("Attribution is required" in attribution, rights == "cc-by")
        self.assertNotIn("Image copyright", article.body)
        self.assertNotIn(source["changes"], article.body)
        self.assertNotIn(source["changes"].casefold(), article.search_text)

    def test_shared_attribution_stays_separate_from_article_and_falls_back_to_text(self):
        registry = json.loads((CONTENT / "portrait-sources.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "filegnos_tui"
            content = package / "content"
            portraits = content / "portraits"
            portraits.mkdir(parents=True)
            catalog = [dict(id="people/creator", title="Creator", section="People", summary="Creator",
                            file="person.md", portrait="hinton", related=["engines/tool"]),
                       dict(id="engines/tool", title="Tool", section="Engines", summary="Engine",
                            file="engine.md", portrait="hinton", portrait_fallback="legacy",
                            related=["people/creator"])]
            (content / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
            (content / "portrait-sources.json").write_text(json.dumps(registry), encoding="utf-8")
            (content / "person.md").write_text("# Creator\n[Tool](../engines/tool)", encoding="utf-8")
            (content / "engine.md").write_text("# Tool", encoding="utf-8")
            (portraits / "hinton.png").write_bytes(b"metadata loader does not decode PNGs")
            (portraits / "hinton.txt").write_text("CREATOR ART", encoding="utf-8")
            (portraits / "legacy.txt").write_text("TOOL ART", encoding="utf-8")
            with mock.patch("filegnos_tui.library.files", return_value=package), \
                    mock.patch("filegnos_tui.library.__file__", str(package / "library.py")):
                creator, tool = load_articles()
                self.assertEqual(creator.portrait_copyright, tool.portrait_copyright)
                self.assert_credit_rows(creator, registry["sources"]["hinton"])
                self.assertIn("[Tool](article:engines/tool)", creator.body)
                self.assertIn("## Continue reading", creator.body)
                (portraits / "hinton.png").unlink()
                without_png = load_articles()
                self.assertEqual([a.portrait for a in without_png], ["CREATOR ART", "TOOL ART"])
                self.assertEqual([a.body for a in without_png], [creator.body, tool.body])
                for article in without_png:
                    self.assertEqual((article.portrait_image, article.portrait_caption,
                                      article.portrait_copyright, article.portrait_generation),
                                     ("", "", (), ()))

    def test_public_domain_and_cc0_credits_distinguish_dedications_from_status(self):
        registry = json.loads((CONTENT / "portrait-sources.json").read_text(encoding="utf-8"))
        registry["sources"]["historical"] = {
            "caption": "Historical test portrait.", "title": "Public-domain test fixture",
            "author": "Test photographer", "rights_status": "public-domain",
            "license_name": "Fictional public-domain declaration for this unit test",
            "license_url": "", "source_links": [],
            "source_notes": "Synthetic provenance; not a clearance for a real photograph.",
            "source_edits": "Test source crop.", "changes": "Test grayscale adaptation.",
            "derivative_file": "historical.png", "original_file": "example.jpg",
            "original_sha256": "0" * 64,
        }
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "filegnos_tui"
            content = package / "content"
            portraits = content / "portraits"
            portraits.mkdir(parents=True)
            catalog = []
            for key in ("historical", "lecun", "bengio"):
                catalog.append(dict(id=key, title=key, section="People", summary=key,
                                    file=f"{key}.md", portrait=key))
                (content / f"{key}.md").write_text("# Biography", encoding="utf-8")
                (portraits / f"{key}.png").write_bytes(b"metadata only")
            (content / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
            (content / "portrait-sources.json").write_text(json.dumps(registry), encoding="utf-8")
            with mock.patch("filegnos_tui.library.files", return_value=package), \
                    mock.patch("filegnos_tui.library.__file__", str(package / "library.py")):
                for article in load_articles():
                    source = registry["sources"][article.id]
                    self.assert_credit_rows(article, source)
                    self.assertEqual(article.body, "# Biography")
                    rows = article.portrait_copyright
                    self.assertNotIn("License", {row.label for row in rows})
                    if article.id == "historical":
                        self.assertFalse(any(row.url for row in rows))

    def test_catalog_resources_sources_and_prompts_match_the_displayed_credits(self):
        catalog = json.loads((CONTENT / "catalog.json").read_text(encoding="utf-8"))
        sources = json.loads((CONTENT / "portrait-sources.json").read_text(encoding="utf-8"))["sources"]
        assets = json.loads((CONTENT / "portrait-prompts.json").read_text(encoding="utf-8"))["assets"]
        articles = {a.id: a for a in load_articles() if a.section != "Project"}
        files = {path.stem for path in (CONTENT / "portraits").glob("*.png")}
        self.assertEqual(set(sources), files)
        self.assertEqual({item["portrait"] for item in catalog}, files)
        self.assertEqual(len(files), 72)
        self.assertEqual(len({sha256(path.read_bytes()).digest()
                              for path in (CONTENT / "portraits").glob("*.png")}), len(files))
        portraits = {key for key, source in sources.items() if source["kind"] == "portrait"}
        self.assertEqual(portraits, {"hinton", "mccarthy", "fei", "sanfilippo", "lecun", "bengio",
                                     "aidan-gomez", "ilya-sutskever"})
        prompts = {asset["name"]: asset for asset in assets}
        self.assertEqual(len(assets), 8)
        self.assertEqual(set(prompts), portraits)
        self.assertEqual(len(files - portraits), 64)
        self.assertEqual(articles["engines/dwarfstar"].portrait_image,
                         articles["people/salvatore-sanfilippo"].portrait_image)
        self.assertEqual(articles["organizations/index"].portrait_image, "content/portraits/organizations.png")
        self.assertEqual(articles["organizations/deepseek"].portrait_image, "content/portraits/deepseek-org.png")
        self.assertEqual(articles["models/deepseek"].portrait_image, "content/portraits/deepseek.png")
        for item in catalog:
            key = item["portrait"]
            article = articles[item["id"]]
            source = sources[key]
            with self.subTest(article=article.id):
                expected_id = "people/salvatore-sanfilippo" if article.id == "engines/dwarfstar" else article.id
                self.assertEqual(source["card_id"], expected_id)
                self.assertNotIn("portrait_caption", item, "Captions belong in the source registry")
                self.assertEqual(article.portrait_image, f"content/portraits/{key}.png")
                self.assertEqual(article.image_kind, source["kind"])
                self.assertEqual(source["derivative_file"], key + ".png")
                self.assertRegex(source["original_sha256"], r"^[0-9a-f]{64}$")
                self.assertGreater(source["original_bytes"], 0)
                self.assertTrue(source["source_links"])
                if source["rights_status"] == "cc-by":
                    self.assertRegex(source["license_url"], r"^https://creativecommons\.org/licenses/by/[1-4]\.0/?$")
                self.assert_credit_rows(article, source)
                fallback = CONTENT / "portraits" / (item.get("portrait_fallback", key) + ".txt")
                if "portrait_fallback" in item or fallback.is_file():
                    self.assertEqual(article.portrait, fallback.read_text(encoding="utf-8").rstrip())
                generation = article.portrait_generation
                self.assertIsInstance(generation, tuple)
                self.assertIn(ImageCredit("PNG", source["derivative_file"]), generation)
                self.assertIn(ImageCredit("Original file", source["original_file"]), generation)
                self.assertIn(ImageCredit("Source SHA-256", source["original_sha256"]), generation)
                self.assertIn(ImageCredit("Treatment", source["changes"]), generation)
                method = next(row.value for row in generation if row.label == "Method")
                displayed = [row.value for row in generation if row.label == "Prompt"]
                if key in portraits:
                    self.assertIn("ImageGen", method)
                    asset = prompts[key]
                    self.assertEqual(asset["file"], article.portrait_image)
                    self.assertEqual(asset["source_sha256"], source["original_sha256"])
                    self.assertEqual(asset["source_file"], source["original_file"])
                    self.assertTrue(asset["prompt"].strip())
                    self.assertEqual(displayed, [asset["prompt"]])
                    self.assertNotIn(asset["prompt"].casefold(), article.search_text)
                else:
                    self.assertIn("Direct rendering", method)
                    self.assertEqual(displayed, [])

    def test_original_six_portraits_keep_their_credits_and_exact_license_versions(self):
        registry = json.loads((CONTENT / "portrait-sources.json").read_text(encoding="utf-8"))
        sources = registry["sources"]
        expected_rights = {"hinton": "cc-by", "mccarthy": "cc-by", "fei": "cc-by", "sanfilippo": "cc-by",
                           "lecun": "cc0", "bengio": "cc0"}
        for key, rights in expected_rights.items():
            source = sources[key]
            self.assertEqual(source["rights_status"], rights)
            with self.subTest(portrait=key):
                self.assertEqual(source["derivative_file"], f"{key}.png")
                self.assertRegex(source["original_file"], rf"^{key}-original\.(jpg|png)$")
                self.assertRegex(source["original_sha256"], r"^[0-9a-f]{64}$")
                self.assertEqual(len(source["original_dimensions"]), 2)
                self.assertGreater(source["original_bytes"], 0)
                self.assertIn("AI-assisted", source["changes"])
                self.assertNotIn("Original generated illustration", source["caption"])
                if key in {"lecun", "bengio"}:
                    self.assertEqual(source["license_url"], "https://creativecommons.org/publicdomain/zero/1.0/")
                else:
                    version = "3.0" if key == "sanfilippo" else "2.0"
                    self.assertEqual(source["license_url"], f"https://creativecommons.org/licenses/by/{version}/")
        self.assertEqual(sources["hinton"]["copyright_notice"], "©SPORTSFILE")
        self.assertEqual(sources["hinton"]["title"], "RCZ_1307")
        self.assertEqual(sources["hinton"]["commons_title"],
                         "Geoffrey Hinton - Collision 2023 - Centre Stage RCZ 1307 (cropped)")
        self.assertEqual(sources["fei"]["copyright_notice"], "© ITU/R.Farrell")

    def test_copyright_review_keeps_fei_credit_and_turing_text_fallback(self):
        articles = {article.id: article for article in load_articles()}
        fei = articles["people/fei-fei-li"]
        values = {row.label: row.value for row in fei.portrait_copyright}
        self.assertEqual(values["Copyright"], "© ITU/R.Farrell")
        self.assertIn("AI for GOOD Global Summit", values["Original work"])
        turing = articles["people/alan-turing"]
        self.assertEqual(turing.portrait, (CONTENT / "portraits/turing.txt").read_text(encoding="utf-8").rstrip())
        self.assertEqual(turing.portrait_image, "content/portraits/alan-turing.png")
        self.assertTrue(turing.portrait_copyright)
        self.assertFalse((CONTENT / "portraits/turing.png").exists())

    def test_portrait_catalog_keys_cannot_escape_bundled_art_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "filegnos_tui"
            content = package / "content"
            content.mkdir(parents=True)
            (content / "article.md").write_text("# Article", encoding="utf-8")
            (content / "outside.png").write_bytes(b"external asset")
            (content / "outside.txt").write_text("MUST NOT LOAD", encoding="utf-8")
            for key in ("../outside", "https://example.com/image", "file:///outside", "/outside",
                        "..\\outside", "outside.png", "bad\0name", 42):
                with self.subTest(key=key):
                    (content / "catalog.json").write_text(json.dumps([
                        dict(id="article", title="Article", section="People", summary="Summary",
                             file="article.md", portrait=key),
                        dict(id="fallback", title="Fallback", section="People", summary="Summary",
                             file="article.md", portrait="safe", portrait_fallback=key)]), encoding="utf-8")
                    with mock.patch("filegnos_tui.library.files", return_value=package), \
                            mock.patch("filegnos_tui.library.__file__", str(package / "library.py")):
                        article, fallback = load_articles()
                    self.assertEqual((article.portrait, article.portrait_image, article.portrait_caption), ("", "", ""))
                    self.assertEqual(fallback.portrait, "")

    def test_external_markdown_does_not_supply_portrait_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "REFERENCE.md").write_text(
                "# User reference\nportrait: nearby\n![Picture](nearby.png)\n"
                "![Remote](https://example.com/image.png)", encoding="utf-8")
            (root / "nearby.png").write_bytes(b"not a bundled portrait")
            article = next(article for article in load_articles(root) if article.section == "Project")
            self.assertEqual(article.portrait_image, "")
            self.assertEqual(article.portrait_caption, "")
            self.assertEqual(article.portrait_copyright, ())
            self.assertEqual(article.portrait_generation, ())
            self.assertIn("![Picture](nearby.png)", article.body)

    def test_relative_links_keep_nested_documents_with_duplicate_basenames_distinct(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            (root / "README.md").write_text(
                '# Main\n[Root guide](guide.md)\n[Nested guide](docs/guide.md#details)\n'
                '[Online](https://example.com/guide.md)\n[Missing](missing.md)\n'
                '[Reference][guide]\n\n[guide]: docs/guide.md "A title"\n'
                '```md\n[Example](docs/guide.md)\n```\n', encoding="utf-8")
            (root / "guide.md").write_text("# Root guide\n[Main](README.md)", encoding="utf-8")
            (root / "docs" / "guide.md").write_text(
                '# Nested guide\n[Main](../README.md)\n[Same page](#details)\n## Details\n', encoding="utf-8")
            articles = {a.id: a for a in load_articles(root)}
            self.assertEqual(articles["project/guide.md"].title, "Root guide")
            self.assertEqual(articles["project/docs/guide.md"].title, "Nested guide")
            main = articles["project/README.md"].body
            self.assertIn("[Root guide](article:project/guide.md)", main)
            self.assertIn("[Nested guide](article:project/docs/guide.md#details)", main)
            self.assertIn('[guide]: article:project/docs/guide.md "A title"', main)
            self.assertIn("[Online](https://example.com/guide.md)", main)
            self.assertIn("[Missing](missing.md)", main)
            self.assertIn("```md\n[Example](docs/guide.md)\n```", main.replace("\r\n", "\n"))
            self.assertIn("[Main](article:project/README.md)", articles["project/docs/guide.md"].body)
            self.assertIn("[Same page](#details)", articles["project/docs/guide.md"].body)
            self.assertEqual(articles["project/README.md"].source, "Project documentation · README.md")
            self.assertEqual(articles["project/docs/guide.md"].source, "Project documentation · docs/guide.md")
            self.assertFalse(any(str(root) in a.source for a in articles.values()))

    def test_explicit_docs_replace_project_docs_and_do_not_walk_other_directories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            (root / "docs" / "deeper").mkdir()
            (root / "other").mkdir()
            (root / "REFERENCE.md").write_text("# Custom reference", encoding="utf-8")
            (root / "docs" / "guide.md").write_text("# Guide", encoding="utf-8")
            (root / "docs" / "deeper" / "hidden.md").write_text("# Hidden", encoding="utf-8")
            (root / "other" / "hidden.md").write_text("# Hidden", encoding="utf-8")
            articles = load_articles(root)
            self.assertEqual({a.id for a in articles if a.section == "Project"},
                             {"project/REFERENCE.md", "project/docs/guide.md"})
            self.assertIn("people/geoffrey-hinton", {a.id for a in articles})

    def test_invalid_docs_directory_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "README.md"
            file.write_text("# Not a directory", encoding="utf-8")
            for path in (root / "missing", file):
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Documentation directory"):
                    load_articles(path)

    def test_document_size_and_count_are_bounded(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "a.md").write_text("# Small", encoding="utf-8")
            (root / "b.md").write_text("# Large\n" + "x" * 100, encoding="utf-8")
            (root / "c.md").write_text("# Third", encoding="utf-8")
            with mock.patch("filegnos_tui.library._MAX_DOCUMENT_BYTES", 32):
                self.assertEqual({a.id for a in load_articles(root) if a.section == "Project"},
                                 {"project/a.md", "project/c.md"})
            with mock.patch("filegnos_tui.library._MAX_DOCUMENTS", 1):
                self.assertEqual({a.id for a in load_articles(root) if a.section == "Project"},
                                 {"project/a.md"})

    def test_invalid_utf8_and_bom_do_not_crash_document_reader(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "notes.md").write_bytes(b"\xef\xbb\xbf# Notes\n\xff")
            article = next(a for a in load_articles(root) if a.section == "Project")
            self.assertEqual(article.title, "Notes")
            self.assertIn("\ufffd", article.body)

    def test_symlinks_outside_chosen_docs_directory_are_not_loaded(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "chosen"
            root.mkdir()
            outside = base / "outside.md"
            outside.write_text("# Outside", encoding="utf-8")
            try:
                (root / "linked.md").symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"Symlink creation unavailable: {exc}")
            self.assertFalse(any(a.section == "Project" for a in load_articles(root)))

    def test_bundled_resources_preserve_project_docs_hierarchy(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "filegnos_tui"
            content = package / "content"
            project = content / "project"
            (project / "docs").mkdir(parents=True)
            (content / "catalog.json").write_text(json.dumps([]), encoding="utf-8")
            (project / "README.md").write_text("# Main\n[Guide](docs/guide.md)", encoding="utf-8")
            (project / "docs" / "guide.md").write_text("# Guide\n[Main](../README.md)", encoding="utf-8")
            with mock.patch("filegnos_tui.library.files", return_value=package):
                articles = {a.id: a for a in load_articles()}
            self.assertEqual(set(articles), {"project/README.md", "project/docs/guide.md"})
            self.assertIn("](article:project/docs/guide.md)", articles["project/README.md"].body)
            self.assertIn("Bundled project documentation", articles["project/docs/guide.md"].source)

    def test_checkout_discovery_requires_both_project_markers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            package = root / "filegnos_tui"
            (package / "content").mkdir(parents=True)
            (package / "content" / "catalog.json").write_text("[]", encoding="utf-8")
            (root / "README.md").write_text("# Checkout", encoding="utf-8")
            with mock.patch("filegnos_tui.library.files", return_value=package), \
                    mock.patch("filegnos_tui.library.__file__", str(package / "library.py")):
                self.assertEqual(load_articles(), [])
                (root / "pyproject.toml").touch()
                self.assertEqual(load_articles(), [])
                (root / "filegnos").mkdir()
                self.assertEqual([a.id for a in load_articles()], ["project/README.md"])


if __name__ == "__main__":
    unittest.main()
