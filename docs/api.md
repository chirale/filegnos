# Filegnos local API v1

A local client can use the same SQLite inventory as the CLI. For example, an
agent can request a small map of a project, inspect a candidate file, and
check which imports the parser found. The API returns saved observations.
Check coverage and freshness before relying on a result, especially when a
search returns no matches.

The server accepts read-only requests over Unix domain sockets. It has no
HTTP or TCP listener. Clients can query **all roots in the selected database**.
Use separate OS accounts, home directories, and databases for clients that
need different access. Processes running under the same account share access.

## Start the server

The optional [terminal atlas](tui.md) queries the read-only socket API.
Its reusable `filegnos_client.Client` package has no
server imports or third-party dependencies and returns decoded RPC results
with typed transport, protocol and remote exceptions.

On Linux and macOS, [the checkout launcher](tui.md#one-terminal-on-linux-and-macos)
can host a stream service while the atlas is open. It leaves background
enrichment disabled. Use `serve` for a service independent of the atlas.

From the repository root, use Python 3.11 or later to index the checkout and
start the server. Leave this terminal open.

```sh
python -m filegnos scan .
python -m filegnos serve --datagram
```

The database defaults to `~/.filegnos/index.sqlite`. To select a different
database, pass `--db PATH` before `scan` and `serve`. The `serve` and `request`
commands use `~/.filegnos/run/index.sock` regardless of the database or working
directory. Only one server can own this path at a time. Stop it before
serving a different database. The standalone client defaults to the same
endpoint and also accepts `Client(socket_path=...)` for a custom service.

`capabilities.database` gives the absolute path of the database selected
by the server. For [user-confirmed scans](tui.md#scan-a-directory), the
atlas opens that database locally through a separate writer. The socket
API has no scan method. The atlas disables scanning for custom endpoints
and older API v1 servers that omit this field.

In a second terminal in the same directory, ask the server which transports,
methods, metrics, and limits it supports. These examples use POSIX shell quoting.

```sh
python -m filegnos request '{"jsonrpc":"2.0","id":1,"method":"capabilities"}'
python -m filegnos request '{"jsonrpc":"2.0","id":2,"method":"context","params":{"path":".","max_bytes":8192}}'
```

The low-level `filegnos.ipc.request` helper uses the stream socket and returns
the decoded response envelope for calls with an ID. Check for an `error`
field before accessing `result`. The independent
[`filegnos_client.Client`](tui.md#build-another-client) instead returns the
result directly and raises exceptions on errors.

```python
from filegnos.ipc import request

response = request({
    "jsonrpc": "2.0", "id": 3, "method": "status"
})
if "error" in response:
    raise RuntimeError(response["error"])
for root in response["result"]["roots"]:
    print(root["path"], root["generation"], root["complete"])
```

### Refreshing the index

To poll a directory for changes, stop the first server and start it again
with `--watch`. Repeat the flag for additional roots.

```sh
python -m filegnos serve --watch . --interval 30 --enrich-batch 10
```

The server opens the socket before starting the background writer. That
writer scans watched roots and repeats the metadata walk at the configured
interval. The next interval starts when the pass finishes
(default 30 seconds, minimum 1 second). The server also processes up to
10 pending files per enrichment batch by default, even without `--watch`.
It waits at least one second between batches. If another writer holds the
database past SQLite's lock timeout, the server logs the conflict and retries
enrichment on the next batch. Set `--enrich-batch 0` to disable this work.

The server handles one client at a time on a separate read-only SQLite
connection. Each query sees committed data as of the start of its read.
A new database may appear empty until the first scan commits. For a stable
inventory across several calls, omit `--watch`, set `--enrich-batch 0`, and
pause other writers.

## Methods

All parameters are named. For methods that accept pagination, `limit`
defaults to 100 and `offset` to 0. A path such as `.` is relative to the
**server's working directory**. Use absolute paths when client and server
start in different directories.

| Method | Parameters | Result |
| --- | --- | --- |
| `capabilities` | None | API version, database path, endpoints, active transports, limits, metrics, and method names |
| `status` | None | Root checkpoints, coverage errors, node counts, analysis states, and storage totals |
| `get` | `path` | Metadata, classification evidence, and extracted details, or `null` for an unindexed path |
| `children` | `path`, `metric`, `limit`, `offset` | Immediate children in descending order of `usage_bytes` |
| `usage` | `path`, `metric`, `limit`, `offset` | Subtree totals with paginated branch, alias, and coverage details |
| `search` | `query=""`, `category=null`, optional filters, `summary=false`, `model_order=false`, `limit`, `offset` | A list of nodes, or an object with `nodes` and `summary` |
| `source_groups` | Optional `kind` or `group`, `limit`, `offset` | Source groups with totals, or a page of files in one group |
| `engines` | `grouped=false`, `limit`, `offset` | Indexed inference engine candidates and related commands |
| `relations` | `path`, `limit`, `offset` | Static relationships recorded for this path and the evidence for each |
| `context` | `path`, `max_bytes=8192`, `limit=100` | A compact map with relative paths, available symbols and relationships, and coverage and truncation flags |

### Search and inspect

This request lists up to five Python files outside recognized dependency,
virtual environment, and cache directories.

```json
{"jsonrpc":"2.0","id":4,"method":"search","params":{"language":"python","dependency":false,"venv":false,"cache":false,"summary":true,"limit":5}}
```

- `query` matches a literal substring of the stored path using SQLite's
  `lower()`. It does not search file contents or symbol names.
- `category` matches the current classification. `language` uses the source
  language recorded during metadata classification.
- By default, matches are ordered by descending `tree_size`, then path.
  When `capabilities.model_order` is true, clients can request
  `model_order=true` with `category="model"` or `category="model_candidate"`.
  This Boolean option sorts all matches by `model_identity.display_name`
  (case-insensitive), saved whole-file SHA-256 and path before applying
  `offset` and `limit`. Within each name, files with a digest come first.
  Omit the option when the server does not advertise it.
- `repository` and `manifest` match the exact paths of the nearest indexed
  Git root and project manifest, respectively.
- Omit a Boolean filter (`venv`, `cache`, or `dependency`) to include both
  values. A value of `false` explicitly excludes that context.
- With `summary=true`, `summary.matches`, `summary.sources`, and `summary.ast`
  cover all matching paths before pagination. Use the Python abstract syntax
  tree (AST) counts to check how many eligible files have been parsed.
  `summary.ast.stale` counts Python files awaiting a rescan after an identity
  check failed. The same state appears in the node's `semantic_status` and
  in the `semantic` counts returned by `status` for the whole database.

The [context map](guide.md#context-maps) selects nodes by category and apparent
size. Its `coverage_complete` flag describes the owning root. Check `truncated`
for omitted nodes and `details_truncated` on individual entries for shortened
lists of symbols or relationships. For more detail, resolve a relative entry
against the map's `path` and call `get` or `relations`. The original extraction
can also be partial.

### Browse source groups

Check for `source_groups` in `capabilities.methods`. This optional method
uses the saved `source` category across all roots.

```json
{"jsonrpc":"2.0","id":9,"method":"source_groups","params":{"kind":"git","limit":20}}
```

The result contains `groups` and `summary`. Each group includes a `group`
identifier, `path`, `kind`, `repository`, `manifest`, `application`, context
flags, `files` and logical `bytes`. A nested checkout starts a new Git
project. Project manifests below dependency, environment or cache boundaries
do not create new applications. A group can retain several context flags.
Each file counts toward one kind, in descending precedence of `cache`,
`dependency`, `venv`, `git`, `application`, then `loose`. Git groups include
applications in a checkout. The `application` filter selects those outside Git.

`summary.groups` counts groups matching the optional `kind` filter before
paging. Other totals cover all groups. They include `files`, `bytes`,
`repositories`, `applications` and file counts in `by_kind`.
Pass one returned `group` identifier without `kind` to get `nodes` ordered
by descending file size and then path. `summary.matches` counts files in
that group. Use `get` with a node's path for full evidence.

### Read relationships

- Python imports and declared dependencies identify names. They do not
  establish which file a runtime loads.
- A `safetensors_alias` relationship points from a `.safetensors` symlink
  to the final regular file in `target`. For a direct link, `evidence` is
  a string. For a chain, `evidence.via` lists intermediate links in order.
  Check the target with `get` to see what the parser found.
- An `ollama_blob` relationship gives the declared digest in `target`, the
  role in `evidence.role`, and the matching indexed path in `file` or
  `null`. A path match does not verify the digest. The `ollama` field in
  the `status` result summarizes references and unique bytes.
- A node from `get` or `search` can include `engine_context`. It records
  clues about runtime components. For a recognized command, the context
  keeps `role="executable"` and gives its function in `command_role`.
  This matches the `role` field in the shorter `engines` response.

### List engine candidates

Check for `engines` in `capabilities.methods` before using this extension to
API v1. Older servers can support `search` without supporting `engines`.

```json
{"jsonrpc":"2.0","id":6,"method":"engines","params":{"limit":20,"offset":0}}
```

The result lists indexed files across all roots in path order by default.
The Python equivalent is `Index.engines(limit=20, offset=0)`. When
`capabilities.engine_grouping` is true, `grouped=true` orders runtime families
before clients and agents, then by engine, role and path, before pagination.

- `engine`, `role`, and `evidence` describe the likely application and command.
  Roles include `server`, `cli`, `gui`, `agent`, `client`, and `unclassified`.
  A client such as OpenCode can appear alongside a server.
- `path`, `root`, `kind`, `mode`, `dev`, `ino`, `size`, `mtime_ns`, and `ctime_ns` identify
  the file as observed at the checkpoint. Multiple installations can yield
  multiple rows for one engine.
- Optional `producer`, `version` and `metadata_path` come from a single
  matching indexed package. Supported records include adjacent
  `package.json`, `pyproject.toml` and Python
  installation `.dist-info/METADATA` files. The producer may be a declared
  author or publisher. Missing or ambiguous fields stay absent. The
  [terminal atlas](tui.md#directory-search-and-evidence) can fill a missing
  producer from its own Library and marks that attribution with `*`.
- `runtime_compatibility` is always `"unknown"`. The query does not walk
  directories, run commands, or contact services. The consumer must check
  the current file, permissions, and compatibility before use.

Use `status` to check coverage. Follow the [pagination limits](#limits-and-pagination)
and reduce `limit` on error `-32001` before retrying the same offset.

### Inspect model evidence

With `capabilities.model_order` enabled, this request puts files with the
same display name and whole-file digest together across the result set.

```json
{"jsonrpc":"2.0","id":10,"method":"search","params":{"category":"model","model_order":true,"limit":10}}
```

For recognized models and model candidates, `get` and `search` return
`model_identity` with architecture, model name, variant, quantization,
source, role, tags, download status and evidence. The `display_name` field
adds the parent folder to generic filename hints such as `model.onnx`.
Missing identity fields can be `null`. Check
`tags_truncated` before interpreting a list of registry tags as exhaustive.
`details.metadata` can include saved `layout`, `storage` and `comparison`
objects. The `filename:stem` and `path:huggingface_snapshot` evidence flags
identify name hints derived from the path. A name alone does not promote a
candidate to a recognized model.

An optional `model_identity.framework_claim` of `"mlx"` records a declaration
in the Safetensors header or an adjacent indexed configuration. The evidence
list identifies the source with `header:framework_claim:mlx` or
`config:framework_claim:mlx`. The top-level `format` remains the container
format. This field carries no guarantee of runtime compatibility.

When available, `details.metadata.comparison.sha256` covers the entire file.
`comparison.tensor_sha256` covers named tensors. An Ollama manifest gives
a declared digest, which Filegnos can record before it hashes any file.
The socket API never starts a file comparison.

In Python, `Index.models(path=None)` returns a checkpoint report.
`Index.verify_models(path=None, compare=False, hash_all=False)` requires a
writable index and returns the report with a `verification` section.
`compare=True` selects potential duplicates by size or tensor schema.
`hash_all=True` includes every recognized model in scope, even unique files.
Each uncached digest requires reading the entire file.
The [model guide](guide.md#verify-and-compare-models)
describes the groups, read limits and scope. Check for `stale` files and
`concurrent_updates` before treating a pass as complete.

### Measure disk usage

```json
{"jsonrpc":"2.0","id":5,"method":"usage","params":{"path":".","metric":"allocated-unique","limit":10}}
```

Both `usage` and `children` default to `logical-paths`. The other metrics,
`logical-unique` and `allocated-unique`, count each known device and inode
pair once within the requested subtree. `tree_size` always uses logical bytes
per path. See [disk usage](guide.md#disk-usage) for hard link attribution.

Only regular files contribute to `total_bytes` and `categories`. These totals
cover the entire selection. The same `limit` and `offset` apply separately
to `branches`, `aliases`, and `gaps`. Use `branch_count`, `alias_count`, and
`gap_count` to determine how many entries remain. Check both
`coverage_complete` and `measurement_complete` before using a subtotal.

### Limits and pagination

| Parameter | Accepted values |
| --- | --- |
| `limit` | Integer from 1 to 200 |
| `offset` | Integer from 0 to 1,000,000,000 |
| `context.max_bytes` | Integer from 512 to 60,000, applied to the compact JSON result before adding the RPC envelope |
| `query` | Up to 4,096 characters |
| `category`, `language` | Up to 128 characters each |
| `path`, `repository`, `manifest` | Up to 32,768 characters each |

String parameters cannot contain NUL. If supplied, `language`, `repository`,
and `manifest` must be nonempty. The frame limit also applies. A very long
path can make the map header exceed a small `max_bytes` budget.

Pagination does not pin a snapshot across calls. A scan can change the
root's `generation`. Enrichment can change search results without changing
that generation. Use a stable inventory when missing or duplicate entries
would affect the result.

## Wire protocol

The server implements a subset of [JSON-RPC 2.0](https://www.jsonrpc.org/specification).
Send one UTF-8 JSON object with `jsonrpc` set to `"2.0"`, a string `method`,
and an optional `params` object. Batches, positional parameters, unknown
parameters, and nonstandard constants such as `NaN` are rejected.

Include an `id` to receive a reply. The value can be an integer, a string
of up to 512 characters, or `null`. A valid request without an `id` is a
notification and receives no reply.

- **Stream (`SOCK_STREAM`).** Open one connection per request. End the
  request with a newline and read one newline-terminated response. The
  server closes the connection afterward. Each frame can contain at most
  65,536 bytes including the newline. The server allows one second to
  receive the entire request, including partial writes.
- **Datagram (`SOCK_DGRAM`).** With `--datagram`, the server also tries to
  bind `~/.filegnos/run/index.sock.dgram`. Check `transports.datagram` and
  `datagram_error` in the capabilities result. Bind a client endpoint in a
  private directory so the server can reply.
  Send one object per datagram, optionally followed by a newline. The OS may
  impose a smaller limit than 65,536 bytes. The protocol provides no
  fragmentation or retransmission.

### Socket paths and permissions

Use an absolute, trusted home directory. On POSIX, the current user must
own it and group and other users must have no write permission. Filegnos
checks both `~/.filegnos` and `~/.filegnos/run` for links and requires private
directories owned by the current user (use `0700`). The server creates missing
directories, restores private permissions on `~/.filegnos`, and refuses a
shared `run` directory. It sets both sockets to `0600`. Before connecting, the
client checks that the endpoint is a private socket owned by the current
user. Client checks never create files or change permissions.

The [Linux isolation tests](validation.md#linux-socket-isolation) check
stream and datagram access in both directions between two unprivileged UIDs,
including when the accounts share a group. Processes with the same UID share
access to the index.

On Linux and macOS, `serve` and `./filegnos.sh` take an exclusive lock on
`~/.filegnos/run/index.lock` before opening the database. The kernel releases
the lock when the owner exits, including after a crash. The empty file stays
in place so competing processes lock the same inode. Leave it there.
The launcher reuses a running API v1 service. A second `serve` exits with an
error, even with a different `--db`.

At startup the lock owner checks any existing socket before binding. It must
be private, owned by the current user, have a single link and remain unchanged
throughout the checks. Only connection refusals on **both** datagram and
stream probes allow recovery. This also protects older servers that have
bound a socket but have yet to start listening. A timeout, permission error,
symbolic link or unrelated file prevents replacement. The same rules apply
to `index.sock.dgram` when `--datagram` is requested. Failure to enable that
optional transport is reported in `capabilities`.

On shutdown the server checks the device and inode before removing its own
endpoints. Clients never remove sockets. Windows still refuses to replace
existing endpoints.

The full path must fit the operating system's Unix socket address limit.
On Windows, access depends on directory ACLs and the system must support
Unix domain sockets. The Winsock adapter for Python builds without
`socket.AF_UNIX` requires a path shorter than 108 encoded bytes.

## Errors

For a missing or refused socket, a timeout or a suspected database problem,
see [connection and index checks](tui.md#connection-and-index-checks).
The following codes apply when the service returns a JSON-RPC error.

| Code | Meaning |
| --- | --- |
| `-32700` | Invalid JSON or UTF-8 |
| `-32600` | Invalid request, missing stream terminator, or oversized request |
| `-32601` | Unknown method |
| `-32602` | Invalid or unknown parameters |
| `-32603` | Internal error |
| `-32000` | Index operation failed, for example because a map path was unindexed |
| `-32001` | Response too large. Reduce the page size or narrow the query where possible. |

The `request` command exits with status 1 for an RPC error, 2 for an argument
or local I/O error, and 130 on a keyboard interrupt.

### Optional Python helpers for local callers

Use `Index.engines()` or the read-only `engines` RPC to list saved commands.
When an older API v1 server omits this method from `capabilities.methods`,
`filegnos.engine_catalog.legacy_candidates(search)` can adapt a client's
paginated `search(query, category=...)` iterator of `(Path, node)` pairs.

The separate `filegnos.engine_scan` module reads current filesystem metadata
only when the caller invokes it directly. `command_directories(folders)`
suggests directories by checking literal command paths. Use
`installation_directories(home, path_entries)` to also check conventional
locations and `omlx_locations(home)` for the expected macOS launchers.
`scan_dwarfstar(root, detailed=True)` and `scan_dwarfstar_roots(roots)`
look for DwarfStar commands
within caller-selected directories. The default limits are six levels and
50,000 entries shared across the supplied roots. Check `truncated` before
assuming a single result is unique. These helpers never start commands,
update the index or run in response to an RPC.
