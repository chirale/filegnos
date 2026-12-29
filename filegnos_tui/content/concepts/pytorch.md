# PyTorch files (.pt and .pth)

## What did the author save?

PyTorch projects often use `.pt` and `.pth` for several kinds of data. A **state dictionary** maps names to [model weights](model-weights), other learned parameters and persistent buffers. To reconstruct the network from those values, the reader needs the matching model definition.

A larger training [checkpoint](checkpoint) may also contain optimizer state and progress counters. A file can even hold a single [tensor](tensors). The extension cannot distinguish those cases.

## The other meaning of .pth

In Python's `site-packages` and `dist-packages` directories, a small text file ending in `.pth` often configures import paths. Filegnos checks that context and can classify the file as Python path configuration. A ZIP or pickle signature there is a clue to a possible checkpoint.

PyTorch serialization can involve Python pickle. Loading an untrusted pickle can execute code. Filegnos reads bounded evidence and never unpickles an indexed checkpoint.

## References

[PyTorch saving and loading guide](https://docs.pytorch.org/tutorials/beginner/saving_loading_models.html) · [Python path configuration files](https://docs.python.org/3/library/site.html) · [Python pickle warning](https://docs.python.org/3/library/pickle.html)
