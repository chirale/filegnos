# Fine-tuning and instruction variants

## What changed after pretraining?

Fine-tuning continues training from an existing model using examples chosen for a task or domain. A coding dataset, for instance, can steer a general model toward programming work.

- **Base** or **pretrained** usually identifies the starting model.
- **Instruct** and **IT** usually indicate training to respond to instructions. **Chat** often signals training on conversational exchanges.
- **LoRA** learns small updates to selected layers while keeping the original [model weights](model-weights) fixed. A separate adapter needs a compatible base model. A merged export can contain both in one set of weights.

## Read the pieces together

A [variant label](model-variants) can combine a parameter count, a training goal and a [quantization recipe](quantization). A tokenizer and chat template can affect how an instruction-tuned model interprets messages. Check the model card for the expected prompt format and base revision.

Filegnos can show a saved fine-tune label, a manifest tag or a hint from a filename. Publishers choose their own labels, so unfamiliar terms may need the original documentation.

## References

[Transformers fine-tuning guide](https://huggingface.co/docs/transformers/training) · [LoRA paper](https://arxiv.org/abs/2106.09685) · [Google DeepMind on instruction tuning](https://arxiv.org/abs/2607.02770)
