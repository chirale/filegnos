"""Readable, linked record fields derived from the same observation as the JSON tab."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from .library import engine_article_id, producer_for
from .model_terms import model_family, quantization_explanation, variant_terms
from .presentation import folder, mlx_source, model_hash, model_label, size, source_kind


@dataclass(frozen=True)
class Field:
    title: str
    value: str
    article: str = ""
    link: str = ""
    anchor: str = ""


_FORMATS = {
    "gguf": "GGUF", "safetensors": "Safetensors", "onnx": "ONNX",
    "pytorch": "PyTorch", "checkpoint": "Checkpoints", "mlx": "MLX",
}
_CONCEPTS = {
    **_FORMATS, "file-formats": "File formats", "executables": "Executables",
    "model-stores": "Model stores", "source-code": "Source code", "manifests": "Manifests",
    "evidence": "Evidence", "file-hashes": "File hashes", "inference": "Inference",
    "quantization": "Quantization", "parameters": "Parameters", "qat": "QAT",
    "mixture-of-experts": "MoE", "fine-tuning": "Fine-tuning",
    "model-variants": "Variants",
    "model-weights": "Model weights", "tensors": "Tensors",
}


def format_concept(node):
    fmt = (node.get("format") or "").lower()
    category = node.get("category")
    if fmt in _FORMATS:
        return fmt
    if fmt == "ollama":
        return "model-stores"
    if category in {"source", "repository"} or fmt in {"git", "pth"}:
        return "source-code"
    if category == "manifest":
        return "manifests"
    if category in {"program", "program_candidate", "inference_engine_candidate"} or fmt in {"elf", "pe"}:
        return "executables"
    return "file-formats"


def record_fields(node, articles):
    """Keep filename hints, package data and Library credits visibly separate."""
    fields = []

    def add(title, value, concept=""):
        if value is not None and value != "":
            fields.append(Field(title, str(value), "concepts/" + concept if concept else "",
                                _CONCEPTS.get(concept, "")))

    def add_family(title, value, *, architecture=False):
        family = model_family(value, architecture=architecture)
        dossier = f"models/{family}"
        if family and dossier in articles:
            label = articles[dossier].title.split()[0]
            if family == "mistral" and "mixtral" in value.casefold():
                label = "Mixtral"
            if architecture:
                label += " design"
            fields.append(Field(title, value, dossier, label, "architecture" if architecture else ""))
        else:
            add(title, value)

    category = node.get("category")
    model = category in {"model", "model_candidate"}
    identity = node.get("model_identity") or {}
    engine = node.get("engine_context") or {}
    if node.get("engine") and not engine:
        # A compact Engines selection is still useful if get() exceeds the frame budget.
        engine = dict(node, command_role=node.get("role"))
    command = engine.get("command_role")
    if model:
        name, origin = model_label(node)
        add_family("Model", name)
    if engine.get("engine") and not model:
        dossier = engine_article_id(engine["engine"])
        if dossier in articles:
            fields.append(Field("Engine", engine["engine"], dossier, "Engine dossier"))
        else:
            add("Engine", engine["engine"], "inference")
        add("Role" if command else "Engine role", command or engine.get("role"),
            "executables" if command else "model-stores")
        if command:
            producer, source = producer_for(engine, articles)
            label = f"{producer} ({source})" if producer != "—" else producer
            if source == "Library":
                fields.append(Field("Producer", label, dossier, "Engine dossier"))
            else:
                add("Producer", label, "manifests")
            add("Version", engine.get("version") or "—", "manifests")
            add("Package", engine.get("metadata_path"), "manifests")
    if not model and not command:
        add("Name", node.get("name") or folder(node["path"]))
    if node.get("format") or model:
        add("Format", node.get("format") or "—", format_concept(node))
    framework_source = mlx_source(node)
    if framework_source:
        add("Framework", f"MLX · declared in {framework_source}", "mlx")
    if model:
        digest = model_hash(node)
        if category == "model" or digest:
            add("Hash", digest or "No saved SHA-256 · run filegnos models --hash-all", "file-hashes")
        quant = identity.get("quantization")
        gloss = quantization_explanation(quant)
        if quant or identity.get("quantization_code") is not None:
            value = quant or f"Code {identity['quantization_code']}"
            add("Quantization", f"{value} · {gloss}" if gloss else value, "quantization")
        variant = identity.get("variant")
        terms = variant_terms(variant)
        single = len(terms) == 1 and terms[0][0] == variant
        add("Variant", variant, terms[0][2].removeprefix("concepts/") if single else "")
        # Some headers put only the fine-tune in Variant and the size in Model.
        # Keep name hints separate, especially when they mention an older encoding.
        seen = set()
        for title, labels in (("Variant", terms), ("Name", variant_terms(name))):
            for token, meaning, article in labels:
                key = token.upper().replace("-", "_")
                if key in seen or (title == "Name" and key == str(quant).upper()):
                    continue
                seen.add(key)
                if article == "concepts/quantization" and quant and quantization_explanation(token):
                    meaning = "Label only · " + meaning
                add(f"  {title} · {token}", meaning, article.removeprefix("concepts/"))
        add("Name from", origin, "evidence")
        add_family("Architecture", identity.get("architecture"), architecture=True)
        role = identity.get("role")
        if role == "projector" and "models/clip" in articles:
            fields.append(Field("Role", role, "models/clip", "Projectors"))
        else:
            add("Role", role, {"weights": "model-weights", "weights_candidate": "model-weights",
                               "adapter": "fine-tuning"}.get(role, ""))
        if node.get("semantic_status") not in {"pending", "stale"}:
            metadata = node.get("details", {}).get("metadata", {})
            layout = metadata.get("layout", {})
            count = layout.get("tensor_count", metadata.get("tensor_count"))
            if count is not None:
                add("Tensors", f"{count:,}", "tensors")
            if layout.get("tensor_bytes") is not None:
                add("Tensor data", size(layout["tensor_bytes"]), "tensors")
        source = identity.get("source")
        add("Source", source, "model-stores" if source in {"cache", "installed"} else "")
        if engine.get("engine"):
            dossier = engine_article_id(engine["engine"])
            if dossier in articles:
                fields.append(Field("Store", engine["engine"], dossier, articles[dossier].title))
            else:
                add("Store", engine["engine"])
        add("Tags", ", ".join(identity.get("tags", ())) + (" …" if identity.get("tags_truncated") else ""),
            "model-stores")
        add("Download", identity.get("download_status"), "evidence")
        if digest:
            comparison = node["details"]["metadata"]["comparison"]
            add("Tensor SHA-256", comparison.get("tensor_sha256"), "file-hashes")
    if category == "source":
        add("Language", node.get("language"), "source-code")
        add("Type", source_kind(node), "source-code")
        if node.get("manifest") and not any(node.get(k) for k in ("venv", "dependency", "cache")):
            add("Application", folder(PurePath(node["manifest"]).parent), "manifests")
    if node.get("kind") == "file":
        add("Size", size(node.get("size")))
    elif node.get("kind") == "directory":
        add("Tree size", size(node.get("tree_size")))
    add("Category", category, "evidence")
    add("Kind", node.get("kind"))
    add("State", node.get("semantic_status"), "evidence")
    add("Git repository", node.get("repository"), "source-code")
    add("Manifest", node.get("manifest"), "manifests")
    add("Path", node["path"])
    return fields
