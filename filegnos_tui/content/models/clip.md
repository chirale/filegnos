# CLIP and multimodal projectors

## Matching pictures and words

OpenAI's **CLIP** learns from pictures paired with descriptions. One encoder turns an image into a vector. Another does the same for text. Comparing those [embeddings](../concepts/embeddings) can tell us whether a picture fits “a bicycle” better than “a boat.”

## Architecture

In llama.cpp, a separate `mmproj` file can hold the components that turn an image or audio input into representations a language model can use.

The GGUF tools use `clip` as a general architecture tag for these files. If Record shows a projector, check which language model it accompanies. The tag alone cannot identify the original OpenAI network.

## References

[CLIP paper](https://arxiv.org/abs/2103.00020) · [Multimodal inputs in llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal.md) · [GGUF projector tag](https://github.com/ggml-org/llama.cpp/blob/master/gguf-py/gguf/constants.py)
