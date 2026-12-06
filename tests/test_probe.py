import json
import struct
import tempfile
import unittest
from pathlib import Path

from mlib import probe
from mlib.scan import VideoFile


def ebml(eid: int, payload: bytes) -> bytes:
    """An EBML element with an 8-byte size."""
    eid_bytes = eid.to_bytes((eid.bit_length() + 7) // 8, "big")
    return eid_bytes + bytes([0x01]) + len(payload).to_bytes(7, "big") + payload


def mkv(width: int, height: int) -> bytes:
    audio = ebml(0xAE, ebml(0x83, b"\x02"))
    video = ebml(0xAE, ebml(0x83, b"\x01") + ebml(0xE0, ebml(0xB0, width.to_bytes(2, "big"))
                                                   + ebml(0xBA, height.to_bytes(2, "big"))))
    segment = ebml(0x1549A966, b"\x00" * 30) + ebml(0x1654AE6B, audio + video) + ebml(0x1F43B675, b"\x00" * 50)
    return ebml(0x1A45DFA3, ebml(0x4282, b"matroska")) + ebml(0x18538067, segment)


def box(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(payload), kind) + payload


def tkhd(width: int, height: int) -> bytes:
    return box(b"tkhd", b"\x00" * 76 + struct.pack(">II", width << 16, height << 16))


def mp4(width: int, height: int) -> bytes:
    moov = box(b"moov", box(b"mvhd", b"\x00" * 100) + box(b"trak", tkhd(0, 0))
               + box(b"trak", tkhd(width, height)))
    return box(b"ftyp", b"isom\x00\x00\x02\x00") + box(b"mdat", b"\x00" * 500) + moov


def avi(width: int, height: int) -> bytes:
    avih = b"avih" + struct.pack("<I", 56) + struct.pack("<8I", *[0] * 8) + struct.pack("<II", width, height) + b"\x00" * 16
    hdrl = b"LIST" + struct.pack("<I", 4 + len(avih)) + b"hdrl" + avih
    return b"RIFF" + struct.pack("<I", 4 + len(hdrl)) + b"AVI " + hdrl


class ProbeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write(self, name: str, data: bytes) -> Path:
        p = self.dir / name
        p.write_bytes(data)
        return p

    def test_formats(self):
        self.assertEqual(probe.video_size(self.write("a.mkv", mkv(1920, 800))), (1920, 800))
        self.assertEqual(probe.video_size(self.write("b.mp4", mp4(1280, 720))), (1280, 720))
        self.assertEqual(probe.video_size(self.write("c.avi", avi(720, 576))), (720, 576))

    def test_format_comes_from_the_content_not_the_extension(self):
        self.assertEqual(probe.video_size(self.write("wrong.avi", mkv(3840, 2160))), (3840, 2160))

    def test_unknown_or_broken(self):
        self.assertIsNone(probe.video_size(self.write("zeros.mp4", b"\x00" * 100)))
        self.assertIsNone(probe.video_size(self.write("cut.mkv", mkv(1920, 1080)[:60])))
        self.assertIsNone(probe.video_size(self.write("x.wmv", b"0&\xb2u" + b"\x00" * 60)))
        with self.assertRaises(OSError):
            probe.video_size(self.dir / "missing.mkv")

    def test_quality(self):
        self.assertEqual(probe.quality((3840, 1600)), "4K")
        self.assertEqual(probe.quality((1920, 800)), "1080p")
        self.assertEqual(probe.quality((1280, 536)), "720p")
        self.assertEqual(probe.quality((720, 576)), "SD")

    def test_read_sizes_caches_until_file_changes(self):
        p = self.write("a.mkv", mkv(1920, 1080))
        v = VideoFile(p, "a.mkv", 100.0, p.stat().st_size)
        gone = VideoFile(self.dir / "gone.mkv", "gone.mkv", 1.0, 5)
        logs = []
        self.assertEqual(probe.read_sizes([v, gone], self.dir, log=logs.append),
                         {str(p): (1920, 1080), str(gone.path): None})
        cached = json.loads((self.dir / "media.json").read_text(encoding="utf-8"))
        self.assertEqual(list(cached), [str(p)])  # unreadable files aren't cached
        p.write_bytes(b"\x00" * 10)  # same size/mtime stamp in VideoFile -> cache is used
        self.assertEqual(probe.read_sizes([v], self.dir, log=logs.append), {str(p): (1920, 1080)})
        self.assertEqual(len(logs), 1)
        changed = VideoFile(p, "a.mkv", 200.0, 10)
        self.assertEqual(probe.read_sizes([changed], self.dir, log=logs.append), {str(p): None})


if __name__ == "__main__":
    unittest.main()
