"""Minimal TMDb client (standard library only)."""
from __future__ import annotations

import http.client
import difflib
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

from mlib.parse import ParsedName

API_BASE = "https://api.themoviedb.org/3"
POSTER_BASE = "https://image.tmdb.org/t/p/w342"

Fetch = Callable[[str, dict[str, str]], bytes]


def http_get(url: str, headers: dict[str, str]) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "movie-library/1.0", **headers})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


class TmdbUnavailable(Exception):
    """Network/HTTP failure after retries; the lookup should be retried on a later run."""


class TmdbAuthError(TmdbUnavailable):
    """TMDb rejected the API key (HTTP 401)."""


class TmdbNotFound(Exception):
    """TMDb has no such movie (HTTP 404)."""


@dataclass
class MovieInfo:
    tmdb_id: int
    title: str
    year: int | None
    overview: str
    imdb_id: str | None
    poster_path: str | None  # TMDb's "/abc.jpg"
    poster: str | None = None  # relative path from the output HTML, set after download
    kind: str = "movie"        # "movie" or "tv"; ids of the two kinds overlap on TMDb
    seasons: int | None = None        # TV only: regular seasons (specials not counted)
    episode_total: int | None = None  # TV only: episodes in those seasons
    genres: list[str] = field(default_factory=list)  # IMDb-style names, e.g. ["Crime", "Sci-Fi"]


# TMDb genre names -> the names IMDb uses. TV has combined genres; "TV Movie" has no IMDb match.
GENRE_NAMES = {"Science Fiction": ["Sci-Fi"], "Action & Adventure": ["Action", "Adventure"],
               "Sci-Fi & Fantasy": ["Sci-Fi", "Fantasy"], "War & Politics": ["War"], "Kids": ["Family"],
               "TV Movie": []}


def genre_names(d: dict) -> list[str]:
    """The genre names of a /movie or /tv details response, IMDb-style, without duplicates."""
    out: list[str] = []
    for g in d.get("genres") or []:
        name = g.get("name") if isinstance(g, dict) else None
        for n in GENRE_NAMES.get(name, [name] if name else []):
            if n not in out:
                out.append(n)
    return out


