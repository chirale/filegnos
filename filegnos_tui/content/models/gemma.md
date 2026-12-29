# Gemma

## How far back can a layer look?

Google's **Gemma 3** mixes two kinds of attention. A local layer looks at a short window of nearby tokens. A global layer can look across the context. Using more local layers saves space in the [KV cache](../concepts/kv-cache) on long inputs.

## Architecture

GGUF architecture names such as `gemma3` and `gemma4` identify different network designs. The release name tells you more about the particular model.

In a [mixture-of-experts](../concepts/mixture-of-experts) release, the first size describes the whole model. The second, prefixed with `A`, describes the [parameters](../concepts/parameters) active for one token. The `it` suffix indicates [instruction tuning](../concepts/fine-tuning).

## References

[Gemma 3 technical report](https://arxiv.org/abs/2503.19786) · [Google DeepMind's Gemma 4 technical report](https://arxiv.org/abs/2607.02770) · [Gemma conversion in llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/conversion/gemma.py)
