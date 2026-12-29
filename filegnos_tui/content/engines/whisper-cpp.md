# whisper.cpp
## From a recording to a transcript
**Created by Georgi Gerganov and developed by the ggml community.**

OpenAI's **Whisper** learns to recognize speech. Its encoder processes a representation of the audio, and its decoder [predicts successive text tokens](../concepts/autoregressive-models). The whisper.cpp project implements [inference](../concepts/inference) for these models in C and C++.

A transcription job brings three files together. In the project's example, `whisper-cli` is the program, `ggml-base.en.bin` contains the English model, and `jfk.wav` supplies the recording.

**Look for** the model name and its surrounding directory. Many unrelated programs also use the `.bin` extension.

Sources · [Whisper paper](https://arxiv.org/abs/2212.04356), [whisper.cpp repository](https://github.com/ggml-org/whisper.cpp).
