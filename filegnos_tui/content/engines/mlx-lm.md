# MLX LM
## Language models on Apple silicon
**Created and maintained in Apple's ml-explore organization, with community contributors.**

MLX LM supplies Python and command-line tools for generation and [fine-tuning](../concepts/fine-tuning). It uses the [MLX framework](../concepts/mlx) to perform computations on arrays.

An MLX LM export often stores [model weights](../concepts/model-weights) as named [tensors](../concepts/tensors) in one or more [Safetensors](../concepts/safetensors) files. A separate configuration describes the model and can specify how its weights are quantized.

Filegnos recognizes `mlx_lm`, `mlx_lm.chat`, `mlx_lm.generate`, `mlx_lm.server` and `mlx_lm.server_v2` as command candidates. To assess compatibility, check the model architecture, [quantization](../concepts/quantization), package version and hardware.

## References

[MLX LM repository](https://github.com/ml-explore/mlx-lm) · [Apple's MLX framework](https://github.com/ml-explore/mlx) · [MLX LM export code](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/utils.py)
