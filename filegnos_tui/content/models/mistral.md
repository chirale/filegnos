# Mistral and Mixtral

## What changes with the extra x?

Mistral AI's **Mistral 7B** uses a dense network. Each token passes through the same feed-forward block at a given layer.

In **Mixtral 8x7B**, that layer offers eight blocks called experts. A router chooses two for each token, and the layer combines their outputs. The next token can take a different route.

## Architecture

Both designs share enough structure for the llama.cpp converter to use the GGUF architecture `llama` for these releases. Expert counts help distinguish the routed model. The size of the file reflects all the stored experts, including those a particular token skips.

## References

[Mistral 7B](https://arxiv.org/abs/2310.06825) · [Mixtral of Experts](https://arxiv.org/abs/2401.04088) · [GGUF conversion classes](https://github.com/ggml-org/llama.cpp/blob/master/conversion/llama.py)
