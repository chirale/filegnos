# GGUF and Safetensors
## The container is part of the story
**GGUF** stores tensors and metadata in a binary format associated with the ggml ecosystem. **Safetensors** is a tensor-storage format designed to avoid the arbitrary-code behavior of pickle-based loading.

A readable header is useful evidence, but it does not show that all required files are present or that a particular runtime supports the architecture.

**In Filegnos:** inspect the saved header, tensor, and verification evidence. Do not equate an extension match with a fully verified model. The TUI reads the existing observations through the socket.

Sources: [GGUF specification](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md), [Safetensors documentation](https://huggingface.co/docs/safetensors/index).
