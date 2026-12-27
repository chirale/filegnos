"""Opt-in Linux socket tests. Only the disposable container changes UIDs."""

from contextlib import ExitStack
import errno
import io
import json
import multiprocessing
import os
from pathlib import Path
import signal
import socket
import stat
import subprocess
import sys
import tarfile
import unittest


@unittest.skipUnless(sys.platform == "linux", "Requires Linux Unix socket permissions")
class LinuxUIDTests(unittest.TestCase):
    def test_stream(self):
        self._run_container("stream")

    def test_datagram(self):
        self._run_container("datagram")

    def _run_container(self, transport):
        # Send only the probe and package sources. No host paths or Docker
        # socket are mounted in the container. Both users see the same /tmp.
        probe = Path(__file__).resolve()
        package = probe.parents[1] / "filegnos"
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as tar:
            for path in [probe, *package.glob("*.py")]:
                data = path.read_bytes()
                info = tarfile.TarInfo("probe.py" if path == probe else f"filegnos/{path.name}")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        image = f"python:{sys.version_info.major}.{sys.version_info.minor}-alpine"
        result = subprocess.run([
            "docker", "run", "--rm", "--init", "-i", "--network=none", "--read-only",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
            "--cap-drop=ALL", "--cap-add=SETUID", "--cap-add=SETGID",
            "--security-opt=no-new-privileges", "--pids-limit=48", "--memory=256m",
            image, "sh", "-ec", 'cd /tmp; mkdir src; cd src; tar -xof -; exec python -B probe.py --probe "$1"',
            "probe", transport,
        ], input=archive.getvalue(), capture_output=True, timeout=180)
        self.assertEqual(result.returncode, 0, (result.stdout + result.stderr).decode(errors="replace"))


CLI = [sys.executable, "-B", "-m", "filegnos"]
QUERY = json.dumps({"jsonrpc": "2.0", "id": 42, "method": "search",
                    "params": {"query": "private-marker-"}})
FRAME = QUERY.encode() + b"\n"


def check_response(data, marker):
    reply = json.loads(data)
    assert reply["id"] == 42 and "error" not in reply, reply
    assert [row["path"] for row in reply["result"]] == [str(marker)], reply


def query(kind, endpoint, marker, *, denied=False):
    # Address each socket directly so the kernel must enforce the boundary
    # even when a client ignores Filegnos's home and ownership checks.
    with socket.socket(socket.AF_UNIX, kind) as client, ExitStack() as cleanup:
        client.settimeout(5)
        if kind == socket.SOCK_DGRAM:
            local = Path.home() / ".filegnos/run/return.sock"
            client.bind(str(local))
            cleanup.callback(local.unlink)
            local.chmod(0o600)
        try:
            if kind == socket.SOCK_STREAM:
                client.connect(str(endpoint))
            else:
                client.sendto(FRAME, str(endpoint))
        except PermissionError as exc:
            if denied and exc.errno == errno.EACCES:
                return
            raise
        assert not denied, f"UID {os.getuid()} could access {endpoint}"
        if kind == socket.SOCK_STREAM:
            client.sendall(FRAME)
            with client.makefile("rb") as stream:
                data = stream.readline(65537)
        else:
            data, sender = client.recvfrom(65537)
            assert sender == str(endpoint), sender
        check_response(data, marker)


def check_identity(pid, uid, gid):
    fields = dict(line.split(":", 1) for line in Path(f"/proc/{pid}/status").read_text().splitlines())
    assert list(map(int, fields["Uid"].split())) == [uid] * 4
    assert list(map(int, fields["Gid"].split())) == [gid] * 4
    assert not fields["Groups"].split() and int(fields["CapEff"], 16) == 0


def read_capabilities(server):
    payload = ""
    for line in server.stdout:
        payload += line
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            continue  # The CLI pretty-prints a single object at startup.
    raise AssertionError(f"Server exited before reporting its capabilities: {payload!r}")


def exercise(uid, other_uid, mode, kind, barrier):
    gid = uid if mode == 0o700 else 20000
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    os.umask(0)
    check_identity("self", uid, gid)
    home = Path(f"/tmp/u{uid}-{mode:o}")
    other = Path(f"/tmp/u{other_uid}-{mode:o}")
    os.environ["HOME"] = str(home)
    home.mkdir(mode=mode)
    root = home / "input"
    root.mkdir(mode=0o700)
    marker = root / f"private-marker-{uid}.txt"
    marker.write_text("test")
    subprocess.run(CLI + ["scan", str(root), "--enrich", "0"], check=True,
                   stdout=subprocess.DEVNULL, timeout=10)
    options = ["--datagram"] if kind == socket.SOCK_DGRAM else []
    server = subprocess.Popen(CLI + ["serve", "--enrich-batch", "0", *options],
                              stdout=subprocess.PIPE, text=True)
    state = home / ".filegnos"
    stream, datagram = state / "run/index.sock", state / "run/index.sock.dgram"
    try:
        caps = read_capabilities(server)
        assert caps["transports"]["stream"] and caps["socket"] == str(stream), caps
        check_identity(server.pid, uid, gid)
        modes = {home: mode, state: 0o700, state / "run": 0o700, state / "index.sqlite": 0o600, stream: 0o600}
        assert stream.is_socket()
        if kind == socket.SOCK_DGRAM:
            assert caps["transports"]["datagram"] and caps["datagram_socket"] == str(datagram), caps
            assert datagram.is_socket()
            modes[datagram] = 0o600
        for path, expected in modes.items():
            info = path.lstat()
            assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (uid, gid, expected), path
        barrier.wait(timeout=15)  # Both endpoints must exist before testing either direction.
        assert os.access(other, os.X_OK) == (mode == 0o755)
        assert not os.access(other / ".filegnos", os.X_OK)
        if kind == socket.SOCK_STREAM:
            own = subprocess.run(CLI + ["request", QUERY], check=True, capture_output=True, timeout=10)
            check_response(own.stdout, marker)
            foreign = subprocess.run(CLI + ["request", QUERY], env=dict(os.environ, HOME=str(other)),
                                     capture_output=True, text=True, timeout=10)
            assert foreign.returncode == 2 and "home owned by you" in foreign.stderr and not foreign.stdout
        endpoint = stream if kind == socket.SOCK_STREAM else datagram
        query(kind, endpoint, marker)
        query(kind, other / endpoint.relative_to(home), marker, denied=True)
        query(kind, endpoint, marker)
        barrier.wait(timeout=15)  # Keep both servers alive through the last positive control.
        assert server.poll() is None
    finally:
        if server.poll() is None:
            server.send_signal(signal.SIGINT)
        server.wait(timeout=5)
    assert server.returncode == 130, server.returncode
    assert not os.path.lexists(stream) and not os.path.lexists(datagram)


def run_probe(transport):
    # The container exits if startup or a worker hangs, including before a barrier.
    signal.alarm(60)
    kind = {"stream": socket.SOCK_STREAM, "datagram": socket.SOCK_DGRAM}[transport]
    context = multiprocessing.get_context("fork")
    for mode in (0o700, 0o755):
        barrier = context.Barrier(2)
        workers = [context.Process(target=exercise, args=(uid, other, mode, kind, barrier))
                   for uid, other in ((10001, 10002), (10002, 10001))]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
            assert worker.exitcode == 0, (transport, oct(mode), worker.exitcode)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        run_probe(sys.argv[2])
    else:
        unittest.main()
