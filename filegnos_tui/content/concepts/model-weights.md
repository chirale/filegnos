# Model weights

## What does a weight do?

A weight is a number that controls how strongly one value affects another. Imagine a layer that multiplies two inputs by **0.5** and **−1**, then adds the results. For inputs 6 and 2, the output is 1. Changing the first weight to **0.75** changes the output to 2.5.

During [training](inference), an optimizer adjusts weights to reduce prediction error. During ordinary inference, the model reuses those learned values for new inputs. The term **parameters** also covers other learned quantities, such as a bias added to a layer's output.

## What is in a weights file?

A model can have millions of individual weights arranged in a small number of named [tensors](tensors). The network architecture tells the engine how to use them. A language model also needs the right tokenizer to turn text into input tokens.

A download can split the weights across several files called **shards**. An [adapter](fine-tuning) may store only updates that require a particular base model. Filegnos can show a likely role from a header or [model-store manifest](model-stores). Check the role and any missing shards before treating one file's size as the size of the model.

## References

[PyTorch layers and learned parameters](https://docs.pytorch.org/tutorials/beginner/basics/buildmodel_tutorial.html) · [Saving a model state dictionary](https://docs.pytorch.org/tutorials/beginner/saving_loading_models.html) · [Sharded checkpoints](https://huggingface.co/docs/transformers/main/en/big_models)
