# Phi

## Why does Phi-4 Mini say phi3?

Microsoft's **Phi-4-mini-instruct** is a language model with about 3.8 billion parameters. Its decoder predicts one token at a time. It shares a large table of numbers between two tasks, representing incoming tokens and scoring possible next tokens.

## Architecture

Microsoft's configuration names the implementation `Phi3ForCausalLM`. The llama.cpp converter maps that class to the GGUF architecture `phi3`.

The architecture label can survive a change in the model's public name. To identify the release, check the model name and configuration alongside the architecture.

## References

[Microsoft's Phi-4 Mini model card](https://huggingface.co/microsoft/Phi-4-mini-instruct) · [Model configuration](https://huggingface.co/microsoft/Phi-4-mini-instruct/blob/main/config.json) · [Phi conversion in llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/conversion/phi.py)
