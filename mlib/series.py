"""Tell TV episodes from movies and group the episodes into shows."""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from mlib.scan import VideoFile

# "S01E02", "S01 E02", "s1e2", "S01.E02"
SXE = re.compile(r"(?i)(?<![a-z0-9])s(\d{1,2})[ ._-]?e(\d{1,3})(?!\d)")
# "1x02", "01x02" (not "1920x1080")
NXN = re.compile(r"(?i)(?<![a-z0-9])(\d{1,2})x(\d{2,3})(?![0-9a-z])")
# "Episode 01", "Episode.01", "Ep 3", "Ep.03", "E03" after a separator
EPISODE = re.compile(r"(?i)(?<![a-z0-9])(?:episode|ep)[ ._-]?(\d{1,3})(?!\d)")
# Leading episode number: "01_Asteroid_Blues", "1 Pluto", "01 (DC) ...", "1-Building Blocks"
LEADING = re.compile(r"^(\d{1,3})(?=[ ._)\-]|$)(?![.\-]\d)")
# A year anywhere in the name ("12 Monkeys (1995)", "01. Superman (1941 - 480p)") marks a movie.
YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
# Folders that only split a show: "Season 2 (1992)", "S01", "Series 3", "Specials (XXXX)", "Disc 1".
SEASON_FOLDER = re.compile(r"(?i)^(?:season|series|s)[ ._-]?(\d{1,2})\b|^(specials?|extras?|ova)\b|^(?:disc|disk|dvd|cd)[ ._-]?\d+\b")
# Non-episode files inside a show folder that are films of their own.
MOVIE_WORD = re.compile(r"(?i)(?<![a-z])(movie|film)(?![a-z])")
LEADING_MIN = 3  # numbered files a folder needs before "01 Name" means an episode

# Where a show name ends in a folder or file name.
_NAME_END = re.compile(
    r"(?i)\s[-–—]\s|[(\[{]|\+|(?<![a-z0-9])s\d{1,2}(?:[ ._-]?e\d{1,3})?(?![a-z0-9])|\bseason\b|\bseries\b"
    r"|\bcomplete\b|\bepisode\b|(?<![a-z0-9])ep[ ._-]?\d|(?<!\d)(?:19|20)\d\d(?!\d)"
    r"|\b\d{3,4}p\b|\b(?:bluray|brrip|bdrip|web-?dl|webrip|hdtv|dvdrip|x26[45]|hevc)\b")
_LEADING_TAGS = re.compile(r"^(?:\s*\[[^\]]*\]\s*)+")


@dataclass(frozen=True)
class Episode:
    file: VideoFile
    season: int | None   # 0 = specials, None = no season known
    number: int | None   # None for extras (clip shows, "Trackers.mkv")
    group: str           # heading inside the show: "Season 1", "Specials", "Episodes", a subfolder
    base: str = ""       # the group before a merge prefixed it with its copy's name ("" = same as group)


@dataclass
class Show:
    key: str             # stable id: the show folder (rel, POSIX) or "<folder>::<name>" for loose files
    name: str            # search / fallback display name, e.g. "Cowboy Bebop"
    year: int | None
    folders: list[str] = field(default_factory=list)   # show folders merged into this show
    episodes: list[Episode] = field(default_factory=list)

    @property
    def files(self) -> list[VideoFile]:
        return [e.file for e in self.episodes]


def find_override(rel: str, overrides: dict) -> str | None:
    """The most specific override key for a file or folder: itself, then its parent folders."""
    if rel in overrides:
        return rel
    for parent in PurePosixPath(rel).parents:
        key = str(parent)
        if key != "." and key in overrides:
            return key
    return None


def _is_tv(value) -> bool:
    return type(value).__name__ == "TvId"  # mlib.library.TvId; avoids a circular import


