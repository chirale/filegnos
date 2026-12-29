# Llama

## A family of language models

Meta released **Llama 3.1** in 8B, 70B and 405B sizes. Each is an autoregressive Transformer. As it writes, each new token joins the context used to predict the next one. The Instruct releases received additional training for dialogue.

## Architecture

**Llama** in a model name may identify the family. In a GGUF header, `llama` describes how the runtime should interpret the [tensors](../concepts/tensors). The llama.cpp converter also uses this layout for some [Mistral and Mixtral](mistral) models.

[llama.cpp](../engines/llama-cpp) is the software that runs many such models. A `llama` architecture label alone leaves the publisher and exact release open.

## References

[Meta's Llama 3.1 model card](https://github.com/meta-llama/llama-models/blob/main/models/llama3_1/MODEL_CARD.md) · [Llama conversion in llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/conversion/llama.py)
