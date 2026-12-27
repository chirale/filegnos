"""Read Linux FIEMAP sharing evidence from an already verified file descriptor.

Counts cover logical file ranges. They do not measure physical storage after
compression, identify every owner of a range, or predict reclaimable space.
"""

import hashlib
import struct
import sys

ioctl = None
if sys.platform == "linux":
    try:
        from fcntl import ioctl
    except ImportError:
        pass


# Linux UAPI: linux/fs.h, linux/fiemap.h and linux/btrfs.h.
_FIEMAP = 0xC020660B
_BTRFS_FS_INFO = 0x8400941F
_HEADER = struct.Struct("=QQIIII")
_EXTENT = struct.Struct("=QQQ16xI12x")
_BATCH = 256
_LAST = 0x1
_ENCODED = 0x8
_SHARED = 0x2000


def _unknown(reason):
    return dict(status="unknown", mapped_bytes=None, shared_bytes=None,
                layout_id=None, evidence=[reason])


def _layout_id(fd, size, digest):
    # Btrfs subvolumes can report different st_dev on the same filesystem.
    # Never match physical offsets across unidentified filesystems.
    info = bytearray(1024)
    try:
        ioctl(fd, _BTRFS_FS_INFO, info)
    except OSError:
        return None
    fsid = info[16:32]
    if not any(fsid):
        return None
    digest.update(fsid)
    digest.update(struct.pack("=Q", size))
    return digest.hexdigest()


def extent_info(fd, size):
    """Report observed sharing, leaving unsupported and unstable maps unknown.

    A layout ID is available only for fully mapped, fully shared Btrfs files.
    Compare these IDs within the same observation pass; sharing can change
    without changing the file's metadata fingerprint.
    """
    if ioctl is None:
        return _unknown("fiemap:unsupported")
    buf = bytearray(_HEADER.size + _BATCH * _EXTENT.size)
    digest = hashlib.sha256()
    start = mapped = shared = 0
    identifiable = True
    while start < size:
        # Do not request FIEMAP_FLAG_SYNC. A delayed allocation is unknown.
        _HEADER.pack_into(buf, 0, start, size - start, 0, 0, _BATCH, 0)
        try:
            ioctl(fd, _FIEMAP, buf)
        except OSError:
            return _unknown("fiemap:unavailable")
        count = _HEADER.unpack_from(buf)[3]
        if not count:
            break  # Remaining bytes are a hole.
        if count > _BATCH:
            return _unknown("fiemap:invalid_map")
        for i in range(count):
            pos = _HEADER.size + i * _EXTENT.size
            logical, physical, length, flags = _EXTENT.unpack_from(buf, pos)
            if not length or not start <= logical < size or (flags & _LAST and i != count - 1):
                return _unknown("fiemap:invalid_map")
            if flags & ~(_LAST | _ENCODED | _SHARED):
                return _unknown("fiemap:unsupported_extent")
            covered = min(size - logical, length)
            mapped += covered
            if flags & _SHARED:
                shared += covered
            if physical == 0:
                identifiable = False
            digest.update(struct.pack("=QQQI", logical, physical, length, flags & _ENCODED))
            start = logical + length
        if flags & _LAST:
            break
    layout = _layout_id(fd, size, digest) if identifiable and size and shared == size else None
    evidence = ["fiemap:logical_ranges"]
    if shared:
        evidence.append("fiemap:shared_flag")
    if layout:
        evidence.append("btrfs:fully_shared_layout")
    return dict(status="known", mapped_bytes=mapped, shared_bytes=shared,
                layout_id=layout, evidence=evidence)
