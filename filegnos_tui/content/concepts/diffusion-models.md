# Diffusion models
## Learning the way back from noise
Imagine adding a little noise to a photograph, then a little more. After enough steps, almost every trace of the scene disappears.

A **diffusion model** learns how to reverse such a process. In a common image generator, sampling starts with fresh noise. Each step can revise many parts of the emerging picture at once.

The same idea works with other kinds of corruption. **LLaDA** learns to fill in masked text. And a [Transformer](transformers) can perform the denoising, as the **DiT** experiments showed for images.

Sources · [Denoising Diffusion Probabilistic Models](https://arxiv.org/abs/2006.11239), [LLaDA](https://arxiv.org/abs/2502.09992), [Diffusion Transformers](https://arxiv.org/abs/2212.09748).