class TmdbClient:
    def __init__(self, api_key: str, fetch: Fetch = http_get,
                 sleep: Callable[[float], None] = time.sleep, attempts: int = 3):
        self.api_key = api_key.strip()
        self.fetch = fetch
        self.sleep = sleep
        self.attempts = attempts

    def _fetch(self, url: str, headers: dict[str, str]) -> bytes:
        last = ""
        for attempt in range(self.attempts):
            wait = 1.0
            try:
                return self.fetch(url, headers)
            except urllib.error.HTTPError as e:
                e.close()
                if e.code == 401:
                    raise TmdbAuthError("TMDb rejected the API key") from e
                if e.code == 404:
                    raise TmdbNotFound(url) from e
                if e.code != 429 and e.code < 500:
                    raise TmdbUnavailable(f"HTTP {e.code}") from e
                last = f"HTTP {e.code}"
                try:
                    wait = float((e.headers or {}).get("Retry-After") or 1)
                except ValueError:
                    pass
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                last = str(getattr(e, "reason", e))
            if attempt < self.attempts - 1:
                self.sleep(wait)
        raise TmdbUnavailable(last or "request failed")

    def _api(self, path: str, params: dict[str, str] | None = None) -> dict:
        params = dict(params or {})
        headers = {"Accept": "application/json"}
        if self.api_key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            params["api_key"] = self.api_key
        url = f"{API_BASE}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        body = self._fetch(url, headers)
        try:
            data = json.loads(body.decode("utf-8"))
        except ValueError as e:  # proxy/captive-portal HTML, truncated body
            raise TmdbUnavailable("TMDb returned an unreadable response") from e
        if not isinstance(data, dict):
            raise TmdbUnavailable("TMDb returned an unexpected response")
        return data

    def search(self, query: str, year: int | None, primary: bool = True) -> list[dict]:
        """primary=True filters on the original release year; False on any release date anywhere."""
        params = {"query": query, "include_adult": "false"}
        if year:
            params["primary_release_year" if primary else "year"] = str(year)
        return self._api("/search/movie", params).get("results") or []

    def details(self, tmdb_id: int) -> MovieInfo:
        d = self._api(f"/movie/{int(tmdb_id)}")
        date = d.get("release_date") or ""
        return MovieInfo(
            tmdb_id=int(d["id"]),
            title=d.get("title") or d.get("original_title") or "",
            year=int(date[:4]) if date[:4].isdigit() else None,
            overview=d.get("overview") or "",
            imdb_id=d.get("imdb_id") or None,
            poster_path=d.get("poster_path") or None,
            genres=genre_names(d),
        )

    def search_tv(self, query: str, year: int | None) -> list[dict]:
        """TV results, filtered on the first-air year when given."""
        params = {"query": query, "include_adult": "false"}
        if year:
            params["first_air_date_year"] = str(year)
        return self._api("/search/tv", params).get("results") or []

    def tv_details(self, tmdb_id: int) -> MovieInfo:
        d = self._api(f"/tv/{int(tmdb_id)}", {"append_to_response": "external_ids"})
        date = d.get("first_air_date") or ""
        regular = [s for s in d.get("seasons") or [] if isinstance(s, dict) and (s.get("season_number") or 0) > 0]
        episodes = sum(int(s.get("episode_count") or 0) for s in regular)
        return MovieInfo(
            tmdb_id=int(d["id"]),
            title=d.get("name") or d.get("original_name") or "",
            year=int(date[:4]) if date[:4].isdigit() else None,
            overview=d.get("overview") or "",
            imdb_id=(d.get("external_ids") or {}).get("imdb_id") or None,
            poster_path=d.get("poster_path") or None,
            kind="tv",
            seasons=len(regular) or d.get("number_of_seasons") or None,
            episode_total=episodes or d.get("number_of_episodes") or None,
            genres=genre_names(d),
        )

    def poster(self, poster_path: str) -> bytes:
        return self._fetch(POSTER_BASE + poster_path, {})


LOOSE_MIN_SIMILARITY = 0.6


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").casefold().replace("&", "and"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def _similarity(r: dict, title: str) -> float:
    want = _norm(title)
    return max(difflib.SequenceMatcher(None, want, _norm(r.get(k, ""))).ratio()
               for k in ("title", "original_title"))


def _result_year(r: dict) -> int | None:
    date = r.get("release_date") or ""
    return int(date[:4]) if date[:4].isdigit() else None


def _exact(r: dict, title: str) -> bool:
    """Same title ignoring case, accents, punctuation and spacing ("Chain Saw" == "Chainsaw")."""
    want = _norm(title).replace(" ", "")
    return want in (_norm(r.get(k, "")).replace(" ", "") for k in ("title", "original_title"))


def _pick(results: list[dict], title: str, year: int | None) -> dict | None:
    """Prefer an exact title match, then the closest year, then TMDb's own order."""
    if not results:
        return None
    def score(item):
        i, r = item
        ry = _result_year(r)
        diff = abs(ry - year) if (year and ry) else 99
        return (not _exact(r, title), diff, i)
    return min(enumerate(results), key=score)[1]


