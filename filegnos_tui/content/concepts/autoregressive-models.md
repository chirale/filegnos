# Autoregressive models
## One choice changes the next
Given the words “The train left the station,” a language model might give high scores to both “early” and “late.” The chosen word becomes part of the context for the next prediction.

An **autoregressive model** assigns probabilities to successive elements given the ones that came before. The order depends on the task. PixelRNN, for example, generates an image by predicting pixel values in sequence.

A causal [Transformer](transformers) can reuse earlier attention work through its [KV cache](kv-cache). During training, the known sequence lets it learn from many positions in parallel.

Sources · [Attention Is All You Need](https://arxiv.org/abs/1706.03762), [Pixel Recurrent Neural Networks](https://arxiv.org/abs/1601.06759).
