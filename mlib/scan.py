"""Find video files under a root folder and group them by folder."""
from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable

VIDEO_EXTS = frozenset({".mkv", ".mp4", ".avi", ".mov", ".wmv", ".m4v", ".mpg", ".mpeg",
                        ".ts", ".m2ts", ".webm", ".flv", ".vob"})
EXCLUDED_DIRS = frozenset({"extras", "sample", "samples", "trailers", "featurettes"})
# "sample.mkv", "movie-sample.mkv", "Sample-movie.mkv" -- but not "Trailer Park Boys (2006).mkv".
EXCLUDED_STEM = re.compile(r"(?i)^(sample|trailer)$|[-._ ](sample|trailer)$|^sample[-._]")
OTHER = "Other"
# A folder named after one movie ("Australia (2008)"), not a decade ("Drama [1980's]").
MOVIE_FOLDER = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d|'?s)")


@dataclass(frozen=True)
class VideoFile:
    path: Path   # absolute
    rel: str     # relative to root, POSIX separators
    mtime: float
    size: int = 0  # bytes


@dataclass
class Group:
    heading: str  # "" for files directly in the section folder
    files: list[VideoFile] = field(default_factory=list)


@dataclass
class Section:
    name: str
    groups: list[Group] = field(default_factory=list)


def scan_videos(root: Path, log: Callable[[str], None] = print,
                progress: Callable[[int], None] | None = None) -> list[VideoFile]:
    """`progress(n)` is called with the number of video files found so far, once per folder."""
    root = Path(root).resolve()
    found: list[VideoFile] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d.lower() not in EXCLUDED_DIRS]
        for name in filenames:
            p = Path(dirpath, name)
            if p.suffix.lower() not in VIDEO_EXTS or EXCLUDED_STEM.search(p.stem):
                continue
            try:
                st = p.stat()
            except OSError as e:
                log(f"warning: skipping unreadable file {p} ({e})")
                continue
            found.append(VideoFile(p, p.relative_to(root).as_posix(), st.st_mtime, st.st_size))
        if progress:
            progress(len(found))
    found.sort(key=lambda v: v.rel.lower())
    return found


def _sort_key(name: str) -> str:
    return name.casefold()


def build_sections(files: list[VideoFile]) -> list[Section]:
    folders = [PurePosixPath(v.rel).parent.parts for v in files]
    direct = defaultdict(int)
    for parts in folders:
        direct[parts] += 1

    def has_deeper(parts: tuple[str, ...]) -> bool:
        n = len(parts)
        return any(len(o) > n and o[:n] == parts for o in direct)

    tree: dict[str, dict[str, list[VideoFile]]] = defaultdict(lambda: defaultdict(list))
    for v, parts in zip(files, folders):
        if parts and direct[parts] == 1 and MOVIE_FOLDER.search(parts[-1]) and not has_deeper(parts):
            parts = parts[:-1]
        section = parts[0] if parts else OTHER
        tree[section][" › ".join(parts[1:])].append(v)

    names = sorted((n for n in tree if n != OTHER), key=_sort_key)
    if OTHER in tree:
        names.append(OTHER)
    return [
        Section(name, [Group(h, sorted(tree[name][h], key=lambda v: v.rel.lower()))
                       for h in sorted(tree[name], key=lambda h: (h != "", _sort_key(h)))])
        for name in names
    ]
