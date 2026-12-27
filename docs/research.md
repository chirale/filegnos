# Design notes for a local filesystem index

A developer searching for a Python definition may find a copy in a virtual
environment before the one in the working tree. An agent looking for a model
may need to follow several manifests to the same blob, whose name gives no
clue to its format. Each tool that starts from a directory listing has to
recover that context.

Filegnos keeps the inventory and the evidence behind its classifications in
SQLite. A terminal user and a local client can query the same observations,
check which paths the scan covered, and decide what still needs a direct read.
The [guide](guide.md) covers the commands. These notes explain the design,
its limits, and the work that would be needed to support native change tracking.

## How the index works today

```text
Directory walk and file metadata
             |
             v
SQLite inventory and scan coverage -----> CLI, terminal browser, local API
             |                                          ^
             v                                          |
Pending regular files --> bounded reads --> saved evidence and relationships
```

1. **Inventory.** A scan records paths, file types, sizes, timestamps, and
   available file identifiers. The first classification uses metadata such
   as names and directory entries. The scan commits before the CLI starts
   its optional content analysis. Use `scan ROOT --enrich 0` to stop there.
2. **Enrichment.** Workers read selected regular files within a per-file byte
   limit. A Python source file must fit in the budget for a full parse. A GGUF
   header can yield useful fields even when the remaining metadata exceeds
   the budget. The browser can raise the priority of a subtree. Queries over
   the socket cannot change priorities.
3. **Queries.** Clients can filter paths, inspect a classification, follow
   recorded relationships, or request a compact map. Queries read the saved
   inventory. Opening a source file to verify a proposed edit is a separate
   step for the client.

### What the evidence supports

