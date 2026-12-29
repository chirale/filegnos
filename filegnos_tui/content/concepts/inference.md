# Inference and training
## From the workshop to the engine room
**Training** adjusts [model weights](model-weights) and other parameters using examples and an objective. **Inference** uses the learned parameters to produce outputs for new inputs.

An inference engine handles the computation and often memory allocation, batching, and hardware-specific kernels. A serving layer accepts requests. A client asks for results. Some projects include several of these roles.

**In Filegnos:** the engine catalog contains saved command candidates and explicit roles. It does not run the commands or validate model compatibility. Use the Inspector to read the evidence before treating a name as a capability.

Sources: [MLX LM generation and fine-tuning tools](https://github.com/ml-explore/mlx-lm), [Filegnos API guide](https://github.com/chirale/filegnos/blob/master/docs/api.md).
