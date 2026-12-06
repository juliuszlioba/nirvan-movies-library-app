"""Resolve scanned files to TMDb movies, using a JSON cache and manual overrides."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Callable

from mlib.parse import ParsedName, parse_filename
from mlib.scan import VideoFile
from mlib.series import Show, find_override, merge_into
from mlib.tmdb import (MovieInfo, TmdbAuthError, TmdbClient, TmdbNotFound, TmdbUnavailable, lookup,
                       lookup_tv)

SAVE_EVERY = 25
_INFO_FIELDS = [f.name for f in fields(MovieInfo) if f.name != "poster"]


class Cache:
    def __init__(self, cache_dir: Path):
        self.cache_dir = Path(cache_dir)
        self.path = self.cache_dir / "cache.json"
        self.entries: dict[str, dict] = {}
        if self.path.exists():
            try:
                self.entries = json.loads(self.path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                self.entries = {}

    def get(self, rel: str) -> dict | None:
        return self.entries.get(rel)

    def put(self, rel: str, entry: dict) -> None:
        self.entries[rel] = entry

    def prune(self, keep: set[str]) -> None:
        self.entries = {k: v for k, v in self.entries.items() if k in keep}

    def save(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.entries, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)


class TvId(int):
    """A TMDb TV id from an override ("tv:1399"); a plain int is a movie id."""

_KIND_ID = re.compile(r"^(movie|tv):(\d+)$")


def load_overrides(path: Path) -> dict[str, int | None]:
    """path (file or folder, POSIX) -> movie id (int), TV id (TvId) or None (= no match)."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError(f"{path}: invalid JSON ({e})") from e
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected an object mapping paths to TMDb ids")
    out: dict[str, int | None] = {}
    for key, value in raw.items():
        if isinstance(value, str) and _KIND_ID.match(value.strip()):
            kind, number = _KIND_ID.match(value.strip()).groups()
            value = TvId(number) if kind == "tv" else int(number)
        elif value is not None and (isinstance(value, bool) or not isinstance(value, int)):
            raise ValueError(f"{path}: value for {key!r} must be a TMDb movie id, \"tv:<id>\", "
                             f"\"movie:<id>\" or null")
        out[key.replace("\\", "/").strip("/")] = value
    return out


def _override_for(rel: str, overrides: dict[str, int | None]) -> tuple[bool, int | None]:
    key = find_override(rel, overrides)
    return (True, overrides[key]) if key is not None else (False, None)


def _entry_to_info(entry: dict) -> MovieInfo | None:
    if entry.get("status") != "matched":
        return None
    # Entries cached before a field existed (e.g. "kind") take the field's default.
    return MovieInfo(**{k: entry[k] for k in _INFO_FIELDS if k in entry})


def poster_name(info: MovieInfo) -> str:
    # Movie posters keep their old names; TV ids overlap movie ids, so they get a prefix.
    return f"tv-{info.tmdb_id}.jpg" if info.kind == "tv" else f"{info.tmdb_id}.jpg"


@dataclass
class _Item:
    key: str                     # cache key
    label: str                   # for the log
    has_ov: bool
    ov: int | None
    lookup: Callable[[], MovieInfo | None]
    by_id: Callable[[int], MovieInfo]


