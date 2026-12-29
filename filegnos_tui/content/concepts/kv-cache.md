# The KV cache
## Memory buys less repeated work
During autoregressive generation, attention can reuse previously computed keys and values. Keeping them avoids recomputing that portion of the past at every step.

Cache memory grows with the retained context and depends on the model's architecture, precision, and serving strategy. Paging, sharing prefixes, quantization, and offloading are different ways to manage it.

**Do not confuse:** weight-file size, a runtime's RAM usage, and a saved disk cache. Filegnos reports indexed filesystem observations, not live GPU memory.

Sources: [Caching explained](https://huggingface.co/docs/transformers/v4.55.4/en/cache_explanation), [Berkeley's PagedAttention project](https://sky.cs.berkeley.edu/project/vllm/).
