"""Build an HTML page of every movie under a folder.

Usage: python movie_library.py ["E:\\FILM" ["F:\\MOVIES" ...]] [--out library.html] [--api-key KEY] [--refresh]
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from mlib.env import ROOT_NAMES, default_env_files, find_api_key, find_value
from mlib import opener, overrides as overrides_mod, watchlist
from mlib.library import Cache, load_overrides, merge_same_show, resolve_all, resolve_shows
from mlib.probe import read_sizes
from mlib.progress import Status
from mlib.render import render_page
from mlib.scan import build_sections, scan_videos
from mlib.series import classify
from mlib.tmdb import Fetch, TmdbAuthError, TmdbClient, TmdbUnavailable, http_get


def _unique(paths: list[Path]) -> list[Path]:
    seen, out = set(), []
    for p in paths:
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


def _dry_run(roots: list[Path], overrides: dict[str, int | None]) -> int:
    for r in roots:
        movies, shows = classify(scan_videos(r), overrides)
        print(f"\n{r}: {len(movies)} movies, {len(shows)} shows")
        for s in shows:
            year = f" ({s.year})" if s.year else ""
            print(f"  SHOW {s.name}{year}: {len(s.episodes)} files")
            groups: dict[str, int] = {}
            for e in s.episodes:
                groups[e.group] = groups.get(e.group, 0) + 1
            for g, n in groups.items():
                print(f"      {g}: {n}")
            for f in s.folders:
                print(f"      from {f or '(top folder)'}")
    return 0


def main(argv: list[str] | None = None, fetch: Fetch = http_get,
         sleep: Callable[[float], None] = time.sleep, env_files: list[Path] | None = None,
         register: Callable[[str], bool] = opener.register) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    ap = argparse.ArgumentParser(description="Build an HTML page of the movies in one or more folders.")
    ap.add_argument("roots", nargs="*", metavar="folder",
                    help="folder(s) to scan, e.g. E:\\FILM F:\\MOVIES (default: FILM_DIR from env or .env, "
                         "several separated by ;)")
    ap.add_argument("--out", default="library.html", help="output HTML file (default: library.html)")
    ap.add_argument("--api-key", help="TMDb API key or read token (default: TMDB_API_KEY from env or .env)")
    ap.add_argument("--refresh", action="store_true", help="look every movie up again, ignoring the cache")
    ap.add_argument("--dry-run", action="store_true",
                    help="only list which files count as movies and which as TV shows (no TMDb, no page)")
    ap.add_argument("--open", metavar="URL", help=argparse.SUPPRESS)  # filmlib: link handler
    args = ap.parse_args(argv)
    if args.open is not None:
        # Launched by the browser, the working folder is arbitrary: a relative --out is
        # taken from this script's folder (the build registers an absolute one).
        out = Path(args.out)
        home = (out if out.is_absolute() else Path(__file__).resolve().parent / out).parent
        try:
            client = None
            match = opener.parse_match(args.open)
            if match is not None and isinstance(match[1], int):
                files_to_check = env_files if env_files is not None else [home / ".env", *default_env_files()]
                key = args.api_key or find_api_key(os.environ, files_to_check)
                if key.strip():
                    client = TmdbClient(key, fetch, sleep)
            return opener.open_url(args.open, home, client=client)
        except (ValueError, OSError) as e:
            return _fail(str(e))

    env_files = env_files if env_files is not None else default_env_files()
    root_args = args.roots or find_value(os.environ, env_files, ROOT_NAMES).split(";")
    roots = _unique([Path(r.strip().strip('"')) for r in root_args if r.strip().strip('"')])
    if not roots:
        return _fail("no movie folder given. Pass it (python movie_library.py \"E:\\FILM\") "
                     "or put FILM_DIR=E:\\FILM in .env (several: FILM_DIR=E:\\FILM;F:\\MOVIES).")
    missing = [r for r in roots if not r.is_dir()]
    roots = [r for r in roots if r.is_dir()]
    if not roots:
        return _fail("folder not found: " + ", ".join(str(r) for r in missing))
    for r in missing:
        print(f"warning: folder not found, skipping (its cached lookups are kept): {r}")
    out = Path(args.out).resolve()
    try:
        overrides = load_overrides(out.parent / "overrides.json")
    except ValueError as e:
        return _fail(str(e))

    if args.dry_run:
        return _dry_run(roots, overrides)
    api_key = args.api_key or find_api_key(os.environ, env_files)
    if not api_key.strip():
        return _fail("no TMDb API key. Put TMDB_API_KEY=... in a .env file, set the TMDB_API_KEY "
                     "environment variable, or pass --api-key.")
    client = TmdbClient(api_key, fetch, sleep)
    with Status() as status:
        status.set("Connecting to TMDb")
        try:
            client.search("Heat", 1995)
        except TmdbAuthError as e:
            status.stop()
            return _fail(f"{e}. Check the key at https://www.themoviedb.org/settings/api")
        except TmdbUnavailable as e:
            status.log(f"warning: TMDb unreachable ({e}); using cached data only where available")

        files = []
        for r in roots:
            status.set(f"Scanning {r}")
            found = scan_videos(r, log=status.log,
                                progress=lambda n, r=r: status.update(f"Scanning {r}: {n} video files"))
            status.log(f"Found {len(found)} video files under {r}")
            files += found
        movies, shows = classify(files, overrides)
        if shows:
            status.log(f"{len(movies)} movies and {len(shows)} series "
                       f"({sum(len(sh.episodes) for sh in shows)} episode files)")
        cache = Cache(out.parent / "library_cache")
        try:
            # With a drive missing, keep its cache entries so they aren't looked up again later.
            status.set("Looking up movies")
            infos = resolve_all(movies, client, cache, overrides, args.refresh, log=status.log,
                                prune=not missing, progress=lambda i, n: status.update(f"Looking up movies {i}/{n}"))
            status.set("Looking up series")
            show_infos = resolve_shows(shows, client, cache, overrides, args.refresh, log=status.log,
                                       prune=not missing,
                                       progress=lambda i, n: status.update(f"Looking up series {i}/{n}"))
        except TmdbAuthError as e:
            status.stop()
            return _fail(str(e))
        shows = merge_same_show(shows, show_infos)

        out.parent.mkdir(parents=True, exist_ok=True)
        status.set("Reading picture sizes")
        sizes = read_sizes(movies, cache.cache_dir, prune=not missing, log=status.log,
                           progress=lambda i, n: status.update(f"Reading picture sizes {i}/{n}"))
        status.set("Writing page")
        html = render_page(build_sections(movies), infos, roots, datetime.now(), shows, show_infos, sizes,
                           overrides=overrides)
        out.write_text(html, encoding="utf-8")
        watchlist.write_script(out.parent, watchlist.load(out.parent))
        overrides_mod.write_tmdb_script(out.parent, api_key)
        overrides_mod.clear_matches(out.parent)
    unmatched = sum(1 for v in movies if infos.get(v.rel) is None)
    unmatched_shows = sum(1 for sh in shows if show_infos.get(sh.key) is None)
    series = f"; {len(shows)} series, {unmatched_shows} not matched" if shows else ""
    print(f"Wrote {out}: {len(movies)} movies, {unmatched} not matched{series}")
    if not register(opener.handler_command(Path(__file__).resolve(), out)):
        print("warning: couldn't register filmlib: links, so Open folder won't open Explorer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
