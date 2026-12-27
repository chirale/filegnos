# Linux follow-up — disk usage and model detection

Follow-up runs on December 27, 2026, tested changes prompted by the
[initial Linux field report](linux-storage-and-ai.md). The second run
recognized 38 model containers automatically. The [third run](#third-run-with-chained-symbolic-links)
recognized two more after Filegnos added support for chained symbolic
links. The [model verification run](#model-verification-run) distinguished
11 installed weight files from other containers and detected two truncated
downloads. Coverage is relative to the 40 known containers on this machine.

## Second run

### Environment and scope

The test used Linux 7.2.15, Btrfs, Python 3.14.8, ncdu 2.9.2, and GNU du
9.12. The working tree included changes after `6ea2265` and version 2 of
the extractor. We created a new database in the same private directory
excluded from the first scan. We opened the earlier checkpoint read-only
for comparison.

We ran the tools as an unprivileged user from 3:02 to 3:07 p.m. local time
on a live filesystem. The scan started at `/` and included mounted
subvolumes and `/home` on a different device. We excluded `/proc`, `/sys`,
`/dev`, `/run`, `/tmp`, and the private test directory. This time we passed
the exclusions directly to `Index.scan` using `exclude`.

The metadata scan recorded **1,345,503 paths** in 161.65 seconds without
reading file contents. Filegnos enumerated 118,758 of 118,814 directories.
The 56 permission errors matched the paths reported by ncdu's extended
export. The checkpoint recorded `complete=false`. Regular file totals
exclude 65,457 symlinks and 13 special files.

### Regular file sizes

| Metric (bytes) | Filegnos | ncdu | GNU du |
| --- | ---: | ---: | ---: |
| Apparent size by path | 478,790,396,496 | 478,791,807,444 | 478,795,533,886 |
| Apparent size by inode | 464,520,384,226 | 464,521,795,174 | 464,525,521,616 |
| Additional apparent bytes from hard links | 14,270,012,270 | 14,270,012,270 | 14,270,012,270 |
| Allocated bytes by inode | 466,660,802,560 | 466,662,207,488 | 466,665,930,752 |

The tools agreed on the additional apparent bytes from hard links.
Out of about 435 GiB allocated, Filegnos reported 1.34 MiB less than
ncdu and 4.89 MiB less than GNU du.

- **Filegnos** recorded 1,161,219 names for 1,075,404 distinct device and
  inode pairs. The 72,478 groups with multiple names accounted for 85,815
  additional names. For each metric, the category subtotals from
  `Index.usage("/", metric, limit=1)` summed to the total reported by
  both `usage` and `status`. All recorded regular files had known
  identities and block counts, and sizes were consistent across names
  for the same inode.
- **ncdu** exported 1,161,218 regular files with `--ignore-config -0 -o -`.
  We used `asize` and `dsize`, inherited the parent directory's device ID,
  and counted `hlnkc` entries once per device and inode pair.
- **GNU du** read a NUL-delimited list of regular files from `find`. Three
  processes used the same list with `-B1 --total --files0-from=-`.
  We added `--apparent-size` for logical bytes and `--count-links` to
  count every name. A path disappeared in an earlier attempt. On the final
  attempt, `du` processed all 1,161,218 names representing 1,075,403 inodes
  without errors. The initial `find` reported 56 permission errors.

Including directories and other filesystem objects, ncdu reported
466,930,323,456 allocated bytes and `du -B1 --max-depth=1` reported
466,930,462,720, a difference of 139,264 bytes. This invocation of `du`
exited with status 1 after the 56 permission errors.

### Path-by-path comparison

A separate ncdu export with `-e` reported 478,795,546,852 apparent bytes
by path. Of the files common to both inventories, 1,161,191 agreed in
size and block count. The other 24 also differed in `mtime`, and 23 of
them were under `/home`. Four paths appeared only in Filegnos and three
only in this export.

Changed files accounted for 2,680,724 bytes of the difference in apparent
size. Paths present in only one inventory accounted for another 2,469,632.
Together they explain the entire 5,150,356-byte difference between
Filegnos and this later export.

### Model containers

| Format | First run | Second run | Files declaring tensors | Complete header analysis | Partial header analysis |
| --- | ---: | ---: | ---: | ---: | ---: |
| GGUF | 30 | 30 | 28 | 3 | 27 |
| Safetensors | 5 | 8 | 8 | 8 | 0 |
| **Total** | **35** | **38** | **36** | **11** | **27** |

Filegnos classified **38 containers totaling 261.29 GiB** as `model`, each
with a distinct inode. All 35 files from the first run matched by path and
size. Two GGUF files contained vocabularies with no tensors. One of the 36
files that declared tensors showed signs of an interrupted download. That
left 35 candidates with tensors and no explicit interruption marker,
including one Ollama projector. A header alone cannot establish that the
weights are complete, unique, or usable by a particular runtime.

**Safetensors aliases.** Three of six symlinks pointed directly to regular
files that Filegnos recognized automatically, adding 6,691,867,278 bytes.
The other three led through a second symlink. One chain ended at a missing
path. Two led to regular files still classified as `file`. A separate check
verified file identity and root boundaries, then read 45,400 bytes of header
data from files totaling 379,610,456 bytes. The two headers declared 396
tensors in all. This check left the checkpoint unchanged and brought the
number of known containers to 40.

**Ollama references.** Eleven manifests declared 40 references. Each
expected path matched an indexed file, for 34 distinct blobs. Twelve
blobs classified as `model` accounted for 95.91 GiB and were already
included in the 38 containers. Eleven had the `model` role and one had
the `projector` role. The other references were for configuration or
auxiliary layers. Path matches did not verify blob digests.

**Analysis coverage.** With a 1 MiB per-file limit, the first batch of 985
files in the default priority order found all 38 containers recognized
in this run. A second batch completed the selection used for the initial
report. Across both batches, Filegnos analyzed 24,380 files and read
14,777,985 bytes. It recorded 24,346 `ready`, 27 `skipped`, 7 `error`, and
no `stale` results. Of the 27 partially parsed GGUF files, 26 reached
the array limit and one reached the read limit. Another 1,136,839 files
retained only their initial classification. This run did not compare
whole-file hashes.

Of 336 ONNX candidates, 298 were in test directories. Of 16 `.pth` files
in Python package directories, 13 were classified as configuration files
and three remained possible checkpoints. Neither group counted toward
the 38 containers.

## Third run with chained symbolic links

After the change to alias resolution in a working tree based on `eb6ca96`,
the first batch of 985 files recognized **all 40 previously identified
containers** with the same 1 MiB per-file limit. The `model` category
covered 40 distinct inodes totaling 280,940,290,568 apparent bytes
(261.65 GiB). All 38 files from the second run matched by path, size,
device, and inode.

| Format | Second run | Third run | Files declaring tensors in the third run |
| --- | ---: | ---: | ---: |
| GGUF | 30 | 30 | 28 |
| Safetensors | 8 | 10 | 10 |
| **Total** | **38** | **40** | **38** |

Three of the six Safetensors aliases pointed directly to files, and two
passed through another symlink. The sixth had a missing target and produced
no relationship. The two newly recognized files had been classified as
`file` in the previous checkpoint. Filegnos read 45,400 header bytes from
those 379,610,456 bytes of file data and identified the same 396 declared
tensors as the independent check. The totals came from `Index.search` and
`Index.usage` without manual adjustments.

Two GGUF files were vocabularies without tensors, and a third had an
incomplete download marker. That left 37 candidates declaring tensors
without such a marker, including one Ollama projector. The test did not
verify the integrity of the weights or run the models. Metadata analysis
was partial for 27 GGUF files. Across two batches, Filegnos analyzed
24,382 files, read 14,839,150 bytes, and recorded 24,348 `ready`, 27
`skipped`, and 7 `error` results.

### Scan cross-check

A fresh index recorded 1,346,123 paths in 156.53 seconds. We scanned from
`/` as an unprivileged user with the same six exclusions as in the second
run. The 56 inaccessible directories matched those reported by ncdu.
The table compares regular files against an extended ncdu 2.9.2 export
and three concurrent GNU du 9.12 runs on the same list from `find`.

| Metric (bytes) | Filegnos | ncdu `-e` | GNU du |
| --- | ---: | ---: | ---: |
| Apparent size by path | 478,885,396,507 | 478,885,888,580 | 478,885,881,326 |
| Apparent size by inode | 464,615,384,237 | 464,615,876,310 | 464,615,869,056 |
| Allocated bytes by inode | 466,758,471,680 | 466,758,983,680 | 466,758,975,488 |

All three tools attributed 14,270,012,270 apparent bytes to additional hard
links. Size and block count matched the extended export for 1,161,686 files.
The remaining 15 files common to both inventories also differed in timestamp.
Six paths appeared only in the later ncdu export. Those changes accounted
for the full 492,073-byte difference in apparent size by path.

## Model verification run

On December 27, 2026, we built a fresh index using extractor version 3 in
a working tree based on `0995e49`. We used the same Linux host, unprivileged
account, tools, root and six exclusions as in the second run. System caches
remained in place. The first 986 enrichment attempts took 2.95 seconds and
identified **all 40 known containers**, 30 GGUF and 10 Safetensors. The
1 MiB per-file limit applied to both enrichment batches. Another 23,402
attempts took 8.87 seconds and found no additional containers. Four
non-model paths became stale. The 40 matched the baseline by path, device,
inode, size, mtime and ctime.

### Installed files and downloads

The 40 files totaled 261.65 GiB. Eleven Ollama manifests referenced 34
distinct blobs through 40 resolved references. Only 12 of these blobs were
recognized containers, including 11 weight files (95.04 GiB) and one
projector (0.87 GiB). The remaining 28 containers comprised 12 downloads,
six working copies, eight cached files and two local vocabularies. Path
hints supplied the non-store classifications. We did not run inference.

| GGUF architecture | Files | All files (GiB) | Installed weights | Installed (GiB) | Incomplete (GiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `gemma3` | 5 | 43.61 | 2 | 14.40 | 14.81 |
| `qwen35` | 11 | 135.76 | 4 | 50.52 | 3.90 |
| `qwen3vl` | 1 | 5.72 | 1 | 5.72 | 0 |

Gemma 3 included two Q4_K_M variants, the 12B release (7.59 GiB) and
Heretic (6.81 GiB), a downloaded copy of each and an unfinished F16 file.
The `qwen35` architecture included several Qwen3.8 variants and a repaired
working copy. Two installed tags contained `iq3_xxs` while the GGUF headers
identified IQ3_S. The report keeps registry tags separate from quantization.

### Tensor bounds

Running `models / --verify` took 8.73 seconds and parsed 338,286,923 header
bytes. Thirty-eight layouts passed the range checks, including the two
vocabularies. Two files ended inside a tensor. Counting only tensors that
start beyond the end would miss one damaged tensor in each file.

| Download | Actual bytes | Minimum required bytes | Tensors crossing or beyond EOF | Total tensors |
| --- | ---: | ---: | ---: | ---: |
| Gemma 3 F16 with a `.partial` suffix | 15,904,800,768 | 24,392,811,136 | 663 | 1,065 |
| Qwen3.8 27B Heretic Q4_K_M with a regular `.gguf` suffix | 4,189,368,320 | 16,547,400,032 | 714 | 851 |

### Duplicates, repacked weights and shared storage

The first `models / --compare` pass streamed 234,693,075,316 bytes
(218.57 GiB) across 22 candidate files in 498.29 seconds, including
verification. All 19 whole-file SHA-256 values available from the earlier
independent Gemma and Qwen comparison matched. A second pass checked
the headers and refreshed extent evidence in 9.23 seconds. It reused all
22 hashes. Reading the same saved report took 0.16 seconds.

| Evidence | Pairs | Findings |
| --- | ---: | --- |
| Identical file SHA-256 | 4 | Gemma 3 12B, Gemma 3 Heretic, Qwen3.8 27B and Juggernaut XL |
| Same named tensors with different container hashes | 6 | Three Gemma 4 variants, Huihui, GSQ-RCO and Qwen38 Ara v5 |
| Same fully shared Btrfs extent map | 3 | The identical pairs for Gemma 3 12B, Qwen3.8 27B and Juggernaut XL |

The four identical pairs accounted for **36.67 GiB of extra logical
bytes**. The three shared pairs overlap that total. The fourth pair lacked
a matching shared map. The test did not establish how much space deleting
any file would free.

For GSQ-RCO, the named-tensor comparison recognized a match despite 15
tensors changing position. Four files identified themselves as Qwen38
Ara v5. Only one download matched the installed weights. The repaired
working copy had the same size but different tensor contents. A fourth
file had 188 trailing bytes and also differed in tensor contents.

### Filesystem cross-check

The fresh scan recorded 1,346,686 entries in 146.27 seconds including the
SQLite commit. It made no content reads. The standard ncdu export took
2.44 seconds and the extended export took 2.70 seconds. GNU du took
11.02 seconds for a whole-tree summary. For regular files, `find` took
1.84 seconds and three concurrent du passes took another 4.00 seconds.
Filegnos also persisted an index. These wall times cover different work.

| Regular-file metric (bytes) | Filegnos | ncdu extended | GNU du |
| --- | ---: | ---: | ---: |
| Apparent size by path | 479,974,144,504 | 479,979,641,467 | 479,979,660,439 |
| Apparent size by inode | 465,704,132,234 | 465,709,629,197 | 465,709,648,169 |
| Allocated bytes by inode | 467,848,273,920 | 467,853,778,944 | 467,853,799,424 |

To match Filegnos, we removed 98 nested `.filegnos` state files from
the external totals. All three tools attributed 14,270,012,270 apparent
bytes to additional hard links. Filegnos and ncdu encountered the same
56 inaccessible directories. They agreed on length and block count for
1,162,155 paths. Eighteen files changed size or allocation and timestamp,
four paths disappeared and six appeared between inventories. These changes
accounted for the entire 5,496,963-byte difference by path.
