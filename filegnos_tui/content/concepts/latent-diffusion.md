# Latent diffusion
## A smaller space to work in
An image with 512 pixels on each side has more than a quarter of a million pixel locations. An encoder that shrinks each side by a factor of eight leaves a **64 by 64** grid, with several values at each location.

Latent diffusion does the repeated [denoising work](diffusion-models) in this compressed representation. A decoder turns the result back into pixels.

**From text alone**, sampling can begin with a grid of random values. The encoder comes into play when an existing picture supplies the starting point.

Sources · [Latent diffusion paper](https://arxiv.org/abs/2112.10752), [CompVis implementation](https://github.com/CompVis/stable-diffusion).
