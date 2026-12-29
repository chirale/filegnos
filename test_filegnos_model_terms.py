"""Model labels in the terminal inspector are explanations, not new evidence."""

import unittest

from filegnos.tensor_layout import _FILE_TYPES
from filegnos.semantic import _MODELS
from filegnos_tui.library import load_articles
from filegnos_tui.model_terms import model_family, quantization_explanation, variant_terms
from filegnos_tui.presentation import model_hash, search_table
from filegnos_tui.records import record_fields


class ModelTermsTests(unittest.TestCase):
    def test_release_name_and_architecture_link_independently(self):
        articles = {a.id: a for a in load_articles()}
        for name, family, code, architecture in (
            ("DeepSeek-R1-Distill-Qwen-7B", "deepseek", "qwen2", "qwen"),
            ("sample_gemma-4-16B-A2B-it", "gemma", "gemma4", "gemma"),
            ("Example-Qwen3.5-17B-Q4_K_M", "qwen", "qwen35", "qwen"),
            ("Qwen/Qwen3-VL-8B-Instruct", "qwen", "qwen3vl", "qwen"),
            ("meta-llama/Llama-3.1-8B", "llama", "llama", "llama"),
            ("Mixtral-8x7B-Instruct", "mistral", "llama", "llama"),
            ("Phi-4-mini-instruct", "phi", "phi3", "phi"),
            ("projector", None, "clip", "clip"),
            ("custom", None, "gemma3", "gemma"),
            ("Gemma 3 Example", "gemma", "unknown", None),
            ("llama.cpp", None, "qwen35experimental", None),
            ("Qwen/custom", None, "vision", None),
        ):
            with self.subTest(name=name, code=code):
                node = dict(path="/file", category="model", model_identity=dict(
                    model_name=name, architecture=code))
                fields = {f.title: f for f in record_fields(node, articles)}
                for title, value, key in (("Model", name, family), ("Architecture", code, architecture)):
                    field = fields[title]
                    self.assertEqual(field.value, value)
                    self.assertEqual(field.article, f"models/{key}" if key else "")
                    self.assertEqual(bool(field.link), bool(key))
                    if key and title == "Architecture":
                        self.assertEqual(field.anchor, "architecture")
                        self.assertIn("## Architecture", articles[field.article].body)

    def test_only_values_with_a_matching_dossier_get_a_family_link(self):
        for label in (None, {}, "", "llamafile", "eclipse", "notgemma", "myqwen3", "philosophy"):
            self.assertIsNone(model_family(label))
        node = dict(path="/file", category="model", engine_context={"engine": "ollama"},
                    model_identity=dict(model_name="Gemma 3", architecture="gemma3",
                                        variant="Instruct", role="adapter"))
        fields = {f.title: f for f in record_fields(node, {})}
        self.assertTrue(all(not fields[t].article for t in ("Model", "Architecture", "Store")))
        fields = {f.title: f for f in record_fields(node, {a.id: a for a in load_articles()})}
        self.assertEqual(fields["Store"].article, "engines/ollama")
        self.assertEqual(fields["Role"].article, "concepts/fine-tuning")
        self.assertEqual(fields["Variant"].article, "concepts/fine-tuning")

    def test_known_model_formats_and_variant_terms_link_to_bundled_articles(self):
        articles = {a.id: a for a in load_articles()}
        node = dict(path="/file", category="model", model_identity=dict(
            model_name="Example 16B A2B It Qat Q4_0", variant="it-qat-lora-moe-16B",
            quantization="IQ2_XXS"))
        for fmt in set(_MODELS.values()):
            fields = record_fields(dict(node, format=fmt), articles)
            by_title = {f.title.strip(): f for f in fields}
            self.assertEqual(by_title["Format"].article, "concepts/" + fmt)
            self.assertTrue(all(f.article in articles for f in fields if f.article))
            self.assertEqual(by_title["Variant · qat"].article, "concepts/qat")
            self.assertIn("IQ2_XXS", by_title["Quantization"].value)
            self.assertIn("Label only", by_title["Name · Q4_0"].value)
            self.assertFalse(any(f.title.strip() == "Name · Qat" for f in fields))
            self.assertEqual(len([f for f in fields if "Variant ·" in f.title]), 5)

    def test_only_a_current_whole_file_digest_can_populate_hash(self):
        comparison = {"tensor_sha256": "a" * 64}
        node = dict(path="/blobs/sha256-" + "b" * 64, category="model", semantic_status="ready",
                    details={"metadata": {"comparison": comparison}})
        self.assertEqual(model_hash(node), "")
        comparison["sha256"] = "c" * 12
        self.assertEqual(model_hash(node), "")
        comparison["sha256"] = "d" * 64
        labels, rows = search_table([node], "model")
        self.assertEqual(rows[0][labels.index("Hash")], "d" * 12)
        for state in ("pending", "stale"):
            self.assertEqual(model_hash(dict(node, semantic_status=state)), "")

    def test_mlx_is_a_declaration_and_never_replaces_the_container(self):
        articles = {a.id: a for a in load_articles()}
        node = dict(path="/sample.safetensors", category="model", format="safetensors",
                    model_identity={"role": "weights", "framework_claim": "mlx",
                                    "evidence": ["config:framework_claim:mlx"]},
                    details={"metadata": {"layout": {"tensor_count": 1234, "tensor_bytes": 2048}}})
        labels, rows = search_table([node], "model")
        self.assertEqual(rows[0][labels.index("Format")], "MLX · safetensors")
        fields = {f.title: f for f in record_fields(node, articles)}
        self.assertEqual(fields["Framework"].article, "concepts/mlx")
        self.assertIn("config.json", fields["Framework"].value)
        self.assertEqual(fields["Format"].article, "concepts/safetensors")
        self.assertEqual(fields["Role"].article, "concepts/model-weights")
        self.assertEqual(fields["Tensors"].article, "concepts/tensors")
        self.assertEqual(fields["Tensors"].value, "1,234")
        self.assertEqual(fields["Tensor data"].value, "2.0 KiB")
        stale = dict(node, semantic_status="stale")
        self.assertFalse({"Framework", "Tensors", "Tensor data"} & {f.title for f in record_fields(stale, articles)})
        self.assertEqual(search_table([stale], "model")[1][0][labels.index("Format")], "safetensors")

    def test_all_known_gguf_encodings_have_a_short_inline_gloss(self):
        for code in _FILE_TYPES.values():
            with self.subTest(code=code):
                gloss = quantization_explanation(code)
                self.assertTrue(gloss)
                self.assertNotIn(code, gloss)
                self.assertLessEqual(len(gloss), 80)
                self.assertEqual(variant_terms(code), [(code, gloss, "concepts/quantization")])
        self.assertIn("4-bit", quantization_explanation("q4-k-m"))
        self.assertIn("medium", quantization_explanation("Q4_K_M"))
        self.assertIn("3-bit", quantization_explanation("IQ3_S"))
        self.assertIn("floating point", quantization_explanation("BF16"))

    def test_counts_are_distinct_from_active_parameters_and_model_versions(self):
        terms = variant_terms("Example3.2 1.1B, 270M, 1T")
        self.assertEqual([t[0] for t in terms], ["1.1B", "270M", "1T"])
        self.assertIn("1.1 billion parameters", terms[0][1])
        self.assertIn("million", terms[1][1])
        self.assertIn("trillion", terms[2][1])
        self.assertTrue(all(t[2] == "concepts/parameters" for t in terms))
        total, active = variant_terms("Example-16B-A2B")
        self.assertIn("16 billion parameters", total[1])
        self.assertIn("2 billion", active[1])
        self.assertIn("active per token", active[1])
        self.assertEqual(active[2], "concepts/mixture-of-experts")
        self.assertIn("effective", variant_terms("Example-E2B")[0][1])

    def test_compound_labels_preserve_order_spelling_and_the_full_encoding(self):
        terms = variant_terms("27b_it-Qat.Q4_K_M.gguf / 27B QAT q4-k-m")
        self.assertEqual([t[0] for t in terms], ["27b", "it", "Qat", "Q4_K_M"])
        self.assertEqual([t[2] for t in terms], ["concepts/parameters", "concepts/fine-tuning",
                                               "concepts/qat", "concepts/quantization"])
        self.assertIn("Quantization-aware training", terms[2][1])
        self.assertFalse(quantization_explanation("QAT"))
        self.assertEqual([t[0] for t in variant_terms("sample3.2:17b-iq3_xxs-extra")], ["17b", "iq3_xxs"])
        self.assertEqual(variant_terms("export-v2.Q4_K_M.gguf"), variant_terms("Q4_K_M"))

    def test_unknown_terms_and_non_strings_are_not_guessed(self):
        for value in (None, {}, "", 15, "Q4_XL", "Q8_K_P", "3Custom", "v1.2B", "QATtest",
                      "abc27B", "1.1Beta", "Q4_K_More", "latest"):
            with self.subTest(value=value):
                self.assertEqual(variant_terms(value), [])
                self.assertEqual(quantization_explanation(value), "")


if __name__ == "__main__":
    unittest.main()
