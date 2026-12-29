# ComfyUI
## Follow the connections
**Developed by Comfy Org and the ComfyUI community.**

A ComfyUI workflow is a graph of connected operations called **nodes**. In a simple image workflow, a loader supplies the model, a text encoder supplies the prompt conditioning, and a sampler uses both. A decoder turns the sampler's output into pixels.

The graph also describes what to pass from one operation to the next. ComfyUI's backend executes the graph.

**On disk**, a small JSON workflow can refer to large [checkpoints](../concepts/checkpoints) and custom nodes. Copying that file to another machine leaves those dependencies behind.

Sources · [ComfyUI workflows](https://docs.comfy.org/development/core-concepts/workflow), [Default workflow](https://docs.comfy.org/tutorials/basic/text-to-image), [Project repository](https://github.com/Comfy-Org/ComfyUI).
