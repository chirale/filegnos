# LoRA and adapters
## Keeping the changes separate
**Low-Rank Adaptation** freezes the original [weights](model-weights) and trains pairs of smaller matrices. Their product supplies an update to a weight matrix. A single [base model](fine-tuning) can serve several tasks by switching adapters.

A publisher can distribute the adapter separately or merge its changes into a new set of weights.

**Look for** `adapter_config.json` beside `adapter_model.safetensors` in a PEFT directory. The configuration can identify the intended base model and the layers to change. The adapter alone leaves the original weights to be supplied.

Sources · [LoRA paper](https://arxiv.org/abs/2106.09685), [PEFT checkpoint format](https://huggingface.co/docs/peft/developer_guides/checkpoint).
