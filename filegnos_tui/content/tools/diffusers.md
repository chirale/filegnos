# Hugging Face Diffusers
## The parts of a pipeline
**Developed by Hugging Face and community contributors.**

Diffusers is a Python library for working with generative models. A **pipeline** coordinates the parts of a task. In a [Stable Diffusion](../models/stable-diffusion) pipeline, a text encoder interprets the prompt, a network predicts how to remove noise, and a scheduler determines how to update the sample.

Changing the scheduler lets an experimenter try a different sampling procedure with the same learned [weights](../concepts/model-weights).

**Look for** `model_index.json` in a saved pipeline directory. It identifies the pipeline class and its components. Individual components can have their own configuration and weight files.

Sources · [Loading pipelines](https://huggingface.co/docs/diffusers/using-diffusers/loading), [Schedulers](https://huggingface.co/docs/diffusers/using-diffusers/schedulers).
