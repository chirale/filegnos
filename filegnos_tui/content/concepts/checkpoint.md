# Model checkpoints (.ckpt)

## A saved point in training

A checkpoint records enough state for a particular purpose. To resume training, a project may save the model's parameters, optimizer state, learning-rate schedule, epoch and step number. For inference, an export may contain just the learned [weights](model-weights).

Two checkpoints from consecutive epochs can have the same size and different weights. Conversely, two exports can have identical weights and different headers. [File and tensor hashes](file-hashes) answer different questions about those cases when the format supports comparison.

## Which reader understands it?

The suffix `.ckpt` is a naming convention shared by several tools. Lightning can store a training snapshot in a single file. A TensorFlow checkpoint can comprise an index and separate data files. Check the surrounding project and the publisher's instructions before interpreting the contents.

Filegnos records `.ckpt` as a model candidate. It does not restore training state. In other parts of Filegnos, a **saved checkpoint** means the local file inventory at a point in time.

## References

[Lightning checkpoint contents](https://lightning.ai/docs/pytorch/stable/common/checkpointing_basic.html) · [TensorFlow training checkpoints](https://www.tensorflow.org/guide/checkpoint)
