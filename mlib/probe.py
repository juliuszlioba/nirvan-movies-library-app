"""Read a video's picture size (width x height) from its file header.

Standard library only, so no ffprobe: small readers for Matroska (.mkv .webm),
MP4/QuickTime (.mp4 .m4v .mov) and AVI. Other formats come back as None.
Results are kept in library_cache/media.json, so each file is read once (again
only when its size or modified time changes).
"""
from __future__ import annotations

import json
import os
import struct
from pathlib import Path
from typing import BinaryIO, Callable

from mlib.scan import VideoFile

Size = tuple[int, int]

_MAX_BOX = 64 * 1024 * 1024  # an MP4 "moov" or MKV "Tracks" larger than this isn't read


def _plausible(w: int, h: int) -> Size | None:
    return (w, h) if 0 < w <= 16384 and 0 < h <= 16384 else None


# ---------- Matroska / WebM ----------

def _vint(buf: bytes, pos: int, keep_marker: bool) -> tuple[int, int, bool]:
    """EBML variable-length integer at `pos` -> (value, next pos, is "unknown size")."""
    if pos >= len(buf):
        raise EOFError
    first, length, mask = buf[pos], 1, 0x80
    while length <= 8 and not first & mask:
        mask >>= 1
        length += 1
    if length > 8 or pos + length > len(buf):
        raise ValueError("bad EBML number")
    value = first if keep_marker else first & (mask - 1)
    for b in buf[pos + 1:pos + length]:
        value = value << 8 | b
    unknown = not keep_marker and value == (1 << (7 * length)) - 1
    return value, pos + length, unknown


def _elements(buf: bytes):
    """(id, payload) for each EBML element in `buf`."""
    pos = 0
    while pos < len(buf):
        try:
            eid, pos, _ = _vint(buf, pos, True)
            size, pos, unknown = _vint(buf, pos, False)
        except (EOFError, ValueError):
            return
        if unknown:
            return
        yield eid, buf[pos:pos + size]
        pos += size


def _uint(data: bytes) -> int:
    return int.from_bytes(data, "big") if data else 0


def _mkv_tracks(tracks: bytes) -> Size | None:
    for eid, entry in _elements(tracks):
        if eid != 0xAE:  # TrackEntry
            continue
        fields = dict(_elements(entry))
        if _uint(fields.get(0x83, b"")) != 1 or 0xE0 not in fields:  # TrackType 1 = video
            continue
        video = dict(_elements(fields[0xE0]))
        found = _plausible(_uint(video.get(0xB0, b"")), _uint(video.get(0xBA, b"")))  # PixelWidth/Height
        if found:
            return found
    return None


def _mkv(f: BinaryIO) -> Size | None:
    f.seek(0, os.SEEK_END)
    end = f.tell()
    pos = 0
    in_segment = False
    for _ in range(10000):
        f.seek(pos)
        head = f.read(16)
        try:
            eid, n, _ = _vint(head, 0, True)
            size, n, unknown = _vint(head, n, False)
        except (EOFError, ValueError):
            return None
        if not in_segment:
            if eid == 0x18538067:  # Segment: step inside
                in_segment, pos = True, pos + n
                continue
            if unknown:
                return None
            pos += n + size
        elif eid == 0x1654AE6B:  # Tracks
            if unknown or size > _MAX_BOX:
                return None
            f.seek(pos + n)
            return _mkv_tracks(f.read(size))
        elif eid == 0x1F43B675 or unknown:  # Cluster: media data, Tracks would have come earlier
            return None
        else:
            pos += n + size
        if pos >= end:
            return None
    return None


# ---------- MP4 / QuickTime ----------

def _boxes(buf: bytes):
    """(type, payload) for each ISO-BMFF box in `buf`."""
    pos = 0
    while pos + 8 <= len(buf):
        size, kind = struct.unpack_from(">I4s", buf, pos)
        head = 8
        if size == 1 and pos + 16 <= len(buf):
            size, head = struct.unpack_from(">Q", buf, pos + 8)[0], 16
        elif size == 0:
            size = len(buf) - pos
        if size < head:
            return
        yield kind, buf[pos + head:pos + size]
        pos += size


