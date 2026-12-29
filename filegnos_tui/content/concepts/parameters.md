# Model parameters and size labels

## How many values did the model learn?

A parameter is a learned number, such as a [weight](model-weights) in a neural network. A [tensor](tensors) can hold many such numbers. A weight matrix with 4,096 rows and 1,024 columns holds 4,194,304 values.

Publishers often round the count in model names. **M** means million, **B** billion and **T** trillion. A size label of `0.375B` means about 375 million parameters. In a [quantization label](quantization) such as `Q4_K_M`, the M identifies a preset.

## Estimate storage

At two bytes per value, 375 million weights take about 750 MB, or 715 MiB. Four-bit codes alone would take about 187.5 MB. Scales, headers, mixed precision and extra tensors change the actual figure. Filegnos shows the observed size of each file, which may be one shard of a larger model.

## Active and effective sizes

Some publishers use **A** before a count to describe parameters [active for one token](mixture-of-experts). **E** can indicate an **effective** size class. For example, a model can store large [embedding](embeddings) tables but look up only a few rows per token. Counting conventions vary, so check the publisher's definition before comparing families.

## References

[GGUF naming convention](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md#gguf-naming-convention) · [Google DeepMind's report on parameter counts and per-layer embeddings](https://arxiv.org/abs/2607.02770)
