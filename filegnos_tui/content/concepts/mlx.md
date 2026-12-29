# MLX

## The framework and the model package

MLX is Apple's array framework for machine learning on Apple silicon. On these systems, CPU and GPU operations can work with arrays in shared memory. [MLX LM](../engines/mlx-lm) builds on the framework to convert, fine-tune and run language models.

## What an MLX download looks like

Publishers often call an export prepared for MLX LM an **MLX model**. The label describes the intended software and how the files fit together. A typical export includes several parts.

- A file such as `model.safetensors` holds the [model weights](model-weights). Larger exports may split them into shards and include an index.
- `config.json` describes the architecture and can specify [quantization](quantization) settings such as the bit width and group size.
- Tokenizer files describe how to turn text into the tokens the model expects.

A [Safetensors](safetensors) header describes the stored [tensors](tensors). Other frameworks also use that container. Filegnos cannot establish MLX compatibility from the suffix alone. Check the export's configuration, required files and the architectures and encodings supported by the intended MLX LM version.

## References

[Apple's MLX framework](https://github.com/ml-explore/mlx) · [MLX LM documentation](https://github.com/ml-explore/mlx-lm) · [MLX LM model loading and export code](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/utils.py)