def parse_episode(stem: str) -> tuple[int | None, int] | None:
    """(season, episode) from an explicit marker in the name, or None."""
    for pattern in (SXE, NXN):
        m = pattern.search(stem)
        if m:
            return int(m.group(1)), int(m.group(2))
    m = EPISODE.search(stem)
    if m:
        return None, int(m.group(1))
    return None


def _leading_number(stem: str) -> int | None:
    m = LEADING.match(stem.strip())
    if not m or YEAR.search(stem):
        return None
    return int(m.group(1))


def season_of_folder(name: str) -> int | None | bool:
    """Season number of a season folder, 0 for specials, False if it isn't one."""
    m = SEASON_FOLDER.match(name.strip())
    if not m:
        return False
    if m.group(1):
        return int(m.group(1))
    return 0 if m.group(2) else None


def show_name(text: str) -> tuple[str, int | None]:
    """'Cowboy Bebop (1998) 720p (BrRip) ...' -> ('Cowboy Bebop', 1998)."""
    text = _LEADING_TAGS.sub("", text).strip()
    if " " not in text.strip() or re.search(r"\w\.\w+\.\w", text):
        text = re.sub(r"[._]", " ", text)
    year_m = YEAR.search(text)
    m = _NAME_END.search(text)
    name = text[: m.start()] if m and m.start() > 0 else text
    name = re.sub(r"\s+", " ", name).strip(" ,.-_")
    return name or text.strip(), int(year_m.group(0)) if year_m else None


def norm_name(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"^(the|a|an)\s+", "", re.sub(r"[^a-z0-9]+", " ", text).strip())
    return re.sub(r"\s+", " ", text).strip()


def _same_show(a: str, b: str) -> bool:
    na, nb = norm_name(a), norm_name(b)
    return bool(na and nb) and (na == nb or na in nb or nb in na)


def _prefix_name(stem: str) -> str:
    """Show name written before the episode marker: 'Love, Death & Robots - S01E01 - X'."""
    m = SXE.search(stem) or NXN.search(stem) or EPISODE.search(stem)
    if not m:
        return ""
    prefix = stem[: m.start()]
    # Only a running number ("01_Episode_1") or brackets: no show name in the file name.
    if not re.sub(r"[\d\s._\-\[\]()]", "", prefix):
        return ""
    return show_name(prefix)[0]


def _parts(v: VideoFile) -> tuple[str, ...]:
    return PurePosixPath(v.rel).parent.parts


def _climb_seasons(parts: tuple[str, ...]) -> tuple[tuple[str, ...], int | None]:
    """Strip trailing season folders; return (show folder parts, season from the folder)."""
    season = None
    while parts and season_of_folder(parts[-1]) is not False:
        s = season_of_folder(parts[-1])
        if season is None and isinstance(s, int):
            season = s
        parts = parts[:-1]
    return parts, season


def _group_label(season: int | None, sub: tuple[str, ...]) -> str:
    if season == 0:
        return "Specials"
    if season is not None:
        return f"Season {season}"
    return " › ".join(sub) if sub else "Episodes"


def classify(files: list[VideoFile], overrides: dict | None = None) -> tuple[list[VideoFile], list[Show]]:
    """Split scanned files into movies and shows (all episodes of one show grouped).

    overrides (see mlib.library.load_overrides): a "tv:<id>" override on a folder makes
    everything below it one show; a movie id forces a movie. null only affects matching.
    """
    overrides = overrides or {}
    forced_shows: dict[str, Show] = {}
    rest: list[VideoFile] = []
    movies: list[VideoFile] = []
    for v in files:
        key = find_override(v.rel, overrides)
        value = overrides.get(key) if key is not None else None
        if key is None or value is None:
            rest.append(v)
        elif _is_tv(value):
            _add_forced(forced_shows, key, v)
        else:
            movies.append(v)
    found_movies, shows = _classify(rest)
    movies += found_movies
    shows = _merge_by_name(shows + list(forced_shows.values()))
    for sh in shows:
        sh.episodes.sort(key=_episode_order)
    shows.sort(key=lambda sh: norm_name(sh.name))
    movies.sort(key=lambda v: v.rel.lower())
    return movies, shows


