# Transformers
## A network built around attention
The 2017 paper **Attention Is All You Need** introduced the Transformer for sequence transduction. Its authors were Ashish Vaswani, Noam Shazeer, Niki Parmar, Jakob Uszkoreit, Llion Jones, Aidan N. Gomez, Lukasz Kaiser, and Illia Polosukhin.

Attention lets a position combine information from other positions. Feed-forward layers transform those representations; positional information supplies order. Later systems adapt the architecture for language, vision, and other data.

A Transformer stores its [model weights](model-weights) in [tensors](tensors). The engine also needs the right architecture and tokenizer to use those values.

Source: [The original Transformer paper](https://arxiv.org/abs/1706.03762).
