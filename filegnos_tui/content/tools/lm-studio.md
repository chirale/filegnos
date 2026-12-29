# LM Studio
## On the shelf or in memory?
**Developed by Element Labs, Inc.**

LM Studio brings model discovery, downloads, chat, and a local API server into one application. It can run [GGUF](../concepts/gguf) models through [llama.cpp](../engines/llama-cpp) and also supports [MLX](../concepts/mlx) on Apple silicon Macs.

Two commands illustrate a useful distinction. `lms ls` lists models stored locally. `lms ps` shows which models LM Studio has loaded into memory.

**In Filegnos**, a saved path can help account for the space a download occupies. Whether the model is still in memory is a question for the running application.

Sources · [LM Studio documentation](https://lmstudio.ai/docs/app), [Command-line tools](https://lmstudio.ai/docs/cli), [Publisher](https://lmstudio.ai/terms).