def _add_forced(shows: dict[str, Show], key: str, v: VideoFile) -> None:
    if key not in shows:
        folder_like = key != v.rel
        name, year = show_name(PurePosixPath(key).name if folder_like else v.path.stem)
        shows[key] = Show(key, name, year, [key if folder_like else str(PurePosixPath(key).parent).strip(".")])
    marker = parse_episode(v.path.stem)
    if marker is None:  # the override says it's a show, so a year doesn't make "01. X (1941)" a movie
        m = LEADING.match(v.path.stem.strip())
        marker = (None, int(m.group(1)) if m else None)
    inner = _parts(v)[len(PurePosixPath(key).parts):] if key != v.rel else ()
    sub, folder_season = _climb_seasons(inner)
    season = marker[0] if marker[0] is not None else folder_season
    shows[key].episodes.append(Episode(v, season, marker[1], _group_label(season, sub)))


def _classify(files: list[VideoFile]) -> tuple[list[VideoFile], list[Show]]:
    by_folder: dict[tuple[str, ...], list[VideoFile]] = defaultdict(list)
    for v in files:
        by_folder[_parts(v)].append(v)

    numbered_folders = {
        parts for parts, vs in by_folder.items()
        if sum(1 for v in vs if parse_episode(v.path.stem) is None
               and _leading_number(v.path.stem) is not None) >= LEADING_MIN
    }

    # Pass 1: every episode file -> (show folder, loose name or "", season, number).
    hits: dict[str, tuple[tuple[str, ...], str, int | None, int]] = {}
    for v in files:
        parts = _parts(v)
        marker = parse_episode(v.path.stem)
        if marker is None and parts in numbered_folders:
            n = _leading_number(v.path.stem)
            if n is not None:
                marker = (None, n)
        if marker is None:
            continue
        show_parts, folder_season = _climb_seasons(parts)
        prefix = _prefix_name(v.path.stem)
        loose = ""
        if not show_parts or (prefix and not _same_show(prefix, show_name(show_parts[-1])[0])):
            loose = prefix or show_name(v.path.stem)[0]
        season = marker[0] if marker[0] is not None else folder_season
        hits[v.rel] = (show_parts, loose, season, marker[1])

    # Show folders; a show folder inside another one belongs to the outer show.
    roots = {(p, loose) for p, loose, _, _ in hits.values()}
    folder_roots = sorted({p for p, loose in roots if not loose}, key=len)

    def outer(parts: tuple[str, ...]) -> tuple[str, ...]:
        for r in folder_roots:
            if parts[: len(r)] == r:
                return r
        return parts

    shows: dict[tuple[tuple[str, ...], str], Show] = {}

    def show_for(parts: tuple[str, ...], loose: str) -> Show:
        k = (parts, loose)
        if k not in shows:
            folder = "/".join(parts)
            if loose:
                name, year = show_name(loose)
                key = f"{folder}::{name}"
            else:
                name, year = show_name(parts[-1])
                key = folder
            shows[k] = Show(key, name, year, [folder])
        return shows[k]

    movies: list[VideoFile] = []
    for v in files:
        parts = _parts(v)
        hit = hits.get(v.rel)
        if hit:
            show_parts, loose, season, number = hit
            root = show_parts if loose else outer(show_parts)
            sub = _climb_seasons(parts)[0][len(root):] if not loose else ()
            show_for(root, loose).episodes.append(
                Episode(v, season, number, _group_label(season, sub)))
            continue
        root = next((r for r in folder_roots if parts[: len(r)] == r), None)
        inner = parts[len(root):] if root is not None else ()
        if root is None or MOVIE_WORD.search(" ".join((*inner, v.path.stem))):
            movies.append(v)  # a film, even when it sits inside a show folder
        else:  # "ROUGHNECKS/7 Trackers (and clipshows)/Trackers.mkv": part of the show
            _, folder_season = _climb_seasons(parts)
            show_for(root, "").episodes.append(
                Episode(v, folder_season, None, _group_label(folder_season, _climb_seasons(inner)[0]) if inner
                        else "Extras"))

    return movies, list(shows.values())


