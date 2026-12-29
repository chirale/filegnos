# ONNX

## A model as a graph

Open Neural Network Exchange (ONNX) describes a computation as a graph. Nodes perform operations such as matrix multiplication. Edges carry inputs, intermediate values and outputs. A model can include [model weights](model-weights) as initializers.

The **opset** tells a runtime which versions of the operators the graph expects. A runtime also needs support for the operators, data types and any custom domains the model uses.

## Why an ONNX file can be tiny

The graph can refer to [tensor](tensors) data stored in neighboring files. The size of `model.onnx` then covers only part of the export. Small files can also be deliberate test fixtures for a single operator.

Filegnos treats the `.onnx` suffix as a candidate and can flag a path under `test` or `tests`. It does not evaluate the graph or check whether external tensors are available. Look at the parent folder and neighboring files when a generic name appears.

## References

[ONNX intermediate representation](https://onnx.ai/onnx/repo-docs/IR.html) · [ONNX external tensor data](https://onnx.ai/onnx/repo-docs/ExternalData.html)
