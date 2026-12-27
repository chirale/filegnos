"""Canonical path boundaries, scan exclusions and Linux mount discovery."""

import os
import re
import sys


def canonical(path):
    return os.path.normcase(os.path.abspath(os.path.expanduser(os.fspath(path))))


def within(path, root):
    try:
        return os.path.commonpath((path, root)) == root
    except ValueError:
        return False


def mount_points():
    if not sys.platform.startswith("linux"):
        raise ValueError("Mount type exclusions require Linux /proc/self/mountinfo")
    with open("/proc/self/mountinfo", "rb") as stream:
        for line in stream:
            fields, filesystem = line.split(b" - ", 1)
            raw = re.sub(rb"\\([0-7]{3})", lambda match: bytes([int(match[1], 8)]),
                         fields.split()[4])
            yield os.fsdecode(raw), os.fsdecode(filesystem.split()[0])


def resolve_exclusions(root, previous, exclude, exclude_mount_types):
    paths = previous.get("paths", []) if exclude is None else sorted({canonical(p) for p in exclude})
    if any(p == root or not within(p, root) for p in paths):
        raise ValueError("Excluded paths must be below the scan root")
    types = previous.get("mount_types", []) if exclude_mount_types is None else list(exclude_mount_types)
    if any(not isinstance(t, str) or not t or any(c.isspace() for c in t) for t in types):
        raise ValueError("Expected filesystem types such as proc or sysfs")
    mounts = set()
    if types:
        enclosing = None
        for path, filesystem in mount_points():
            if within(root, path) and (enclosing is None or len(path) >= len(enclosing[0])):
                enclosing = path, filesystem
            if filesystem in types and within(path, root):
                mounts.add(path)
        if enclosing and enclosing[1] in types:
            raise ValueError("Scan root is on an excluded mount type")
    return dict(paths=paths, mount_types=sorted(set(types)), mount_paths=sorted(mounts))
