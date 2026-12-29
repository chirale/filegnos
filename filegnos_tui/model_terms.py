"""English glosses for recorded labels. These never classify or modify an indexed file."""

import re


# A family name in a release label and a serialized architecture are independent.
# Keep architecture codes exact: a publisher's version string is not a GGUF code.
_ARCHITECTURES = {
    "gemma": ("gemma", "gemma2", "gemma3", "gemma3n", "gemma4", "gemma4-assistant",
              "gemma-embedding", "gemma-embedding2"),
    "qwen": ("qwen", "qwen2", "qwen2moe", "qwen2vl", "qwen3", "qwen3moe", "qwen3next",
             "qwen3vl", "qwen3vlmoe", "qwen35", "qwen35moe", "qwen4exp"),
    "llama": ("llama", "llama4"),
    "deepseek": ("deepseek", "deepseek2", "deepseek2-ocr", "deepseek32", "deepseek4", "deepseek41"),
    "mistral": ("mistral", "mixtral"),
    "phi": ("phi", "phi2", "phi3", "phimoe"),
    "clip": ("clip",),
}
_ARCH_FAMILY = {code: family for family, codes in _ARCHITECTURES.items() for code in codes}
_FAMILY = re.compile(
    r"(?<![^\W_])(?P<family>gemma|qwen|llama(?!\.cpp)|deepseek|mistral|mixtral|phi|clip)"
    r"(?:\d+(?:\.\d+)*(?:moe|vlmoe|vl|next|n)?)?(?![^\W_])", re.IGNORECASE)


def model_family(value, *, architecture=False):
    """Suggest a reading topic, never an identity or a compatibility claim."""
    if not isinstance(value, str):
        return None
    if architecture:
        return _ARCH_FAMILY.get(value.strip().casefold())
    # Ignore the Hub owner. The first family in a release such as
    # DeepSeek-R1-Distill-Qwen-7B names the release, the second names its base.
    label = value.rsplit("/", 1)[-1]
    match = _FAMILY.search(label)
    if match:
        return _ARCH_FAMILY[match["family"].casefold()]
    return None


# GGUF file types describe presets. A file can contain several tensor types.
# See ggml-org/llama.cpp, tools/quantize/quantize.cpp and ggml/src/ggml-common.h.
_ENCODINGS = {
    "F32": "32-bit single-precision floating point",
    "F16": "16-bit half-precision floating point",
    "BF16": "16-bit floating point with the exponent range of single precision",
    "F8_E4M3": "8-bit floating point with 4 exponent bits and 3 fraction bits",
    "NVFP4": "NVIDIA 4-bit floating point with block and tensor scales",
    "MXFP4_MOE": "4-bit floating point with shared scales for expert weights",
    "TQ1_0": "Ternary weights packed into about 1.69 bits per weight in each block",
    "TQ2_0": "Ternary weights stored in 2 bits each plus a shared scale",
    "IQ4_NL": "4-bit quantization with unevenly spaced values",
    "IQ4_XS": "Compact 4-bit quantization with unevenly spaced values and shared scales",
}
for _bits in (1, 2, 4, 5, 8):
    _ENCODINGS[f"Q{_bits}_0"] = f"{_bits}-bit weights with one scale per block"
for _bits in (4, 5):
    _ENCODINGS[f"Q{_bits}_1"] = f"{_bits}-bit weights with a scale and minimum per block"

_PRESET = {"XXS": "extra-extra-small", "XS": "extra-small", "S": "small",
           "M": "medium", "L": "large"}
for _code in ("Q2_K", "Q2_K_S", "Q3_K_S", "Q3_K_M", "Q3_K_L",
              "Q4_K_S", "Q4_K_M", "Q5_K_S", "Q5_K_M", "Q6_K"):
    _suffix = _code.split("_")[-1]
    _ENCODINGS[_code] = f"Mostly {_code[1]}-bit weights grouped into K-quant superblocks"
    if _suffix in _PRESET:
        _ENCODINGS[_code] += f" ({_PRESET[_suffix]} preset)"
for _code in ("IQ1_S", "IQ1_M", "IQ2_XXS", "IQ2_XS", "IQ2_S", "IQ2_M",
              "IQ3_XXS", "IQ3_XS", "IQ3_S", "IQ3_M"):
    _ENCODINGS[_code] = (f"{_code[2]}-bit class, importance-aware quantization "
                         f"({_PRESET[_code.split('_')[-1]]} preset)")


def quantization_explanation(value) -> str:
    """Return a short gloss or an empty string for an unfamiliar encoding."""
    if not isinstance(value, str):
        return ""
    return _ENCODINGS.get(value.strip().upper().replace("-", "_"), "")


_TERMS = {
    "QAT": ("Quantization-aware training simulates lower precision while learning", "qat"),
    "PTQ": ("Post-training quantization reduces precision after training", "quantization"),
    "IT": ("Instruction-tuned to follow user requests", "fine-tuning"),
    "INSTRUCT": ("Instruction-tuned to follow user requests", "fine-tuning"),
    "CHAT": ("Fine-tuned for conversation", "fine-tuning"),
    "BASE": ("Base model before task-specific tuning", "fine-tuning"),
    "LORA": ("Low-rank adaptation of selected weights", "fine-tuning"),
    "UNQUANTIZED": ("Describes an unpacked checkpoint, possibly before later conversion", "quantization"),
    "UNCENSORED": ("Publisher label suggesting fewer refusals, with no standard test", "model-variants"),
    "HERETIC": ("May refer to the Heretic model modification tool", "model-variants"),
    "ABLITERATED": ("Label for a model edited to reduce refusals", "model-variants"),
    "MOE": ("Mixture of experts routes each token to selected experts", "mixture-of-experts"),
    "E2B": ("Gemma size class of about 2 billion effective parameters", "parameters"),
    "E4B": ("Gemma size class of about 4 billion effective parameters", "parameters"),
}
_SCALE = {"M": "million", "B": "billion", "T": "trillion"}
# Underscores separate words as well as being part of codes such as Q4_K_M.
# Match whole tokens and avoid reading the tail of a version like v1.2B as 2B.
_LABELS = "|".join(sorted(_TERMS.keys() | _ENCODINGS.keys(), key=len, reverse=True)).replace("_", "[-_]")
_COUNT = r"(?P<active>A)?(?<!\d\.)(?P<count>[0-9]+(?:\.[0-9]+)?)(?P<unit>[MBT])"
_TOKEN = re.compile(rf"(?<![^\W_])(?ai:{_LABELS}|{_COUNT})(?![^\W_])")


def variant_terms(value) -> list[tuple[str, str, str]]:
    """Return distinct (original token, meaning, article ID) in first appearance order."""
    if not isinstance(value, str):
        return []
    terms = []
    seen = set()
    for match in _TOKEN.finditer(value):
        token = match.group()
        key = token.upper().replace("-", "_")
        if key in seen:
            continue
        seen.add(key)
        if match["count"]:
            amount = f"{match['count']} {_SCALE[match['unit'].upper()]}"
            if match["active"]:
                explanation, article = f"About {amount} parameters active per token", "mixture-of-experts"
            else:
                explanation, article = f"About {amount} parameters", "parameters"
        elif key in _TERMS:
            explanation, article = _TERMS[key]
        else:
            explanation, article = _ENCODINGS[key], "quantization"
        terms.append((token, explanation, "concepts/" + article))
    return terms
