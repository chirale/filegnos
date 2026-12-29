# Mixture of experts (MoE)

## Total and active parameters

A mixture-of-experts layer contains several alternative neural networks called **experts**. A learned router scores them for each token, selects a subset and combines their outputs. Other parts of the model, such as attention, can be shared across tokens.

A size label can give two [parameter counts](parameters). The first usually describes the whole model. A second count prefixed with **A** can describe the parameters active for one token. Different tokens can use different experts, so a complete installation still needs access to all the [model weights](model-weights).

## A small example

Imagine a layer with four experts, each containing 100 learned values. Its router selects one expert per token. There are 400 expert values in storage, but each token uses just 100 of them. The router and the shared layers add their own parameters to both totals.

For storage planning, add the sizes of the required shards. For performance, also consider routing, the placement of the experts across devices and the cost of moving data between them.

## References

[Research on sparse mixtures of experts](https://arxiv.org/abs/2401.04088) · [Google DeepMind's report on active parameters](https://arxiv.org/abs/2607.02770)
