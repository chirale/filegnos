# Cross-platform validation

A successful test run can include skips. To check whether a specific
environment exercised real sockets, hard links, and other filesystem
features, inspect the capability report for that run.

## Run the checks locally

From the repository root, use Python 3.11 or later. These checks use the
standard library. The [two-UID check](#linux-socket-isolation) also needs Docker.

```sh
python -B -m unittest discover -v -p 'test_filegnos*.py'
python -B tools/check_filegnos.py --output .filegnos/test-report.json
python -B tools/check_filegnos.py --require-platform-capabilities
python -B tools/benchmark_filegnos.py --files 100 --output .filegnos/benchmark-smoke.json
```

The first command runs the suite. The second runs it again and writes a JSON
report. Both allow skips. The third checks the required platform capabilities
and writes to the same default report path. It exits with a nonzero
status if the suite fails, no tests run, or a required capability remains
unverified. To require only specific capabilities, repeat `--require`.

```sh
python -B tools/check_filegnos.py --require unix_stream --require unix_datagram
```

The 100-file smoke test checks the benchmark workflow and its assertions.
Keep its output separate from the [historical benchmark](guide.md#historical-benchmark).
Git ignores local reports under `.filegnos/`.

## Linux socket isolation

The Linux CI jobs also require [two socket tests](../tools/linux_uids.py)
with distinct UIDs. Run the same checks locally as an ordinary user with
access to a Linux Docker daemon.

```sh
python -B tools/check_filegnos.py --require-platform-capabilities --require linux_uid_isolation
```

For just the two tests, run `python -B -m unittest -v tools.linux_uids`.
Docker pulls the official Python Alpine image matching the interpreter's
major and minor version if needed. Each transport runs in a disposable
container with networking disabled. The tests send the Python sources over
standard input and store the homes in memory. They mount no host directories
and create no host accounts.

Each test starts two Filegnos servers with distinct markers in their indexes.
The clients and servers run as UIDs 10001 and 10002 with no effective Linux
capabilities. The test sets `umask 000` and runs both configurations.

| Home mode | Primary groups | Expected boundary |
| --- | --- | --- |
| `0700` | Separate GIDs 10001 and 10002 | Each user can traverse only their own home. |
| `0755` | Shared GID 20000 | Both can traverse the homes. Only the owner can enter `.filegnos`. |

In both directions, a search must return only the user's own marker before
and after an attempt to reach the other socket directly. Linux must return
`EACCES` from `connect` for streams and `sendto` for datagrams. A timeout,
missing socket, or unavailable transport fails the test. The stream test
also checks that `request` rejects the other user's `HOME`. Both tests verify
ownership, permissions, and socket cleanup at shutdown.

The report records `test_stream` and `test_datagram` separately under
`linux_uid_isolation`. Both must pass when required. Without
`--require linux_uid_isolation`, the runner leaves these tests marked
`not_run` and does not invoke Docker.

## Read the capability report

The [test runner](../tools/check_filegnos.py) records the platform, Python
and SQLite versions, test counts, individual outcomes, and reasons for skips.
Each entry under `capabilities` lists the tests that support it. Every listed
test must pass for `verified` to be true. If a test is renamed or removed
without updating the list, the report marks it `not_run`.

| Capability | What the tests exercise | Linux and macOS | Windows |
| --- | --- | --- | --- |
| `unix_stream` | Stream sockets, framing, pagination, SQLite queries, context maps, and reads during scans and enrichment | Required | Required |
| `unix_datagram` | Datagram round trips, malformed JSON, and an unsupported method | Required | Optional |
| `socket_recovery` | Restart after a killed server, simultaneous launches, live and unresponsive endpoints, unsafe paths and changes during probing | Required | Inapplicable |
| `linux_uid_isolation` | Cross-user stream and datagram access with separate and shared groups | Required in Linux CI only | Inapplicable |
| `posix_permissions` | Retention of saved entries under an unreadable directory, socket permissions, and private SQLite, WAL, and SHM files under a permissive umask | Required | Inapplicable |
| `symlinks` | Recording directory symlinks without descending into them and declining to read through a file symlink | Required | Optional |
| `hardlinks` | Separate logical byte counts by path and by file identity | Required | Required |
| `filesystem_races` | A file changed during a read, replaced before opening, or removed before analysis | Required | Required |

Check `required_capabilities` and `unmet_capabilities` alongside
`summary.successful`. A successful run can still leave optional capabilities
unverified. Tests inject changes at specific points during I/O. They cover
those cases only. Simulated reparse points and enumeration failures do not
replace tests with actual links and directory permissions.

### When a check is skipped

- On POSIX, run as an ordinary user. A process that can read a directory
  with mode `000` skips the access denial test. The socket tests use a short,
  private temporary directory under `/tmp`.
- On Windows, keep the checkout path short. The socket tests create a
  temporary directory inside the checkout. The ability to create symlinks
  depends on the environment and account privileges.
- If a sandbox blocks socket binding or link creation, check the individual
  failure or skip reason. A skipped transport test provides no evidence
  that the transport worked.

## Continuous integration

The [workflow](../.github/workflows/tests.yml) runs two matrices for pushes,
pull requests and manual runs. Each covers Linux, macOS and Windows.
The core matrix uses Python 3.11 and 3.14 and runs the strict check first. Both Linux
jobs add `--require linux_uid_isolation`. If that check
fails, the benchmark step is skipped. The upload step still attempts to
collect any reports produced. The configured artifact retention period is
14 days.

The terminal matrix installs the TUI extra on Python 3.11 and 3.12 on Linux
and Windows, and on Python 3.12 on macOS. It runs the socket client,
Library, image and headless interface tests. On Linux and
macOS, [launcher tests](../test_filegnos_launcher.py) also exercise shell
startup, automatic recovery and service reuse. A pseudoterminal test launches
the actual script with Apple Terminal's environment, checks the connection
and grayscale portrait output, then exits with Ctrl+Q.

On macOS the core jobs use `uv` to create a virtual environment and install
the checkout with `.[tui]` before running the full suite on Python 3.11 and
3.14. Pushes use `macos-26-intel` and pull requests use `macos-latest`
(Apple Silicon). For a manual run, choose either runner or `macos-15`
(Apple Silicon). The same tests run on either architecture.
CI checks the Preview command and button with mocks. Use [the Mac test prompt](../MACOS.md)
to verify the visual result in Terminal.app and Preview on a Mac with a desktop.

### Historical results

On December 29, 2026 the full Python 3.14.11 suite for `ff81336` passed
on [macOS 26 ARM64](https://github.com/chirale/filegnos/actions/runs/52554169232/job/162604045867)
and [macOS 15 ARM64](https://github.com/chirale/filegnos/actions/runs/52554169232/job/162604045746).
Each job ran 334 tests with only the Linux FIEMAP test skipped. Both verified
socket recovery and the pseudoterminal launch. The separate Python 3.12
client job in that run was cancelled before it acquired a runner.

[Run 52004180739](https://github.com/chirale/filegnos/actions/runs/52004180739)
tested commit `f7a3fa2` on December 26, 2026. All six jobs passed the required
capability checks and the 100-file smoke test. These results apply to the
suite and runner images used for that revision.

| Runner | CPython | Passed | Skipped |
| --- | --- | ---: | ---: |
| Linux x86-64 | 3.11.18 | 73 | 0 |
| Linux x86-64 | 3.14.11 | 73 | 0 |
| macOS ARM64 | 3.11.9 | 73 | 0 |
| macOS ARM64 | 3.14.11 | 73 | 0 |
| Windows x64 | 3.11.9 | 69 | 4 |
| Windows x64 | 3.14.11 | 69 | 4 |

The Windows jobs verified symlinks and skipped the Unix datagram test and
three POSIX permission tests.

In [run 52004965010](https://github.com/chirale/filegnos/actions/runs/52004965010),
the macOS job on Python 3.11 failed with a disconnected socket error at
`shutdown(SHUT_WR)`. The client could reach this call after the server had
closed the connection. The [framing test](../test_filegnos_ipc.py)
now signals end of input only for the request missing its newline. The other
cases read the response directly, checking its size, terminator, and error code.
