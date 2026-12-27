# Filegnos development priorities

The [initial Linux field report](docs/linux-storage-and-ai.md) identified
four changes to investigate. The [follow-up runs](docs/linux-storage-and-ai-follow-up.md)
document the results on the same machine.

## Open work

- [ ] **Extend optional model comparison to other regular files.** Keep routine
  disk accounting based on file identity. For an explicit content check,
  group distinct inodes by file size and compute SHA-256 digests only for
  groups with multiple candidates. Check identity, size, and timestamps
  before and after each read. Invalidate cached digests when these change.
  Report logical bytes with matching digests separately from shared extents
  where the filesystem exposes them. Leave reclaimable space unknown when
  there is insufficient evidence.
- [ ] **Test general file comparison** with hard links, independent copies, files
  modified during comparison, and reflinks or snapshots on filesystems
  that support them.

The original external comparison read 203.16 GiB. For three of the four
pairs with matching digests, Btrfs reported zero exclusive bytes for both
files. This is why a duplicate file count alone cannot predict how much
space deletion would free.

## Implemented since the initial report

| Capability | Observation that motivated it |
| --- | --- |
| [Model identity, installation evidence, integrity and duplicate comparisons](docs/guide.md#verify-and-compare-models) | Architecture totals included working copies and downloads. A truncated GGUF file had no download marker. Three pairs of identical files shared all mapped blocks. |
| [Disk usage metrics and JSON output](docs/guide.md#disk-usage) | Counting every name added 13.29 GiB to the apparent size of regular files. |
| [Model store, container, and runtime identification](docs/guide.md#model-files-and-runtimes) | The initial classification missed 20 GGUF files totaling 163.46 GiB. Header checks and manifest references provided additional evidence. |
| [Source and dependency filters](docs/guide.md#source-code-and-projects) | Of the source paths, 65,203 included `node_modules` and 150,930 included `site-packages`. Filtering on project context helps narrow the search. |
