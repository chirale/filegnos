# File and tensor hashes

## Which copy am I looking at?

Two files called `model.gguf` can hold different [model weights](model-weights). Two differently named files can contain the same bytes. SHA-256 summarizes a sequence of bytes in a digest written as **64 hexadecimal characters**. Filegnos can show the first **12 characters** to save space. Use the complete saved digest for comparison.

## Three levels of evidence

- **File SHA-256** covers every byte, including the header, padding and tensor data. Matching full digests are strong evidence of byte-for-byte copies.
- **Tensor SHA-256** uses the name, data type, shape, length and payload digest of each validated [tensor](tensors). Filegnos sorts those records before hashing them, excluding container metadata, padding and storage order. Changing just a title can change the file digest while leaving the tensor digest unchanged.
- **Schema SHA-256** describes tensor names, types, shapes and lengths. It helps select possible matches before reading the weights. Different training runs can share a schema.

Even when tensors match, a different tokenizer or prompt template can affect an application's output. Physical disk sharing is a separate question.

## When Filegnos reads the bytes

The terminal atlas displays saved evidence. The following CLI actions work on recognized models and can take time on large files.

- `filegnos models --verify` checks layouts and storage evidence.
- `filegnos models --compare` selects potential duplicates by matching file size or tensor schema, then computes or reuses hashes.
- `filegnos models --hash-all` also covers unique recognized models.

A missing digest can mean the file has yet to be compared. A tensor digest also requires a supported, checked layout with tensor data. A digest written in a [store manifest](model-stores) is a separate declaration from a hash computed locally.

## References

[Python SHA-256 and hexadecimal digests](https://docs.python.org/3/library/hashlib.html) · [Filegnos comparison code](https://github.com/chirale/filegnos/blob/master/filegnos/models.py)
