# GGUF

## What the header can tell you

A GGUF file packages metadata and named [tensors](tensors) for software built around ggml, including llama.cpp. Four bytes spelling `GGUF` identify the beginning of the format. A version, counts, key-value metadata and tensor descriptors tell the reader how to interpret the contents.

- `general.name` and `general.basename` can identify the model. `general.architecture` identifies the network family.
- `general.size_label` and `general.finetune` can explain the size and training goal in a [variant label](model-variants).
- `general.file_type` is an overall encoding label. Individual tensors can have different encodings. See [Quantization](quantization) for a guide to labels such as `Q4_K_M`.

## What else to check

A file ending in `00001-of-00003.gguf` is usually the first of three shards. Some GGUF files hold only vocabulary data. Others contain an adapter or a projector used alongside the main [model weights](model-weights).

Filegnos reads selected fields within a header budget. A partial parse can still identify a model. Check the saved layout status for evidence about tensor ranges. Even a checked layout leaves open whether every required shard is available and the engine supports this architecture.

## References

[GGUF format and naming convention](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md) · [llama.cpp file types](https://github.com/ggml-org/llama.cpp/blob/master/include/llama.h)