def _mp4_moov(moov: bytes) -> Size | None:
    for kind, trak in _boxes(moov):
        if kind != b"trak":
            continue
        for sub, tkhd in _boxes(trak):
            if sub == b"tkhd" and len(tkhd) >= 84:
                w, h = struct.unpack_from(">II", tkhd, len(tkhd) - 8)  # 16.16 fixed point
                found = _plausible(round(w / 65536), round(h / 65536))
                if found:
                    return found  # audio tracks have 0 x 0, so this is the picture
    return None


def _mp4(f: BinaryIO) -> Size | None:
    f.seek(0, os.SEEK_END)
    end = f.tell()
    pos = 0
    for _ in range(1000):
        if pos + 8 > end:
            return None
        f.seek(pos)
        head = f.read(16)
        if len(head) < 8:
            return None
        size, kind = struct.unpack_from(">I4s", head)
        hl = 8
        if size == 1:
            if len(head) < 16:
                return None
            size, hl = struct.unpack_from(">Q", head, 8)[0], 16
        elif size == 0:
            size = end - pos
        if size < hl:
            return None
        if kind == b"moov":
            if size > _MAX_BOX:
                return None
            return _mp4_moov(f.read(size - hl) if hl == 16 else head[8:] + f.read(size - 16))
        pos += size
    return None


# ---------- AVI ----------

def _avi(f: BinaryIO) -> Size | None:
    buf = f.read(4096)
    if buf[:4] != b"RIFF" or buf[8:12] != b"AVI ":
        return None
    i = buf.find(b"avih")
    if i < 0 or i + 8 + 40 > len(buf):
        return None
    w, h = struct.unpack_from("<II", buf, i + 8 + 32)  # dwWidth, dwHeight of the main header
    return _plausible(w, h)


_MP4_FIRST_BOXES = {b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"pnot"}


def _reader(head: bytes) -> Callable[[BinaryIO], Size | None] | None:
    """Pick the reader from the file's first bytes: some files carry the wrong extension."""
    if head[:4] == b"\x1aE\xdf\xa3":
        return _mkv
    if head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return _avi
    if head[4:8] in _MP4_FIRST_BOXES:
        return _mp4
    return None


def video_size(path: Path) -> Size | None:
    """(width, height) of the video in `path`, None if unknown. Raises OSError if unreadable."""
    with open(path, "rb") as f:
        reader = _reader(f.read(12))
        if reader is None:
            return None
        f.seek(0)
        try:
            return reader(f)
        except (struct.error, ValueError, EOFError, OverflowError):
            return None


def quality(size: Size) -> str:
    """A short label: "4K", "1080p", "720p" or "SD". Wide films (1920 x 800) still count as 1080p."""
    w, h = size
    if w >= 3200 or h >= 2000:
        return "4K"
    if w >= 1800 or h >= 1000:
        return "1080p"
    if w >= 1200 or h >= 700:
        return "720p"
    return "SD"


def read_sizes(files: list[VideoFile], cache_dir: Path, prune: bool = True,
               log: Callable[[str], None] = print,
               progress: Callable[[int, int], None] | None = None) -> dict[str, Size | None]:
    """Picture size of each file, keyed by str(path). Unchanged files come from the cache."""
    path = Path(cache_dir) / "media.json"
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(cached, dict):
            cached = {}
    except (OSError, ValueError):
        cached = {}
    out: dict[str, Size | None] = {}
    fresh = {} if prune else dict(cached)
    new = 0
    for i, v in enumerate(files, 1):
        if progress:
            progress(i, len(files))
        key = str(v.path)
        stamp = [v.size, int(v.mtime)]
        entry = cached.get(key)
        if isinstance(entry, list) and len(entry) == 4 and entry[:2] == stamp:
            out[key] = tuple(entry[2:]) if entry[2] else None
            fresh[key] = entry
            continue
        try:
            found = video_size(v.path)
        except OSError:
            out[key] = None
            continue  # not cached: try again next run
        out[key] = found
        fresh[key] = stamp + (list(found) if found else [None, None])
        new += 1
    if new:
        log(f"Read the picture size of {new} new video file{'s' if new != 1 else ''}")
    if fresh != cached:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(fresh, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)
    return out
