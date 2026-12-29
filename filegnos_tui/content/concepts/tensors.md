# Tensors

## Read a shape

In machine learning, a tensor is an array of values. A single number is a scalar, a row of numbers is a vector, and a grid is a matrix. These have zero, one and two axes respectively. **Rank** counts the axes. **Shape** gives the length of each axis.

Imagine a tensor with shape `[2, 3]`. It has two rows of three numbers, for six values in total. With the data type `F16`, each value takes two bytes. Those six values occupy 12 bytes before any header or padding.

## Why Filegnos counts tensors

A layer can store its [weights](model-weights) in one tensor and its biases in another. A model file with two tensors can therefore contain thousands of [parameters](parameters). Inputs, temporary activations and cached values can also be tensors.

A [Safetensors](safetensors) or [GGUF](gguf) header can identify a tensor by name, shape, type and location. Filegnos can check whether its declared bytes fit in the file. Comparing [tensor hashes](file-hashes) goes further and reads the stored values.

## References

[TensorFlow's illustrated guide to tensors](https://www.tensorflow.org/guide/tensor) · [PyTorch tensor attributes](https://docs.pytorch.org/tutorials/beginner/basics/tensorqs_tutorial.html)
