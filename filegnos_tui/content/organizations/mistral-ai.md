# Mistral AI
## Two experts at a time
**Mistral AI** is the French company behind [Mistral 7B and Mixtral 8x7B](../models/mistral). The extra letter in the second name marks a change in how the network does its work.

In **Mixtral 8x7B**, each layer has eight feed-forward blocks called [experts](../concepts/mixture-of-experts). For each token, a router chooses two of them and combines their outputs. The next token may take a different route.

**On disk**, the weights for all eight experts still need a place in the checkpoint. The number of [parameters](../concepts/parameters) used for one token tells only part of the storage story.

Sources · [Mistral 7B](https://arxiv.org/abs/2310.06825), [Mixtral of Experts](https://arxiv.org/abs/2401.04088), [Mistral model catalog](https://docs.mistral.ai/models).
