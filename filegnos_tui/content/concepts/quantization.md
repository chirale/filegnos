# Quantization

## Read a label in three parts

In `Q4_K_M`, **Q4** points to four-bit codes for [model weights](model-weights), **K** describes a family of block layouts, and **M** selects a medium-sized recipe. The converter can give sensitive [tensors](tensors) extra precision. A GGUF file carrying this label can contain several tensor types.

Quantization approximates numbers using a smaller set of values. Imagine a block with a scale of 0.1. Rounding 0.34 to code 3 gives back 0.30. Smaller steps reduce rounding error but cover less range for the same number of codes. A converter can choose separate scales for different blocks.

## How many bytes does four-bit storage save?

A block of 32 `F16` weights takes 64 bytes. A `Q4_0` block packs the same count into 16 bytes of codes plus a two-byte scale. That works out to **4.5 bits per weight**. Headers, padding, and tensors kept at other precisions also affect the file size.

## A guide to GGUF labels

- **Floating point.** `F32` uses 32 bits. `F16` and `BF16` both use 16 bits. BF16 trades some precision for a wider range. `F8_E4M3` packs a sign, four exponent bits and three fraction bits into one byte.
- **Block formats.** `Q1_0`, `Q2_0`, `Q4_0`, `Q5_0` and `Q8_0` store compact codes with a shared scale. `Q4_1` and `Q5_1` also store an offset. The final digit identifies the scheme.
- **K-quants.** Groups of blocks share some information about their scales. Examples include `Q2_K`, `Q2_K_S`, `Q3_K_S`, `Q3_K_M`, `Q3_K_L`, `Q4_K_S`, `Q4_K_M`, `Q5_K_S`, `Q5_K_M` and `Q6_K`. S, M and L name different mixes of precision within a family.
- **I-quants.** Several schemes encode groups of values using a codebook. Calibration data can help protect weights whose errors matter most. The families include `IQ1_S`, `IQ1_M`, `IQ2_XXS`, `IQ2_XS`, `IQ2_S`, `IQ2_M`, `IQ3_XXS`, `IQ3_XS`, `IQ3_S` and `IQ3_M`. Smaller suffixes generally favor space. `IQ4_NL` uses unevenly spaced levels, and `IQ4_XS` uses a related layout with grouped scales.
- **Ternary weights.** `TQ1_0` and `TQ2_0` pack three possible levels using different layouts. A scale maps those levels to weight values.
- **Scaled floating point.** `MXFP4_MOE` targets expert weights with four-bit floating-point codes. `NVFP4` uses its own four-bit layout and scaling rules. Engines need support for the specific format.

## Training, storage and inference

Post-training quantization (PTQ) converts trained weights. [Quantization-aware training](qat) simulates rounding during learning. Either process can produce a file with the same storage label. The label alone cannot establish how the model was trained.

Filegnos reads the overall GGUF file type when available. A filename can also suggest a recipe. Check the recorded evidence before relying on it. During inference, the engine also needs working space and often a [KV cache](kv-cache). Weight precision, cache precision and arithmetic precision can all differ.

To compare two versions, hold the model, prompt, context length, runtime and hardware constant. Measure answer quality, memory and generation speed separately. A smaller file can run slowly if the device has to unpack it inefficiently.

## References

[llama.cpp quantization guide](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md) · [Tensor encodings](https://github.com/ggml-org/llama.cpp/wiki/Tensor-Encoding-Schemes) · [Block layouts](https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-common.h) · [Tensor selection rules](https://github.com/ggml-org/llama.cpp/blob/master/src/llama-quant.cpp)
