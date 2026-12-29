# Quantization
## A smaller numerical alphabet
Quantization represents weights, activations, or cache values with fewer bits. This can reduce storage and memory traffic, but the effect on quality and speed depends on the method, kernels, model, and hardware.

A label such as **4-bit** is not a complete format specification. Blocks may need scales, zero points, or other metadata, and different tensors may use different representations.

**In Filegnos:** compare recorded tensor metadata and stored bytes. Equal file sizes or similar filenames do not prove equal weights, equal quality, or runtime compatibility.

Source: [Transformers quantization overview](https://huggingface.co/docs/transformers/main/quantization/overview).
