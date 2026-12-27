# Linux field report — disk usage, source code, and local AI models

On December 27, 2026, we tested Filegnos revision `5def1eb` on Btrfs with
Python 3.14.8. Two findings shaped the work that followed. Counting every
hard link separately added **13.29 GiB** to the apparent size of regular
files. The initial classification also missed **20 GGUF files totaling
163.46 GiB**.

This report describes the original run and the changes it prompted. The
[follow-up report](linux-storage-and-ai-follow-up.md) covers two later runs
on the same machine.

## Scope and method

We ran `Index.scan("/")` as an unprivileged user. A local adapter for
`Index._excluded` skipped `/proc`, `/sys`, `/dev`, `/run`, `/tmp`, and the
private directory used for the test. We applied the same exclusions to
ncdu 2.9.2 and GNU du 9.12. The scan covered mounted subvolumes such as
`/home`, whose `st_dev` differed from that of `/`. The filesystem remained
active throughout the test, so the tools could observe different file versions.

The metadata scan took about 156 seconds. It recorded 1,344,704 distinct
paths and 57 errors. Access was denied in 56 cases, and one path disappeared.
Filegnos enumerated 118,702 of the 118,758 directories it recorded and marked
the checkpoint `complete=false`. In this revision, `tree` could display 0 B
for a directory whose contents it could not enumerate.

## Regular file sizes

| Metric (bytes) | Filegnos | ncdu JSON export | Absolute difference |
| --- | ---: | ---: | ---: |
| Apparent size by path | 478,756,647,782 | 478,765,365,556 | 8,717,774 |
| Apparent size by inode | 464,486,635,512 | 464,495,353,286 | 8,717,774 |
| Additional apparent bytes from hard links | 14,270,012,270 | 14,270,012,270 | 0 |
| Allocated bytes by inode | 466,626,514,944 | 466,635,243,520 | 8,728,576 |

The first two Filegnos totals came from `status.apparent_bytes` and
`status.unique_file_bytes`. For the last row, we summed `nodes.allocated`
(`st_blocks × 512`) once per device and inode pair, `(dev, ino)`. This
revision required a separate calculation. We processed ncdu's `-0 -o -`
export using `asize` and `dsize`, inheriting the device ID from the parent
directory and counting each inode marked `hlnkc` once per device.

- The 1,160,485 regular file paths represented 1,074,670 distinct device and
  inode pairs. Both tools recorded 85,815 additional names. Filegnos found
  72,478 groups with multiple names. For example, `/usr/bin/e2fsck` and its
  three `fsck.ext*` hard links accounted for 356,568 bytes by inode and
  1,426,272 bytes in the original `tree` output.
- Filegnos assigned zero bytes to the 65,449 symbolic links. It recorded
  `/bin` as a link and indexed no paths under `/bin/`.
- With directories and other filesystem objects included, ncdu reported
  466,903,326,720 allocated bytes and `du -B1` reported 466,904,002,560.
  Comparing the original `tree` output directly with ncdu's default total
  would combine three differences in accounting. The tools differed in
  how they counted hard links, which size they used, and which objects
  they included.

Most of the difference for regular files was under `/home`. A second ncdu
export with `-e` allowed a path-by-path comparison. Sizes and block counts
matched for 1,160,376 files. All 89 other paths common to both inventories
also differed in timestamp. The later export added 31 paths and omitted 20.
These changes document concurrent activity. They cannot reconstruct the
filesystem at the time of the first export.

## Changes proposed after the first run

### 1. Use consistent disk usage metrics

The proposal was to add a JSON `usage` command and offer the same three
metrics in `tree`, `browse`, and the API. Keep `logical-paths` as the default,
then offer `logical-unique` and `allocated-unique` to count each known file
identity once. Report which files contribute to the total, missing file
identities or block counts, and any gaps in directory coverage. Save path
and mount type exclusions for subsequent scans.

**Attribution across directories.** For 45,753 inodes, different names
had different categories. To make the category subtotals add up, we
assigned each inode to a single path before grouping. Model and inference
engine categories took precedence, followed by manifests and source code,
then programs and other specific categories, and finally generic files.
We broke ties by choosing the lexicographically first path. This convention
lets a report list aliases and indicate bytes shared across branches
without double-counting them. A parent directory's total already includes
its descendants.

**Context limits.** The command `map / --limit 1000 --max-bytes 1048576`
returned 868 projects, 132 repositories, and `truncated=true`. The output
contained no regular files. We queried SQLite rows of kind `file`
directly. That result motivated a separate `usage` query whose totals
cover the entire selection even when the response lists only one page.

