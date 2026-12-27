"""Logical FIEMAP coverage and conservative shared-layout comparisons."""

from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from filegnos import extents


class ExtentTests(unittest.TestCase):
    def measure(self, size, pages, fsid=b"a" * 16):
        batches = iter(pages)

        def fake_ioctl(fd, request, buf):
            self.assertEqual(fd, 7)
            if request == extents._BTRFS_FS_INFO:
                if fsid is None:
                    raise OSError("no filesystem identifier")
                buf[16:32] = fsid
                return
            self.assertEqual(request, extents._FIEMAP)
            start, rows = next(batches)
            self.assertEqual(struct.unpack_from("=QQI", buf), (start, size - start, 0))
            struct.pack_into("=I", buf, 20, len(rows))
            for i, row in enumerate(rows):
                struct.pack_into("=QQQ16xI12x", buf, 32 + 56 * i, *row)

        with patch.object(extents, "ioctl", fake_ioctl):
            result = extents.extent_info(7, size)
        self.assertIsNone(next(batches, None))
        return result

    def test_sparse_partial_maps_count_file_ranges_across_pages(self):
        result = self.measure(13000, [
            (0, [(0, 4096, 4096, 0x2000)]),
            (4096, [(8192, 16384, 4096, 0), (12288, 65536, 4096, 0x2001)]),
        ])
        self.assertEqual(result["status"], "known")
        self.assertEqual(result["mapped_bytes"], 13000 - 4096)
        self.assertEqual(result["shared_bytes"], 13000 - 8192)
        self.assertIsNone(result["layout_id"])
        hole = self.measure(4096, [(0, [])])
        self.assertEqual(hole["mapped_bytes"], 0)
        self.assertIsNone(hole["layout_id"])

    def test_full_layout_needs_identical_filesystem_and_mappings(self):
        # Compressed extents can be shared. The reported length is logical.
        pages = [(0, [(0, 65536, 4096, 0x2009)])]
        result = self.measure(4095, pages)
        self.assertEqual(result["shared_bytes"], 4095)
        key = result["layout_id"]
        self.assertTrue(key)
        self.assertEqual(self.measure(4095, pages)["layout_id"], key)
        self.assertNotEqual(self.measure(4096, pages)["layout_id"], key)
        self.assertNotEqual(self.measure(4095, pages, b"b" * 16)["layout_id"], key)
        other = self.measure(4095, [(0, [(0, 32768, 4096, 0x2009)])])
        self.assertNotEqual(other["layout_id"], key)
        for fsid in (None, bytes(16)):
            unknown = self.measure(4095, pages, fsid)
            self.assertEqual(unknown["shared_bytes"], 4095)
            self.assertIsNone(unknown["layout_id"])
        redacted = self.measure(4095, [(0, [(0, 0, 4096, 0x2001)])])
        self.assertIsNone(redacted["layout_id"])

    def test_unsupported_or_unstable_maps_never_imply_zero_sharing(self):
        with patch.object(extents, "ioctl", None):
            unavailable = extents.extent_info(7, 8192)
        with patch.object(extents, "ioctl", side_effect=OSError("unsupported")):
            denied = extents.extent_info(7, 8192)
        delayed = self.measure(8192, [(0, [(0, 42, 4096, 0x2000), (4096, 0, 4096, 7)])])
        empty = self.measure(8192, [(0, [(0, 42, 0, 0)])])
        overlap = self.measure(8192, [(0, [(0, 42, 4096, 0)]), (4096, [(0, 42, 4096, 1)])])
        for result in (unavailable, denied, delayed, empty, overlap):
            self.assertEqual(result["status"], "unknown")
            for key in ("mapped_bytes", "shared_bytes", "layout_id"):
                self.assertIsNone(result[key])

    @unittest.skipUnless(extents.ioctl, "Linux FIEMAP required")
    def test_live_reflink_on_supported_filesystems(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent, prefix=".fg-") as tmp:
            source = Path(tmp) / "source"
            source.write_bytes(b"weights" * 4096)
            size = source.stat().st_size
            with source.open("rb") as a, (Path(tmp) / "copy").open("w+b") as b:
                try:
                    extents.ioctl(b.fileno(), 0x40049409, a.fileno())  # FICLONE
                except OSError as exc:
                    self.skipTest(f"Reflinks unavailable: {exc}")
                before = extents.extent_info(a.fileno(), size)
                after = extents.extent_info(b.fileno(), size)
                if not before["shared_bytes"]:
                    self.skipTest("Filesystem does not expose reflink sharing")
                self.assertEqual(before["shared_bytes"], size)
                self.assertEqual(before, after)
                self.assertEqual((a.tell(), b.tell()), (0, 0))
