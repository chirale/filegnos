# Decoding model variants

## Read the parts of a label

Consider the fictional label `375M-Chat-QAT`. Each part answers a different question.

- **375M** gives a size class of about 375 million [parameters](parameters).
- **Chat** describes the intended use of the [fine-tuned model](fine-tuning). **IT** and **Instruct** usually refer to instruction tuning.
- **QAT** means [quantization-aware training](qat). Training simulates some of the effects of lower precision.

A publisher can distribute the original high-precision checkpoint and several converted files under similar names. A word such as **unquantized** can refer to an earlier step in that history. In Record, check **Quantization** for the [encoding](quantization) recorded for the file. **Name** and **Variant** explain the wording of the labels.

## Which differences matter?

A version number can identify a revision. Other suffixes can describe changes to the training data, intended behavior or editing tools. Publisher conventions vary. A name alone cannot establish what changed in the [weights](model-weights) or predict a particular answer.

For two files with similar names, compare [whole-file and tensor hashes](file-hashes) when available. Check the publisher's documentation for the training history and expected prompt format.

## References

[GGUF naming convention](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md#gguf-naming-convention) · [PyTorch on quantization-aware training](https://pytorch.org/blog/quantization-aware-training/)