| Observation | Supported interpretation | What still needs checking |
| --- | --- | --- |
| A directory has a child named `.git` | Filegnos marks a likely working tree. [Git allows a file or directory at this path](https://git-scm.com/docs/gitrepository-layout). | The marker alone cannot validate a repository or identify every bare repository. Each file keeps its own classification. |
| A supported manifest declares a package and a parsed Python file imports a module | The index records separate `declares_dependency` and `imports` relationships. | A module name may differ from the package name. Missing imports in the analyzed subset cannot establish that a dependency is safe to remove. |
| A file has a model extension or a recognizable header | The extension suggests a candidate. Header checks can identify the container and extract selected metadata. | A tensor count cannot establish that the weights are complete or that a given runtime can load them. |
| A file has a known engine name and executable characteristics | The evidence can identify a possible inference engine. | A successful launch and compatibility with a specific model require separate tests. |

`quick` preserves the initial classification. The effective classification
can change after enrichment. Check `evidence`, `semantic_status`, and the
extractor's metadata before interpreting `confidence`. The scores are
heuristics without a calibrated probability scale. For example, an explicit
MLX field in a configuration file records a claim by that file. Filegnos
does not run MLX to validate it.

The index also separates **path context** from **file identity**. Two hard
links can put the same file under different project roots. A source filter
must respect each path's context, while a unique-byte total should count a
known device/inode pair once within the requested subtree. Neither
identity nor allocated block counts establish which blocks a deletion would
free. See the [disk usage guide](guide.md#disk-usage) for the available metrics.

### What changes invalidate a result?

Filegnos compares the saved size, `mtime`, `ctime`, device, inode, mode, and
link count of a regular file against the next observation.
A matching fingerprint allows reuse of earlier analysis but cannot prove
byte-for-byte equality. An extractor version change invalidates derived
results even if the files stayed the same.

Timestamps serve different purposes. On Linux, `ctime` records a status
change, creation time may be unavailable, and mount options affect access
time updates. Reading a file can itself affect its access time. Filegnos uses
recency to prioritize work. Queue order does not measure relevance to a query.
See the [Linux inode documentation](https://man7.org/linux/man-pages/man7/inode.7.html).

A full scan still walks the directory tree. Editing a file need not change
the modification time of its parent directory. Skipping entire subtrees
based on that timestamp could miss edits. With `--changed`, the caller
supplies the paths to reconcile. The scanner normally revisits their parent
subtrees, which can include many siblings. It can start higher for a missing
directory or a newly created path, and changes to exclusions can force a
full scan. Recomputing totals and checking aliases can also involve the
rest of the root.

Scanning a subtree of an indexed root refreshes a view of that root.
Scanning a larger root consolidates existing roots inside it in a single
transaction. The owning root controls exclusions. If a directory cannot be
enumerated, the index retains earlier observations under that directory
and records a coverage gap. A transaction that rolls back leaves the prior
checkpoint in place.

If a file disappears or fails a fingerprint check during enrichment,
Filegnos marks it `stale` and removes it from the pending queue. A scan that
observes the file again requeues it. Successful enumeration of its parent
can confirm its removal.

A root's `generation` advances when a scan commits. Enrichment can change
results without advancing that number. A complete scan describes the
configured scope at scan time. It cannot guarantee that every file has
been analyzed or that a later lookup reflects the current disk state.

### Storage and local access

Keep the SQLite database on a local filesystem. [SQLite write-ahead
logging](https://sqlite.org/wal.html) allows concurrent readers and one
writer at a time. A SQLite WAL checkpoint copies committed changes into the
database file. A Filegnos checkpoint is the saved inventory with its scan
generation and coverage.

The default database, `~/.filegnos/index.sqlite`, belongs to the current
user and is shared across working directories. A background writer handles
polling and enrichment. The server processes requests sequentially through
a separate read-only connection. Clients can see an empty index until the
first scan commits.

The [local API](api.md) supports a read-only subset of JSON-RPC over Unix
domain sockets. Use the stream transport for paginated queries and check
`capabilities` before using optional datagrams. Separate requests can see
different data. For a reproducible export, query a fixed checkpoint with
no active writers.

Keep both the database and socket directory private. Older paths and derived
metadata can remain visible after access to a directory changes. Run the
scanner with the same privileges as its intended clients.

## Design choices informed by other tools

These comparisons describe design choices only. Relative performance would
require a controlled benchmark.

| Design question | Relevant precedent | Implication for Filegnos |
| --- | --- | --- |
| How can name searches avoid scanning every path? | [plocate](https://plocate.sesse.net/) narrows candidates with an inverted trigram index. | Measure the current SQLite substring search on large inventories before adding another index. |
| Where should format knowledge live? | Apple's [Spotlight design](https://developer.apple.com/library/archive/documentation/Carbon/Conceptual/MetadataIntro/MetadataIntro.html) separates metadata importers from search. | Keep format-specific parsing separate from inventory collection. A file can be useful with metadata alone. |
| How should a browser account for hard links? | [ncdu](https://dev.yorhel.nl/ncdu/man) distinguishes apparent size, disk usage, and shared hard links. | Compare the same set of regular files and the same accounting rules. The [Linux follow-up](linux-storage-and-ai-follow-up.md) documents changes between scans. |
| What should fit in a small code map? | [Aider](https://aider.chat/docs/repomap.html) ranks repository relationships and uses a token budget. | Filegnos orders entries by category and apparent size and limits serialized bytes. Measure whether small, relevant files fall outside the [map](guide.md#context-maps). |

## Proposed native backends

The current scanner uses `os.scandir`. The server's `--watch` option polls
roots. The following designs would require new backends and recovery tests.

| Platform | Proposed source of changes | When to fall back to enumeration |
| --- | --- | --- |
| Windows with NTFS | Evaluate [MFT record enumeration](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_enum_usn_data) for the initial inventory and [USN journal reads](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_read_usn_journal) for updates. [Everything](https://www.voidtools.com/support/everything/indexes/) uses the journal to monitor indexed NTFS volumes. | Access is unavailable, the journal has been replaced, or the saved position has expired. |
| macOS | Start with a directory walk. Save the volume identity and last processed event ID for a [per-disk FSEvents stream](https://developer.apple.com/library/archive/documentation/Darwin/Conceptual/FSEvents_ProgGuide/UsingtheFSEventsFramework/UsingtheFSEventsFramework.html). | Revisit affected subtrees on coalesced events. Rescan monitored directories after dropped events or loss of event history. |
| Linux | Use [inotify](https://man7.org/linux/man-pages/man7/inotify.7.html) watches for selected directories. Evaluate [fanotify](https://man7.org/linux/man-pages/man7/fanotify.7.html) separately for mount or filesystem monitoring where supported. | inotify directory watches are nonrecursive. Reconcile after downtime, queue overflow, or gaps in watch coverage. |
| Removable media and network shares | Retain periodic directory walks with explicit work limits and a local database. | Recheck volume identity and coverage after a disconnect before reusing prior observations. |

A durable journal would need a recovery protocol. Save a starting position
before the initial walk. Replay intervening changes before marking the
inventory current through a given position. Commit the volume identity,
journal identity, cursor, and corresponding index updates together. A rename
can affect two directories, and an atomic replacement can change which file
a path names. Use events to locate paths that need another observation.

If the backend can no longer account for every change since the saved
position, record the gap and rescan the affected scope. [Watchman's
recrawl procedure](https://meta.github.io/watchman/docs/troubleshooting)
illustrates this recovery strategy.

## Evaluation plan

The [historical benchmark](guide.md#historical-benchmark) covers one
warm-cache run. The following tests would address different questions.

1. **Scale and latency.** Build reproducible fixtures with 10,000, 100,000,
   and 1 million entries. Include small files, large sparse files, deep
   trees, and hard links. Record hardware, filesystem, OS, permissions,
   background scanning, and cache state. Report initial scan time, time to
   the first usable result, enrichment time, reopen time, median and 95th
   percentile query latency, peak memory, database size, and bytes read.
2. **Reuse.** Compare an unchanged refresh with a controlled set of 100
   edits. Report entries visited separately from files reparsed. Match
   cache state and scope when comparing against a directory walk or a
   disk usage tool.
3. **Recovery.** Test renames, deletions, atomic replacement, unreadable
   directories, interrupted writes, links, and files modified during a
   read. For future backends, include volume changes and event loss.
   Check the resulting paths and coverage flags against an independent
   inventory.
4. **Classification.** Label a corpus that includes Git worktrees, media
   in repositories, large files unrelated to models, renamed executables, and
   Safetensors files from different frameworks. Report precision and
   recall separately for container formats and candidate roles.
5. **Agent workflows.** Run each task with standard tools alone, with
   index queries enabled, and with a context map as well. Measure
   verified outcomes separately from search effort, token use, and elapsed
   time. The
   [agent studies and proposed experiment](../REFERENCE.md) explain
   how to isolate the contribution of each tool.
