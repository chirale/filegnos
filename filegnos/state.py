"""Private per-user state. Windows inherits the user's directory ACL."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3
import stat


def state_directory():
    return Path.home() / ".filegnos"


def _check(path, *, directory=False, database=False, repair=False):
    info = path.lstat()
    if getattr(info, "st_file_attributes", 0) & 0x400:
        raise PermissionError(f"Refusing a reparse point for index state: {path}")
    if directory:
        valid = stat.S_ISDIR(info.st_mode)
    else:
        valid = stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if not valid:
        raise PermissionError(f"Expected a private {'directory' if directory else 'file'}: {path}")
    if os.name == "posix":
        if info.st_uid != os.getuid():
            raise PermissionError(f"Index state belongs to another user: {path}")
        if not repair:
            if stat.S_IMODE(info.st_mode) & 0o077:
                raise PermissionError(f"Index state is not private: {path}")
            return
        mode = 0o700 if directory else 0o600
        if stat.S_IMODE(info.st_mode) != mode:
            if database and info.st_size:
                # A mistyped --db must not chmod an unrelated document. Only
                # validate the main file here, without creating WAL sidecars.
                uri = path.as_uri() + "?mode=ro&immutable=1"
                with closing(sqlite3.connect(uri, uri=True)) as probe:
                    probe.execute("PRAGMA schema_version").fetchone()
            path.chmod(mode)


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    _check(path, directory=True, repair=True)


def check_socket_home():
    """Reject an unsafe home before the CLI opens the database or IPC uses it."""
    state = state_directory()
    home = state.parent
    if not home.is_absolute():
        raise PermissionError("The socket requires an absolute home directory")
    if os.name == "posix":
        info = home.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise PermissionError(f"Expected a home owned by you and writable only by you: {home}")
    return state


def socket_path(*, for_server=False):
    """Prepare the per-user endpoint for serving or validate it without writes."""
    state = check_socket_home()
    run = state / "run"
    if for_server:
        private_directory(state)
        run.mkdir(mode=0o700, exist_ok=True)
    else:
        _check(state, directory=True)
    _check(run, directory=True)
    path = run / "index.sock"
    if for_server:
        return path
    if os.name == "posix":
        info = path.lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError(f"Expected a private Unix socket owned by you: {path}")
    elif path.is_symlink():
        raise PermissionError(f"Refusing a symbolic link for the socket: {path}")
    return path


def _sidecars(path):
    return (Path(str(path) + suffix) for suffix in ("-wal", "-shm", "-journal"))


def _check_sidecars(path, *, repair=False):
    for sidecar in _sidecars(path):
        try:
            _check(sidecar, repair=repair)
        except FileNotFoundError:
            pass


def validate_database(path):
    """Check existing state before opening a reader, without changing permissions."""
    if path.parent.name == ".filegnos":
        _check(path.parent, directory=True)
    _check(path)
    _check_sidecars(path)


def prepare_database(path):
    """Create the main file privately before SQLite derives WAL/SHM permissions."""
    if path.parent.name == ".filegnos":
        private_directory(path.parent)
    else:
        # A custom --db may live alongside unrelated files. Leave its parent alone.
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        _check(path, database=True, repair=True)
    except FileNotFoundError:
        # SQLite may consume or remove an unrelated file with a reserved suffix.
        for sidecar in _sidecars(path):
            try:
                sidecar.lstat()
            except FileNotFoundError:
                continue
            raise PermissionError(f"Refusing to create a database beside an orphan file: {sidecar}")
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        except FileExistsError:
            _check(path, database=True, repair=True)
        else:
            os.close(fd)
    _check_sidecars(path, repair=True)
