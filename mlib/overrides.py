"""Save manual match overrides from the page and keep cache + page scripts in sync.

`overrides.json` next to library.html is the durable record:
  - movie override: "<rel>" -> <tmdb_id>
  - series override: "<show_key>" -> "tv:<tmdb_id>"
  - mark as not identified: "<rel or show_key>" -> null
  - reset to automatic: key removed

Because a local file:// page cannot read JSON from disk, two tiny scripts are also
kept under `library_cache/`:
  - `tmdb.js`: exposes the TMDb key to the browser so the page can search TMDb live.
  - `matches.js`: records matches changed since the last full build so a page reload
    still shows the updated poster, plot and IMDb link immediately.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import fields
from pathlib import Path
from typing import Any

from mlib.library import Cache, SHOW_PREFIX, poster_name
from mlib.tmdb import MovieInfo, TmdbAuthError, TmdbClient, TmdbNotFound, TmdbUnavailable

FILE = "overrides.json"
TMDB_SCRIPT = Path("library_cache") / "tmdb.js"
MATCHES_SCRIPT = Path("library_cache") / "matches.js"
MATCHES_JSON = Path("library_cache") / "matches.json"
MAX_KEY = 1000
_LOCK = "overrides.lock"
_STALE = 10.0
_INFO_FIELDS = [f.name for f in fields(MovieInfo) if f.name != "poster"]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def valid_key(key: str) -> bool:
    norm = key.replace("\\", "/").strip("/")
    return 0 < len(norm) <= MAX_KEY and norm.strip() == norm and not any(ord(c) < 32 for c in norm)


def normalize_key(key: str) -> str:
    return key.replace("\\", "/").strip("/")


class _Lock:
    """Serialize concurrent filmlib:match clicks."""

    def __init__(self, home: Path, timeout: float = 5.0):
        self.path, self.timeout = Path(home) / _LOCK, timeout

    def __enter__(self):
        end = time.monotonic() + self.timeout
        while True:
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > _STALE:
                        self.path.unlink()
                        continue
                except OSError:
                    continue
                if time.monotonic() > end:
                    raise TimeoutError(f"{self.path} is held by another process")
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            self.path.unlink()
        except OSError:
            pass


def write_tmdb_script(home: Path, api_key: str) -> None:
    """Write `library_cache/tmdb.js` so the page can search TMDb directly."""
    data = json.dumps({"key": api_key.strip()}, ensure_ascii=True).replace("</", "<\\/")
    _write(Path(home) / TMDB_SCRIPT, f"window.FILMLIB_TMDB={data};\n")


def _load_matches(home: Path) -> dict[str, Any]:
    try:
        raw = json.loads((Path(home) / MATCHES_JSON).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def write_matches_script(home: Path, matches: dict[str, Any]) -> None:
    """Write `library_cache/matches.json` and `library_cache/matches.js`."""
    _write(Path(home) / MATCHES_JSON, json.dumps(matches, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    data = json.dumps(matches, ensure_ascii=True).replace("</", "<\\/")
    _write(Path(home) / MATCHES_SCRIPT, f"window.FILMLIB_MATCHES={data};\n")


def clear_matches(home: Path) -> None:
    """Clear pending page patches after a fresh library.html build."""
    write_matches_script(home, {})


def _load_raw_overrides(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{path}: invalid JSON ({e})") from e
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected an object mapping paths to TMDb ids")
    return raw


def _info_to_patch(info: MovieInfo) -> dict[str, Any]:
    return {
        "tmdb_id": info.tmdb_id,
        "kind": info.kind,
        "title": info.title,
        "year": info.year,
        "overview": info.overview,
        "imdb_id": info.imdb_id,
        "poster": info.poster,
        "poster_path": info.poster_path,
        "genres": info.genres,
        "seasons": info.seasons,
        "episode_total": info.episode_total,
    }


def apply_match(home: Path, kind: str, value: int | str, key: str,
                client: TmdbClient | None = None) -> dict[str, Any] | None:
    """Persist a match change to `overrides.json`, `library_cache/cache.json`,
    local posters and `library_cache/matches.js`.

    `kind`: "movie" or "tv"
    `value`: positive int TMDb id, "none" (mark unidentified -> null), or "reset" (remove override)
    `key`: relative movie path (`v.rel`) or show key (`show.key`)
    Returns the patch dict for matched items, or None for none/reset/offline.
    """
    if kind not in ("movie", "tv"):
        raise ValueError(f"unknown match kind: {kind!r}")
    if not valid_key(key):
        raise ValueError("invalid match key")
    if isinstance(value, bool) or (isinstance(value, int) and value <= 0):
        raise ValueError(f"invalid match value: {value!r}")
    if isinstance(value, str) and value not in ("none", "reset"):
        raise ValueError(f"invalid match value: {value!r}")

    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    norm = normalize_key(key)
    cache_key = f"{SHOW_PREFIX}{norm}" if kind == "tv" else norm
    patch_key = f"{kind}:{norm}"

    with _Lock(home):
        ov_path = home / FILE
        raw = _load_raw_overrides(ov_path)
        # Drop any existing key that normalizes to the same path (e.g. backslash variant).
        for existing in list(raw.keys()):
            if normalize_key(existing) == norm and existing != norm:
                raw.pop(existing, None)

        cache = Cache(home / "library_cache")
        matches = _load_matches(home)

        if value == "reset":
            raw.pop(norm, None)
            _write(ov_path, json.dumps(raw, ensure_ascii=False, indent=2) + "\n")
            cache.entries.pop(cache_key, None)
            cache.save()
            matches.pop(patch_key, None)
            write_matches_script(home, matches)
            return None

        if value == "none":
            raw[norm] = None
            _write(ov_path, json.dumps(raw, ensure_ascii=False, indent=2) + "\n")
            cache.put(cache_key, {"status": "unmatched", "override": True, "tmdb_id": None})
            cache.save()
            matches[patch_key] = None
            write_matches_script(home, matches)
            return None

        # Matched to a specific TMDb ID.
        tmdb_id = int(value)
        raw[norm] = f"tv:{tmdb_id}" if kind == "tv" else tmdb_id
        _write(ov_path, json.dumps(raw, ensure_ascii=False, indent=2) + "\n")

        info: MovieInfo | None = None
        if client is not None:
            try:
                info = client.tv_details(tmdb_id) if kind == "tv" else client.details(tmdb_id)
            except (TmdbAuthError, TmdbNotFound, TmdbUnavailable):
                info = None

        if info is not None:
            if info.poster_path:
                poster_dir = cache.cache_dir / "posters"
                target = poster_dir / poster_name(info)
                if not target.exists():
                    try:
                        data = client.poster(info.poster_path)
                        poster_dir.mkdir(parents=True, exist_ok=True)
                        tmp = target.with_suffix(".part")
                        tmp.write_bytes(data)
                        os.replace(tmp, target)
                    except (TmdbAuthError, TmdbNotFound, TmdbUnavailable):
                        pass
                if target.exists():
                    info.poster = f"{cache.cache_dir.name}/posters/{target.name}"

            entry: dict[str, Any] = {"status": "matched", **{k: getattr(info, k) for k in _INFO_FIELDS}}
            entry["override"] = True
            entry["tmdb_id"] = tmdb_id
            cache.put(cache_key, entry)
            cache.save()

            patch = _info_to_patch(info)
            matches[patch_key] = patch
            write_matches_script(home, matches)
            return patch

        # Offline or no client: invalidate stale cache entry so next build fetches it.
        cache.entries.pop(cache_key, None)
        cache.save()
        return None