**Small test case.** We created a 64 MiB sparse file with hard links in
two directories, one named with a `.py` extension and one with `.bin`,
plus a symlink to a directory. Filegnos and ncdu agreed on the regular
file totals both before and after we changed the second extension to
`.py` and refreshed the affected subtree. They measured 128 MiB by path,
64 MiB by inode, and 4 KiB allocated. With the symlink included, `du -B1`
reported 8 KiB. Adding `--apparent-size` yielded 64 MiB plus one byte,
or 128 MiB plus one byte with `--count-links` as well. Suggested follow-up
tests included an unreadable directory and reversed traversal order.

### 2. Connect model stores, file formats, and runtime components

For this run, we prioritized model and executable candidates, manifests,
`config.json`, Python files in the development directory, llama and ggml
libraries, files of at least 64 MiB, and blobs of at least 1 MiB.
With a 1 MiB per-file limit, `Index.enrich` read 14,370,833 bytes across
24,235 files. Analysis completed for 24,202 files, reached a limit for 27,
and failed for 6. Another 1,136,250 files retained only their initial
classification. The additional checks below were separate from this count.

| Observation | Proposed change |
| --- | --- |
| In addition to 15 containers with recognizable extensions, further analysis found 20 GGUF files initially labeled `file` (163.46 GiB). | Prioritize signature checks in known stores and for files referenced by manifests. Use size only to schedule analysis. |
| Eleven Ollama manifests referenced 12 recognized model blobs totaling 95.91 GiB. | Record the declared digest, layer role, and matching indexed path. Count a shared blob once. |
| Five extensionless files (6.59 GiB) targeted by `.safetensors` symlinks remained classified as `file`. A separate call to `_safetensors` accepted all five headers. | Use the link name as a hint. Check the indexed regular file's identity and ensure it is within the root before reading it. |
| Of 30 GGUF files, 27 retained category `model` with status `skipped`. Two declared no tensors, and one name ended in `.partial`. | Report format, role, possible download interruption, and parser status separately. Test large arrays, vocabulary files, and interrupted downloads. |
| Of 336 ONNX candidates, 298 were under a `test` directory. At least 16 `.pth` files were in `site-packages`. | Expose test context. Distinguish Python path configuration from possible checkpoints using bounded reads without deserializing pickle data. |
| One `ollama` and two `llama-server` executables were ELF candidates totaling 26.37 MiB allocated. | Distinguish executables, installations, libraries, and weights. Record path and manifest evidence and leave runtime compatibility unknown. |

The `model` category contained 35 files totaling 255.06 GiB, including five
Safetensors files. Recognizing a header cannot establish whether the weights
are usable. The 26.37 MiB figure covered only the three executables. The
Ollama library directories and a local llama.cpp build also contained 60
files classified as `program` with an apparent size of 1.37 GiB. Recording
runtime context separately would preserve those classifications.

### 3. Distinguish project source from installed dependencies

The scan found 148 repositories, 3,134 `project` directories, 3,148
manifests, and 492,964 `source` paths accounting for 6.90 GiB allocated
by inode. Of the source paths, 65,203 included `node_modules` and 150,930
included `site-packages`. A filename extension alone cannot distinguish
project code from installed libraries.

The proposal was to track language separately from project membership and
filter by Git root, nearest manifest, virtual environment, cache, and
dependency status. Coverage matters when reporting abstract syntax tree
(AST) results. The 516 Python files analyzed in this sample yielded 5,318
symbols and 3,649 relationships. A useful test would put a nested project,
a virtual environment, and a hard-linked package in one monorepo. Changing
the query filters should leave the saved inventory intact.

### 4. Separate duplicate content from reclaimable space

The 35 files in category `model` had distinct inodes. Of these, 21 shared
a size with at least one other file. An external check computed SHA-256
digests for those 21 files and checked identity, size, and timestamps before
and after reading each file. It read 203.16 GiB of logical data and found
**four pairs with matching digests**. Counting one file per pair would
reduce the apparent total by 39,374,225,276 bytes (36.67 GiB).

For three pairs, `btrfs filesystem du --raw` reported zero exclusive bytes
for both files. In the fourth pair, one file had 6.81 GiB of exclusive
data and the other had none. Other references may exist outside the set,
including in snapshots. These measurements do not establish how much
space deletion would free.

We proposed keeping inode-based accounting for routine disk usage
queries and making content comparison opt-in. Group files by size first,
reuse digests only while the recorded file identity and metadata still
match, and report extent sharing separately where available. Leave
reclaimable space unknown when the evidence is insufficient.
