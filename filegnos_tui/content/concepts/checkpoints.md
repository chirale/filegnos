# Checkpoints, weights and model files
## One model in several pieces
A [checkpoint](checkpoint) records a model's state at a particular point in training. A checkpoint saved for resuming work may also include the optimizer's state and the training step.

Large sets of [weights](model-weights) often travel in pieces called **shards**. In a Transformers checkpoint, the index file maps each parameter name to the shard that holds it.

**In Filegnos**, a name ending in [`00002-of-00003.safetensors`](safetensors) is a reason to look for two neighboring files and an index. Counting the shards as three models would inflate the inventory.

Sources · [PyTorch checkpoints](https://pytorch.org/tutorials/beginner/saving_loading_models.html), [Sharded checkpoints](https://huggingface.co/docs/transformers/main/en/big_models).
