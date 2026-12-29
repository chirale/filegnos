# Model stores, manifests and blobs

## Ollama tags and layers

A friendly model tag can point to several files. An Ollama manifest lists a configuration and layers, each with a declared digest. A layer might contain [model weights](model-weights), an adapter, a multimodal projector or a prompt template.

Filegnos follows saved references from the manifest to the expected blob path in that store. Two tags can share a blob. Copying that blob into a downloads folder gives it a new path without creating another installed tag.

A name like `sha256-…` records a claim about the expected bytes. Check the [file hash](file-hashes) if you need an independently computed digest.

## Hugging Face snapshots

A Hub cache can store a downloaded file once under `blobs`. Snapshot directories for different revisions can contain symbolic links to that file. A path under `models--owner--project/snapshots` can therefore help identify a blob with an opaque name.

When the index includes an appropriate Safetensors link and its target, Filegnos can associate the two. A cached revision may contain only part of a model. Inspect the remaining shards and configuration before assuming the snapshot is complete.

## References

[Ollama manifest implementation](https://github.com/ollama/ollama/blob/main/manifest/manifest.go) · [Hugging Face cache layout](https://huggingface.co/docs/huggingface_hub/guides/manage-cache)
