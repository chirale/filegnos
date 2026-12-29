# Qwen

## Vision and language

Alibaba's **Qwen** family includes models that can answer questions about images and video. In `Qwen3-VL-8B-Instruct`, **VL** stands for vision and language. The instructions can ask about a single photograph or the order of events in a recording.

## Architecture

- **qwen2** appears even in the configuration of [DeepSeek-R1-Distill-Qwen-7B](deepseek). Its developers started with Qwen2.5-Math-7B and kept the network design while changing the [weights](../concepts/model-weights).
- **qwen3vl** identifies the Qwen3-VL design in GGUF. The vision component supplies information about the image or video to the language model.
- **qwen35** appears on Qwen3.5 models such as the 27B release. In that model, three layers update a running memory using Gated DeltaNet, then a fourth uses gated attention. The pattern repeats.

## References

[Distilled model configuration](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B/blob/main/config.json) · [Qwen3.5-27B architecture](https://huggingface.co/Qwen/Qwen3.5-27B) · [Qwen3-VL model card](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) · [GGUF architecture names](https://github.com/ggml-org/llama.cpp/blob/master/src/llama-arch.cpp)
