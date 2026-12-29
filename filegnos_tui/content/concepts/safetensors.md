# Safetensors

## How the file describes its weights

A Safetensors file starts with an eight-byte header length. The following JSON header gives each named [tensor](tensors) a data type, a shape and a pair of byte offsets into the data area. A reader can locate one tensor without deserializing a Python object.

For example, offsets `[0, 2048]` describe the first 2,048 data bytes. A tensor of 1,024 half-precision values fits that range. A range that extends past the end of the file can signal an incomplete download.

## Which model is it?

The optional `__metadata__` section can include a ModelSpec title and architecture. Filegnos can also associate a cached blob with its saved Hugging Face snapshot link. A generic name such as `model.safetensors` by itself says very little.

A file may contain an adapter, an image component or one shard of a larger model. The shard index, often `model.safetensors.index.json`, maps parameter names to files. In an [MLX LM export](mlx), a separate configuration describes how to interpret the [model weights](model-weights). Other frameworks also use Safetensors.

## References

[Safetensors format](https://github.com/huggingface/safetensors/blob/main/README.md#format) · [ModelSpec metadata](https://github.com/Stability-AI/ModelSpec) · [Sharded checkpoints](https://huggingface.co/docs/transformers/main/en/big_models)
