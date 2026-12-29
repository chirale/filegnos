# Neural networks
## Many small operations, one learned function
A neural network composes parameterized transformations. Training adjusts the parameters to improve an objective; inference evaluates the resulting computation.

Backpropagation computes how an objective changes with parameters by propagating derivatives through the computation. It is not itself the rule that chooses every parameter update.

Convolutional networks, recurrent networks, and Transformers use different structures. None is a literal reconstruction of a human brain.

**On disk:** parameters are commonly stored as tensors. The program and architecture supply the operations that give those numbers meaning.

Source: [Nobel scientific background on neural networks](https://www.nobelprize.org/uploads/2024/10/advanced-physicsprize2024-2.pdf).
