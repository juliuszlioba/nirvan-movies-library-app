"""Offline stand-in for TMDb used by the tests."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
from email.message import Message


def http_error(code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("http://x", code, "err", headers, None)


class FakeTmdb:
    """Callable with the `fetch(url, headers)` signature.

    movies: {tmdb_id: details dict}; searches: {(query, year-or-None): [ids]}.
    fail: list of exceptions raised by the next calls, in order.
    """

    def __init__(self, movies=None, searches=None, shows=None, tv_searches=None):
        self.movies = movies or {}
        self.searches = searches or {}
        self.shows = shows or {}              # {tmdb_id: /tv details dict}
        self.tv_searches = tv_searches or {}  # {(query, first-air-year-or-None): [ids]}
        self.fail: list[Exception] = []
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url: str, headers: dict) -> bytes:
        self.calls.append((url, headers))
        if self.fail:
            raise self.fail.pop(0)
        parsed = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(parsed.query))
        if parsed.netloc == "image.tmdb.org":
            return b"JPEG" + parsed.path.encode()
        if parsed.path.endswith("/search/movie"):
            if "year" in q:  # any-release-date filter
                ids = self.searches.get((q["query"], int(q["year"]), "any"), [])
            else:
                year = int(q["primary_release_year"]) if "primary_release_year" in q else None
                ids = self.searches.get((q["query"], year), [])
            results = [{"id": i, "title": self.movies.get(i, {}).get("title", ""),
                        "release_date": self.movies.get(i, {}).get("release_date", "")} for i in ids]
            return json.dumps({"results": results}).encode()
        if parsed.path.endswith("/search/tv"):
            year = int(q["first_air_date_year"]) if "first_air_date_year" in q else None
            ids = self.tv_searches.get((q["query"], year), [])
            results = [{"id": i, "name": self.shows.get(i, {}).get("name", ""),
                        "original_name": self.shows.get(i, {}).get("original_name", ""),
                        "first_air_date": self.shows.get(i, {}).get("first_air_date", "")} for i in ids]
            return json.dumps({"results": results}).encode()
        if "/tv/" in parsed.path:
            tmdb_id = int(parsed.path.rsplit("/", 1)[1])
            if tmdb_id not in self.shows:
                raise http_error(404)
            return json.dumps({"id": tmdb_id, **self.shows[tmdb_id]}).encode()
        if "/movie/" in parsed.path:
            tmdb_id = int(parsed.path.rsplit("/", 1)[1])
            if tmdb_id not in self.movies:
                raise http_error(404)
            return json.dumps({"id": tmdb_id, **self.movies[tmdb_id]}).encode()
        raise AssertionError(f"unexpected url {url}")

    def urls(self, part: str) -> list[str]:
        return [u for u, _ in self.calls if part in u]


HEAT = {"title": "Heat", "release_date": "1995-12-15", "overview": "A heist.",
        "imdb_id": "tt0113277", "poster_path": "/heat.jpg"}

BEBOP = {"name": "Cowboy Bebop", "original_name": "カウボーイビバップ", "first_air_date": "1998-04-03",
         "overview": "Bounty hunters.", "poster_path": "/bebop.jpg", "number_of_seasons": 1,
         "number_of_episodes": 26, "external_ids": {"imdb_id": "tt0213338"},
         "seasons": [{"season_number": 0, "episode_count": 3}, {"season_number": 1, "episode_count": 26}]}