def _resolve(items: list[_Item], client: TmdbClient, cache: Cache, refresh: bool,
             log: Callable[[str], None],
             progress: Callable[[int, int], None] | None = None) -> dict[str, MovieInfo | None]:
    poster_dir = cache.cache_dir / "posters"
    results: dict[str, MovieInfo | None] = {}
    new = 0
    total = len(items)
    for i, it in enumerate(items, 1):
        if progress:
            progress(i, total)
        entry = None if refresh else cache.get(it.key)
        if entry is not None and (bool(entry.get("override")) != it.has_ov
                                  or (it.has_ov and entry.get("tmdb_id") != it.ov)):
            entry = None  # override added, changed or removed since this was cached

        if entry is not None and entry.get("status") == "matched" and "genres" not in entry \
                and entry.get("tmdb_id") is not None:
            # Cached before genres were stored: fetch the details once more for them.
            try:
                entry = {**entry, "genres": it.by_id(entry["tmdb_id"]).genres}
            except TmdbAuthError:
                raise
            except TmdbNotFound:
                entry = {**entry, "genres": []}
            except TmdbUnavailable as e:
                log(f"[{i}/{total}] {it.label} -> genres not fetched, will retry next run ({e})")
            if "genres" in entry:
                cache.put(it.key, entry)
                new += 1
                if new % SAVE_EVERY == 0:
                    cache.save()

        if entry is None:
            try:
                if it.has_ov and it.ov is None:
                    info = None
                elif it.has_ov:
                    try:
                        info = it.by_id(it.ov)
                    except TmdbNotFound:
                        info = None
                else:
                    info = it.lookup()
            except TmdbAuthError:
                raise
            except TmdbUnavailable as e:
                log(f"[{i}/{total}] {it.label} -> network error, will retry next run ({e})")
                previous = cache.get(it.key)  # keep showing what we had (e.g. during --refresh)
                if previous is None:
                    results[it.key] = None
                    continue
                entry = previous
            else:
                entry = ({"status": "matched", **{k: getattr(info, k) for k in _INFO_FIELDS}}
                         if info else {"status": "unmatched"})
                if it.has_ov:
                    entry["override"] = True
                    # Also for null / unknown ids, so it isn't refetched. Plain int: a TvId
                    # read back from the cache must not change how the id prints in file names.
                    entry["tmdb_id"] = None if it.ov is None else int(it.ov)
                cache.put(it.key, entry)
                new += 1
                label = f"{info.title} ({info.year})" if info else "not matched"
                log(f"[{i}/{total}] {it.label} -> {label}")
                if new % SAVE_EVERY == 0:
                    cache.save()

        info = _entry_to_info(entry)
        if info and info.poster_path:
            target = poster_dir / poster_name(info)
            if not target.exists():
                try:
                    data = client.poster(info.poster_path)
                    poster_dir.mkdir(parents=True, exist_ok=True)
                    tmp = target.with_suffix(".part")
                    tmp.write_bytes(data)
                    os.replace(tmp, target)  # never leave a half-written poster behind
                except (TmdbUnavailable, TmdbNotFound) as e:
                    log(f"[{i}/{total}] poster download failed for {info.title} ({e})")
            if target.exists():
                info.poster = f"{cache.cache_dir.name}/posters/{target.name}"
        results[it.key] = info
    return results


def resolve_all(files: list[VideoFile], client: TmdbClient, cache: Cache,
                overrides: dict[str, int | None], refresh: bool,
                log: Callable[[str], None] = print, prune: bool = True,
                progress: Callable[[int, int], None] | None = None) -> dict[str, MovieInfo | None]:
    """Look up every movie file (cache first). `prune=False` keeps cache entries for files
    not in `files`, e.g. while one of several scanned drives is unplugged."""
    items = []
    for v in files:
        has_ov, ov = _override_for(v.rel, overrides)
        if isinstance(ov, TvId):  # a show's folder override; this file was kept as a movie
            has_ov, ov = False, None
        items.append(_Item(v.rel, v.rel, has_ov, ov,
                           lambda v=v: lookup(parse_filename(v.path.stem, v.path.parent.name), client),
                           client.details))
    try:
        return _resolve(items, client, cache, refresh, log, progress)
    finally:
        if prune:
            keep = {f.rel for f in files}
            cache.prune({k for k in cache.entries if k.startswith(SHOW_PREFIX) or k in keep})
        cache.save()


SHOW_PREFIX = "tv::"


def show_override(show: Show, overrides: dict[str, int | None]) -> tuple[bool, int | None]:
    """The override that names this show: on its key or on one of its folders."""
    if show.key in overrides:
        return True, overrides[show.key]
    for folder in show.folders:
        key = find_override(folder, overrides) if folder else None
        if key is not None and (overrides[key] is None or isinstance(overrides[key], TvId)):
            return True, overrides[key]
    return False, None


def resolve_shows(shows: list[Show], client: TmdbClient, cache: Cache,
                  overrides: dict[str, int | None], refresh: bool,
                  log: Callable[[str], None] = print, prune: bool = True,
                  progress: Callable[[int, int], None] | None = None) -> dict[str, MovieInfo | None]:
    """Look up every show once (cache key "tv::<show key>"); returns show key -> info."""
    items = []
    for s in shows:
        has_ov, ov = show_override(s, overrides)
        items.append(_Item(SHOW_PREFIX + s.key, f"{s.name} [series]", has_ov, ov,
                           lambda s=s: lookup_tv(ParsedName([s.name], s.year), client),
                           client.tv_details))
    try:
        found = _resolve(items, client, cache, refresh, log, progress)
    finally:
        if prune:
            keep = {SHOW_PREFIX + s.key for s in shows}
            cache.prune({k for k in cache.entries if not k.startswith(SHOW_PREFIX) or k in keep})
        cache.save()
    return {s.key: found.get(SHOW_PREFIX + s.key) for s in shows}


def merge_same_show(shows: list[Show], infos: dict[str, MovieInfo | None]) -> list[Show]:
    """Shows that TMDb says are the same series (e.g. two differently named folders) become one."""
    out: list[Show] = []
    by_id: dict[int, Show] = {}
    for s in shows:
        info = infos.get(s.key)
        if info is None or info.tmdb_id not in by_id:
            out.append(s)
            if info is not None:
                by_id[info.tmdb_id] = s
            continue
        merge_into(by_id[info.tmdb_id], s)
    return out
