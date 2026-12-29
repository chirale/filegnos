# Stable Diffusion and SDXL
## A second pass for fine detail
**Stable Diffusion** grew out of [latent diffusion](../concepts/latent-diffusion) research at CompVis. In a text-to-image pipeline, a text encoder turns the prompt into guidance for a network that gradually removes noise. A decoder turns the resulting latent representation into a picture.

Stability AI's **SDXL 1.0** base model can complete the job on its own. An optional **refiner** can take over for the last denoising steps.

**On disk**, a base [checkpoint](../concepts/checkpoints) and a refiner can therefore belong to the same workflow. Each holds weights for a different part of the job.

Sources · [CompVis project](https://github.com/CompVis/stable-diffusion), [SDXL paper](https://arxiv.org/abs/2307.01952), [SDXL base model card](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0).
