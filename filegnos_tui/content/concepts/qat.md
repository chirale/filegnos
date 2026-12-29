# Quantization-aware training (QAT)

## Let the model learn with rounding errors

When a model will run with four-bit [weights](model-weights), training can simulate that restriction. In a common QAT workflow, the forward pass rounds and clips selected values to the target grid, then converts them back to floating point for the computation. This is called **fake quantization**.

The optimizer can still update higher-precision weights. Repeated examples give the model a chance to compensate for errors that would otherwise appear only after conversion. The final export packs the values for the target runtime.

## How to read a variant

In a [variant label](model-variants), QAT describes the training method. A separate code can identify the intended storage recipe. A publisher may also distribute the higher-precision checkpoint used before export.

With **post-training quantization (PTQ)**, conversion happens after training. A converter can use calibration examples to choose ranges without retraining the model. In either case, check quality on representative tasks. A QAT label leaves the actual bit width and the runtime's hardware requirements open.

## References

[PyTorch's QAT workflow](https://pytorch.org/blog/quantization-aware-training/) · [Jacob and colleagues on integer inference](https://arxiv.org/abs/1712.05877)
