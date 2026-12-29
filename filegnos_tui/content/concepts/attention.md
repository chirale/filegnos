# Attention
## Read the relevant parts
An attention operation forms a weighted combination of representations. In the common query/key/value view, a query is compared with keys; the resulting weights combine values.

**Self-attention** uses representations from the same sequence. **Cross-attention** connects two sets, such as a decoder state and encoded input.

Bahdanau, Cho, and Bengio's translation work helped establish learned soft alignment before the Transformer. An attention weight is a computational quantity, not automatically a faithful explanation of a model's decision.

Sources: [Neural translation and alignment](https://arxiv.org/abs/1409.0473), [Transformer architecture](https://arxiv.org/abs/1706.03762).