def lookup(parsed: ParsedName, client: TmdbClient) -> MovieInfo | None:
    """Best TMDb match for a parsed file name, or None when nothing matches.

    The year in the file name counts for more than an exact title, because shortened
    candidates ("Dune" for "Dune—Part 2") have many exact namesakes in other years.
      1. exact title (any candidate) released in the file year — original release year
         first, then any release date (festivals, other countries)
      2. the most similar title among those same-year results (similarity >= 0.6),
         e.g. "Dune: Part 2" -> "Dune: Part Two", "The Covenant" -> "Guy Ritchie's The Covenant"
      3. exact title with no year filter, closest year wins (typos in the file's year)
      4. TMDb's top result released in the file year
    """
    year = parsed.year
    year_passes = [True, False] if year else [True]
    loose: tuple[float, int, dict] | None = None
    first_hit: dict | None = None
    first_in_year: dict | None = None
    order = 0
    for primary in year_passes:
        for title in parsed.titles:
            results = client.search(title, year, primary)
            first_hit = first_hit or (results[0] if results else None)
            # Exact title, and originally released within a year of the file's year
            # (the any-date search also returns re-releases: "Dune" 2021 re-released in 2024).
            in_year = [r for r in results
                       if not year or _result_year(r) is None or abs(_result_year(r) - year) <= 1]
            first_in_year = first_in_year or (in_year[0] if in_year else None)
            best = _pick([r for r in in_year if _exact(r, title)], title, year)
            if best:
                return _details_or_none(client, best["id"])
            for r in in_year:
                sim = _similarity(r, title)
                order += 1
                if sim >= LOOSE_MIN_SIMILARITY and (loose is None or (sim, -order) > (loose[0], -loose[1])):
                    loose = (sim, order, r)
    if loose:
        return _details_or_none(client, loose[2]["id"])
    if not year:
        # Nothing to check a loose title against; trust TMDb's top result
        # ("Samurai II - Musashi Miyamoto 2" -> "Samurai II: Duel at Ichijoji Temple").
        return _details_or_none(client, first_hit["id"]) if first_hit else None
    for title in parsed.titles:
        results = client.search(title, None)
        best = _pick([r for r in results if _exact(r, title)], title, year)
        if best:
            return _details_or_none(client, best["id"])
    # Last resort: TMDb's top result from the file's year ("Star Wars IV - A New Hope" -> "Star Wars").
    return _details_or_none(client, first_in_year["id"]) if first_in_year else None


def _details_or_none(client: TmdbClient, tmdb_id: int) -> MovieInfo | None:
    try:
        return client.details(tmdb_id)
    except TmdbNotFound:
        return None


def _as_movie_result(r: dict) -> dict:
    """A /search/tv result with the movie field names the matching helpers use."""
    return {"id": r.get("id"), "title": r.get("name") or "", "original_title": r.get("original_name") or "",
            "release_date": r.get("first_air_date") or ""}


def lookup_tv(parsed: ParsedName, client: TmdbClient) -> MovieInfo | None:
    """Best TMDb TV match for a show name, or None.

    A show's year is often a season's year, not the first-air year, so the year only
    narrows the first pass and breaks ties afterwards:
      1. exact name (any candidate) that first aired in that year
      2. exact name without a year filter, closest first-air year wins
      3. the most similar name (similarity >= 0.6), preferring the first pass
      4. TMDb's top result
    """
    year = parsed.year
    loose: tuple[float, int, dict] | None = None
    first_hit: dict | None = None
    order = 0
    for with_year in ([True, False] if year else [False]):
        for title in parsed.titles:
            results = [_as_movie_result(r) for r in client.search_tv(title, year if with_year else None)]
            first_hit = first_hit or (results[0] if results else None)
            best = _pick([r for r in results if _exact(r, title)], title, year)
            if best:
                return _tv_details_or_none(client, best["id"])
            for r in results:
                sim = _similarity(r, title)
                order += 1
                if sim >= LOOSE_MIN_SIMILARITY and (loose is None or sim > loose[0]):
                    loose = (sim, order, r)
    if loose:
        return _tv_details_or_none(client, loose[2]["id"])
    return _tv_details_or_none(client, first_hit["id"]) if first_hit else None


def _tv_details_or_none(client: TmdbClient, tmdb_id: int) -> MovieInfo | None:
    try:
        return client.tv_details(tmdb_id)
    except TmdbNotFound:
        return None