def _episode_order(e: Episode):
    # Season 1, 2, ... then Specials, then unnumbered groups ("Episodes" before subfolders).
    return (e.season is None, e.season or 1000, e.group != "Episodes", e.group.casefold(),
            e.number is None, e.number or 0, e.file.rel.casefold())


def _merge_by_name(shows: list[Show]) -> list[Show]:
    """One show per name: 'Love, Death & Robots' in three folders is one show."""
    out: dict[str, Show] = {}
    for s in sorted(shows, key=lambda s: s.key.casefold()):
        k = norm_name(s.name)
        if k not in out:
            out[k] = s
            continue
        merge_into(out[k], s)
    return list(out.values())


def merge_into(keep: Show, other: Show) -> None:
    """Add another copy/part of the same show to `keep` (episodes stay sorted)."""
    raw = list(keep.episodes)
    keep.folders += other.folders
    years = [y for y in (keep.year, other.year) if y]
    keep.year = min(years) if years else None
    # Re-label from the files' own groups: say which copy an unnumbered-season episode came from.
    keep.episodes = []
    for e in raw + other.episodes:
        base = e.base or e.group
        group = base if e.season is not None else _source_label(keep, e.file.rel, base)
        keep.episodes.append(Episode(e.file, e.season, e.number, group, base))
    keep.episodes.sort(key=_episode_order)


def _source_label(show: Show, rel: str, group: str) -> str:
    folder = next((f for f in sorted(show.folders, key=len, reverse=True)
                   if f and rel.startswith(f + "/")), "")
    label = show_name(PurePosixPath(folder).name)[0] if folder else show.name
    tag = next((m for m in (re.match(r"^\s*\[([^\]]+)\]", p) for p in reversed(PurePosixPath(folder).parts)) if m),
               None)
    if tag:
        label = f"{label} [{tag.group(1)}]"
    return label if group == "Episodes" else f"{label} › {group}"


_QUALITY = re.compile(r"(?i)(?<![a-z0-9])(?:\d{3,4}p|bluray|blu-ray|brrip|bdrip|web-?dl|webrip|hdtv|dvdrip|x26[45]|h\.?26[45]"
                      r"|hevc|nf|amzn|ddp?\d|aac|dual[ ._-]?audio|en[ ._]jp)(?![a-z0-9])")
_BRACKETS = re.compile(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}")


def episode_title(stem: str) -> str:
    """The episode's own name from its file name, or "" when it has none.

    'Love, Death & Robots - S01E02 - Three Robots' -> 'Three Robots'
    '01_Asteroid_Blues_720p_En_Jp_DualAudio' -> 'Asteroid Blues'
    'Twilight.of.the.Gods.S01E01.(NKIRI.COM)' -> ''
    """
    text = stem.strip()
    m = SXE.search(text) or NXN.search(text) or EPISODE.search(text) or LEADING.match(text)
    if m:
        text = text[m.end():]
    text = _BRACKETS.sub(" ", text)
    if "_" in text or re.search(r"\w\.\w+\.\w", text) or ("." in text and " " not in text.strip(" .")):
        text = re.sub(r"[._]", " ", text)
    q = _QUALITY.search(text)
    if q:
        text = text[: q.start()]
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .-_,–—")


def episode_code(e: Episode) -> str:
    """'S01E02', 'E07' (no season known), or '' for extras."""
    if e.number is None:
        return ""
    if e.season is None:
        return f"E{e.number:02d}"
    return f"S{e.season:02d}E{e.number:02d}"
