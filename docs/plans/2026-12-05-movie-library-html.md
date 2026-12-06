# Movie Library HTML Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python script that scans `E:\FILM` for video files, looks each movie up on TMDb, and writes one offline HTML page of poster cards grouped by folder.

**Architecture:** Four small modules in a `mlib` package (parse file names → scan & group folders → TMDb lookup with a JSON cache → render HTML) plus a thin CLI `movie_library.py`. Network access goes through one injectable `fetch` function so everything is testable offline.

**Tech Stack:** Python 3 standard library only (`pathlib`, `urllib`, `json`, `html`, `re`, `dataclasses`, `argparse`, `unittest`). No third-party packages.

**Spec:** `docs/specs/2026-12-05-movie-library-html-design.md`

## Global Constraints

- Standard library only; tests use `unittest` (`python -m unittest discover -s tests -v`), not pytest.
- Video extensions (case-insensitive): `.mkv .mp4 .avi .mov .wmv .m4v .mpg .mpeg .ts .m2ts .webm .flv .vob`. Everything else ignored.
- Excluded folder names (case-insensitive, whole subtree): `extras`, `sample`, `samples`, `trailers`, `featurettes`. Excluded file stems: containing word `sample` or `trailer`.
- API key from `--api-key` or env `TMDB_API_KEY`. Accept both a v3 key (sent as `api_key=` query param) and a v4 read token (starts with `eyJ`, sent as `Authorization: Bearer`).
- Posters: TMDb `w342` size, saved to `library_cache/posters/<tmdb_id>.jpg` next to the output HTML.
- Cache: `library_cache/cache.json` (UTF-8), keyed by file path relative to the root, POSIX separators.
- Overrides: `overrides.json` next to the output HTML; key = relative file path or relative folder path; value = TMDb id (int) or `null` (= force "not matched").
- IMDb link: `https://www.imdb.com/title/<imdb_id>/`, `target="_blank"`. Folder link: `Path(folder).as_uri()`.
- Plot trimmed to ~200 chars on a word boundary with `…`.
- One file = one card. Output is a single self-contained HTML file (inline CSS/JS); only poster images are external (relative paths).
- All file I/O uses `encoding="utf-8"`.

## Review Focus

1. **Non-ASCII and special characters in paths** (`악마를 보았다`, `Скиф`, `Érik`, `&`, `'`, `#`, `%`): folder links must be percent-encoded and HTML-escaped, titles must render correctly. → test in Task 4.
2. **Network failure or HTTP 429 mid-run** (~1,800 requests): a failed lookup must not be cached as "unmatched"; work done so far must be saved; 429 must wait `Retry-After` and retry. → tests in Task 3.
3. **Missing/invalid API key or root folder**: clear one-line error and exit code 2 before scanning. → test in Task 5.
4. **TMDb result with no poster, no overview, or no `imdb_id`**: card renders without broken image or dead IMDb link. → test in Task 4.
5. **Files renamed/moved/deleted between runs**: stale cache entries pruned; renamed file is looked up fresh. → test in Task 3.

---

### Task 1: File-name parser

**Files:**
- Create: `mlib/__init__.py` (empty), `mlib/parse.py`
- Test: `tests/__init__.py` (empty), `tests/test_parse.py`
- Also: `git init` in the project root and a `.gitignore` containing `library_cache/`, `library.html`, `__pycache__/`.

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class ParsedName:
      titles: list[str]   # search candidates, best first; never empty
      year: int | None
  def parse_filename(stem: str, folder_name: str) -> ParsedName
  ```

- [ ] **Step 1: Write the failing tests** (`tests/test_parse.py`, `unittest.TestCase`), each asserting `parse_filename(stem, folder)`:

| stem | folder | expected `titles[0]` | year | also in `titles` |
|---|---|---|---|---|
| `Accountant, The (2016) O'Connor, Gavin [1080p]` | `Action & Thriller` | `The Accountant` | 2016 | |
| `Leon, the Professional (1994) Besson, Luc` | any | `Leon, the Professional` | 1994 | |
| `Balle perdue [a.k.a. Lost Bullet] (2020) Guillaume, Pierret [720p]` | any | `Balle perdue` | 2020 | `Lost Bullet` |
| `Scythian, The [a.k.a. Скиф a.k.a. Skif a.k.a. The Warrior] (2018) Mosafir, Rustam [1080p]` | any | `The Scythian` | 2018 | `Скиф`, `Skif`, `The Warrior` |
| `Serbuan Maut [The Raid, Redemption] (2011) Evans, Gareth` | any | `Serbuan Maut` | 2011 | `The Raid, Redemption` |
| `Kon, Satoshi (2006) Paprika [1080p]` | `Kon, Satoshi` | `Paprika` | 2006 | `Kon, Satoshi` (last) |
| `Saulnier, Jeremy (2024) Rebel Ridge [1080p]` | `Action & Thriller` | `Rebel Ridge` | 2024 | |
| `Killer, The—Girl Who Deserves to Die (2022) Choi, Jae-hoon [1080p]` | any | `The Killer: Girl Who Deserves to Die` | 2022 | `The Killer` |
| `Atlantis--The Lost Empire (2001) Trousdale, Gary & Wise, Kirk [1080p]` | any | `Atlantis: The Lost Empire` | 2001 | |
| `Assault on Precinct 13 (2005) [1976 Remake] Richet, Jean-François [1080p]` | any | `Assault on Precinct 13` | 2005 | |
| `Memories [Anth.] (1995) Morimoto, Kōji [1080p]` | any | `Memories` | 1995 | *not* `Anth.` |
| `Bon Cop, Bad Cop (2006), Canuel, Érik [720p]` | any | `Bon Cop, Bad Cop` | 2006 | |
| `Safe (2012) Yakin Boaz [1080p]` | any | `Safe` | 2012 | |
| `Mr Lonesome (2019) [1080p] [WEBRip] [YTS.MX]` | any | `Mr Lonesome` | 2019 | |
| `Yol.1982.(The.Road-Turkish).720p..x264-Classics` | any | `Yol` | 1982 | |
| `Some.Movie_Name.2010.1080p.BluRay.x264` | any | `Some Movie Name` | 2010 | |
| `movie` | `Heat (1995)` | `Heat` | 1995 | |
| `Nobody (2021) Naishuller, Ilya` | any | `Nobody` | 2021 | |

- [ ] **Step 2: Run tests to verify they fail**
Run: `python -m unittest tests.test_parse -v` → FAIL (`ModuleNotFoundError: mlib.parse`).

- [ ] **Step 3: Implement `parse_filename` in `mlib/parse.py`**
Algorithm (the tests pin the outputs; this pins the rules):
1. If stem has no spaces and contains `.` or `_` (scene style): replace `.`/`_` with spaces, year = first `(19|20)\d\d` token, title = text before it with brackets/parens removed; collapse spaces. Return.
2. If stem (lowercased) is generic (`movie`, `film`, `video`) or empty after cleaning → parse `folder_name` instead.
3. Find the first `(YYYY)`; `before` = text before, `after` = text after (with leading `,` stripped). No `(YYYY)` → whole stem is `before`, year `None`.
4. From `before`, pull every `[...]`: if it contains `a.k.a.` → split on `a.k.a.`, each non-empty stripped part is an alt title; else if it matches tag regex `(?i)remake|remaster|anth\.?|silent|cut|edition|\d{3,4}p` → drop; else → alt title. Strip `{...}` blocks everywhere.
5. Director-first swap: if `before` (cleaned) matches `^[^,]+, [^,]+$`, its second part is not an article (`the|a|an`), and `after` with `[...]`/`{...}` removed is non-empty and contains no comma → primary = cleaned `after`, and `before` is appended as the last candidate.
6. Title normalisation on the primary: split on `—` or `--` into segments; in the first segment move a trailing `, The|, A|, An` (case-insensitive) to the front; rejoin with `: `. If there was a subtitle, append first segment alone as an extra candidate.
7. `titles` = primary, alt titles, fallbacks (in that order, de-duplicated).

- [ ] **Step 4: Run tests to verify they pass**
Run: `python -m unittest tests.test_parse -v` → all PASS.

- [ ] **Step 5: Commit**
`git add .gitignore mlib tests docs && git commit -m "feat: parse movie file names into TMDb search candidates"`

---

### Task 2: Scan folders and build sections

**Files:**
- Create: `mlib/scan.py`
- Test: `tests/test_scan.py`

**Interfaces:**
- Produces:
  ```python
  VIDEO_EXTS: frozenset[str]
  @dataclass(frozen=True)
  class VideoFile:
      path: Path      # absolute
      rel: str        # relative to root, POSIX separators (cache/override key)
      mtime: float
  @dataclass
  class Group:
      heading: str               # "" for movies directly in the section folder, else "Era › Sub"
      files: list[VideoFile]
  @dataclass
  class Section:
      name: str                  # first-level folder name, or "Other"
      groups: list[Group]
  def scan_videos(root: Path) -> list[VideoFile]
  def build_sections(files: list[VideoFile]) -> list[Section]
  ```

- [ ] **Step 1: Write the failing tests** (build a temp tree with `tempfile.TemporaryDirectory`, empty files):
  - `test_only_video_files`: tree with `a.mp4`, `b.MKV`, `c.srt`, `d.txt`, `e.m4a`, `f.jpg` → `scan_videos` returns exactly `a.mp4`, `b.MKV`.
  - `test_excludes_extras_subtree`: `Science Fiction/EXTRAS/Alien (1979) Extras/x.mp4` and `Science Fiction/Deleted/sample.mkv` → excluded; `Science Fiction/Alien (1979).mp4` → included.
  - `test_rel_is_posix`: `rel` for `Crime & Thriller/Crime & Thriller [1980's]/Heat (1995).mp4` equals that string with `/`.
  - `test_sections_genre_and_era`: files in `Crime/Crime [1980's]/a.mp4`, `Crime/Crime [1970's]/b.mp4`, `Crime/c.mp4` → one Section `Crime`, groups headings in order `["", "Crime [1970's]", "Crime [1980's]"]`.
  - `test_nested_heading`: `Animation/Studio Ghibli/x.mp4` → section `Animation`, heading `Studio Ghibli`; `A/B/C/x.mp4` → heading `B › C`.
  - `test_single_movie_folder_collapses`: `Drama/Australia (2008)/Australia.mp4` (only video in that folder, no subfolders with videos) → placed in group heading `""` of section `Drama`; `Mr Lonesome (2019) [1080p]/m.mp4` at root → section `Other`.
  - `test_section_order`: sections sorted case-insensitively by name, `Other` last; empty folders produce no section or group.

- [ ] **Step 2: Run** `python -m unittest tests.test_scan -v` → FAIL.

- [ ] **Step 3: Implement `scan_videos` and `build_sections` in `mlib/scan.py`**
  `scan_videos`: `os.walk` with `dirnames[:]` pruned for excluded names; sorted output by `rel`. `build_sections`: compute each file's folder parts from `rel`; if a folder directly holds exactly one video and no deeper folder under it holds videos, drop that last part (once). Section = parts[0] or `Other`; heading = `" › ".join(parts[1:])`. Files within a group sorted by `rel`.

- [ ] **Step 4: Run** `python -m unittest tests.test_scan -v` → all PASS.

- [ ] **Step 5: Commit** `git commit -am "feat: scan video files and group them by folder"` (add new files first).

---

### Task 3: TMDb client, lookup, cache and overrides

**Files:**
- Create: `mlib/tmdb.py`, `mlib/library.py`
- Test: `tests/test_tmdb.py`, `tests/test_library.py`

**Interfaces:**
- Consumes: `ParsedName`, `parse_filename` (Task 1); `VideoFile` (Task 2).
- Produces:
  ```python
  # mlib/tmdb.py
  Fetch = Callable[[str, dict[str, str]], bytes]   # (url, headers) -> body; raises urllib.error.HTTPError/URLError
  def http_get(url: str, headers: dict[str, str]) -> bytes
  class TmdbUnavailable(Exception): ...            # network/HTTP failure after retries
  @dataclass
  class MovieInfo:
      tmdb_id: int; title: str; year: int | None
      overview: str; imdb_id: str | None; poster_path: str | None   # TMDb's "/abc.jpg"
      poster: str | None = None                    # relative path from output dir, set after download
  class TmdbClient:
      def __init__(self, api_key: str, fetch: Fetch = http_get, sleep: Callable[[float], None] = time.sleep)
      def search(self, query: str, year: int | None) -> list[dict]
      def details(self, tmdb_id: int) -> MovieInfo
      def poster(self, poster_path: str) -> bytes
  def lookup(parsed: ParsedName, client: TmdbClient) -> MovieInfo | None   # None = no match

  # mlib/library.py
  class Cache:
      def __init__(self, cache_dir: Path)          # loads cache.json if present
      def get(self, rel: str) -> dict | None
      def put(self, rel: str, entry: dict) -> None
      def prune(self, keep: set[str]) -> None
      def save(self) -> None                       # atomic: write tmp then os.replace
  def load_overrides(path: Path) -> dict[str, int | None]
  def resolve_all(files: list[VideoFile], client: TmdbClient, cache: Cache,
                  overrides: dict[str, int | None], refresh: bool,
                  log: Callable[[str], None] = print) -> dict[str, MovieInfo | None]
  ```
  Cache entry shape: `{"status": "matched", "tmdb_id", "title", "year", "overview", "imdb_id", "poster_path", "poster"}` or `{"status": "unmatched"}`.

- [ ] **Step 1: Write failing tests** (`fetch` is a fake that records calls and returns canned JSON bytes; `sleep` is a no-op recorder):
  - `test_v3_key_sent_as_query_param` / `test_v4_token_sent_as_bearer`: key `abc123` → URL contains `api_key=abc123`, no auth header; key `eyJhbGciOi...` → header `Authorization: Bearer eyJ...`, no `api_key` in URL.
  - `test_search_passes_year`: `search("Heat", 1995)` URL contains `query=Heat` and `year=1995`, `include_adult=false`.
  - `test_details_maps_fields`: canned `/movie/949` JSON (`title`, `release_date: "1995-12-15"`, `overview`, `imdb_id: "tt0113277"`, `poster_path: "/x.jpg"`) → `MovieInfo(949, "Heat", 1995, ..., "tt0113277", "/x.jpg")`; empty `imdb_id`/`poster_path`/`release_date` → `None`.
  - `test_lookup_falls_back_through_candidates`: search returns `[]` for `Balle perdue`, results for `Lost Bullet` → details fetched for that id.
  - `test_lookup_retries_without_year`: all candidates empty with year, primary has result without year → match; all empty → `None`.
  - `test_429_waits_and_retries`: fetch raises `HTTPError` 429 with `Retry-After: 2` once, then succeeds → `sleep(2)` called, result returned. Three consecutive failures (429/URLError) → `TmdbUnavailable`.
  - `test_resolve_uses_cache`: cached matched entry → no fetch calls; `refresh=True` → fetched again.
  - `test_resolve_network_failure_not_cached`: lookup raises `TmdbUnavailable` → result `None` for that file, `cache.get(rel)` is `None` (retried next run), other files still resolved, cache saved.
  - `test_unmatched_is_cached`: lookup returns `None` → entry `{"status": "unmatched"}`; next run makes no fetch.
  - `test_override_file_and_folder`: override for the file's `rel` = 603 → `details(603)` used, no search; override for its parent folder applies too (file key wins over folder key); `null` → `None` with no fetch; cached entry with a different `tmdb_id` than the override is re-fetched.
  - `test_poster_downloaded_once`: matched with `poster_path` → bytes written to `<cache_dir>/posters/<id>.jpg`, `MovieInfo.poster == "library_cache/posters/<id>.jpg"`; existing file → not re-downloaded.
  - `test_prune_removes_missing_files`: cache with `old.mp4` not in `files` → removed after `resolve_all`.
  - `test_cache_roundtrip_unicode`: put entry with title `악마를 보았다`, save, reload → identical.

- [ ] **Step 2: Run** `python -m unittest tests.test_tmdb tests.test_library -v` → FAIL.

- [ ] **Step 3: Implement `mlib/tmdb.py`**
  Base `https://api.themoviedb.org/3`; endpoints `/search/movie`, `/movie/{id}`; poster base `https://image.tmdb.org/t/p/w342`. Retry up to 3 attempts on 429/5xx/`URLError`, sleeping `Retry-After` (default 1s); a 404 from details is treated as no match (`lookup` returns `None`). `lookup`: for each candidate `search(c, year)`, first non-empty → `details(results[0]["id"])`; if none and `year` is set, `search(titles[0], None)`.

- [ ] **Step 4: Implement `mlib/library.py`**
  `resolve_all` per file: override (file key, else nearest folder key) → cache (skip if `refresh`, or override id ≠ cached id) → `lookup(parse_filename(path.stem, path.parent.name), client)`. Download poster if missing. Log one line per new lookup (`[123/900] Heat (1995) -> matched`). Save cache every 25 new lookups and at end; prune to current `rel`s. `load_overrides` returns `{}` when the file is missing; invalid JSON → raise `ValueError` with the file path.

- [ ] **Step 5: Run** the tests → all PASS. Then full suite `python -m unittest discover -s tests -v` → PASS.

- [ ] **Step 6: Commit** `git add mlib tests && git commit -m "feat: TMDb lookup with cache, overrides and poster download"`

---

### Task 4: Render the HTML page

**Files:**
- Create: `mlib/render.py`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: `parse_filename` (Task 1, for unmatched card titles); `Section`, `Group`, `VideoFile` (Task 2); `MovieInfo` (Task 3).
- Produces: `def render_page(sections: list[Section], infos: dict[str, MovieInfo | None], root: Path, generated: datetime) -> str`

- [ ] **Step 1: Write failing tests** (parse output with `html.parser` or substring asserts):
  - `test_card_matched`: card contains `<img` with `src="library_cache/posters/949.jpg"` and `loading="lazy"`, title `Heat (1995)`, `href="https://www.imdb.com/title/tt0113277/"` with `target="_blank"`, and folder `href` equal to `html.escape(path.parent.as_uri())`.
  - `test_card_unmatched`: `infos[rel] is None` → placeholder poster element (no `<img>`), title from `parse_filename(...).titles[0]`, a "not matched" label, folder link present, no IMDb link.
  - `test_missing_poster_and_imdb`: matched but `poster=None`, `imdb_id=None` → placeholder, no IMDb link, no `None` text anywhere in output.
  - `test_escaping_and_unicode`: section `Action & Thriller`, file `I Saw the Devil [a.k.a. 악마를 보았다] (2010) … #1 100%.mp4`, title `I Saw the Devil <b>` → output contains `Action &amp; Thriller`, `악마를 보았다` literally, `&lt;b&gt;`, folder URL contains `%23`/`%25` not raw `#`/`%`; output starts with `<!doctype html>` and has `<meta charset="utf-8">`.
  - `test_plot_trimmed`: 500-char overview → card text ≤ 201 chars ending with `…`, cut at a space.
  - `test_toc_and_sections`: TOC links `href="#sec-<n>"` to each section with its movie count; each section is a `<details open>` with `<summary>` name; group headings rendered as `<h3>` except empty heading.
  - `test_summary_line`: contains `N movies`, `M not matched` and the generated date `2026-12-05`.
  - `test_data_attributes`: each card has `data-title` (lowercased), `data-year`, `data-added` (mtime int) for the JS.

- [ ] **Step 2: Run** `python -m unittest tests.test_render -v` → FAIL.

- [ ] **Step 3: Implement `render_page`**
  Every interpolated string through `html.escape`. Inline CSS: dark theme, responsive grid `repeat(auto-fill, minmax(180px, 1fr))`, 2:3 poster box. Inline JS: a search box filters cards on `data-title` and hides groups/sections with no visible cards; a sort `<select>` (Title / Year / Recently added) reorders cards within each group by the data attributes. Page works with JS disabled (all cards visible, title order).

- [ ] **Step 4: Run** tests → all PASS.

- [ ] **Step 5: Commit** `git add mlib/render.py tests/test_render.py && git commit -m "feat: render movie library HTML page"`

---

### Task 5: CLI and real run on E:\FILM

**Files:**
- Create: `movie_library.py`, `README.md` (usage, how to get a TMDb key, overrides format)
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `scan_videos`, `build_sections` (Task 2); `TmdbClient`, `Cache`, `load_overrides`, `resolve_all` (Task 3); `render_page` (Task 4).
- Produces: `def main(argv: list[str] | None = None, fetch: Fetch = http_get) -> int`
  Args: `root` (positional), `--out` (default `library.html`), `--api-key`, `--refresh`.

- [ ] **Step 1: Write failing tests**
  - `test_missing_key`: no `--api-key`, `TMDB_API_KEY` unset → returns 2, stderr contains `TMDB_API_KEY`, no files written.
  - `test_missing_root`: nonexistent root → returns 2, stderr names the path.
  - `test_end_to_end_fake`: temp tree with two videos + an `.srt`, fake fetch → returns 0; `--out` file exists, contains 2 cards; `library_cache/cache.json` and poster written next to the output file; prints final line `Wrote <path>: 2 movies, 0 not matched`.
  - `test_invalid_api_key`: fake fetch raises 401 → returns 2 with message `TMDb rejected the API key` (check once with the first search before the loop — `TmdbClient` raises a dedicated `TmdbAuthError(TmdbUnavailable)` on 401).

- [ ] **Step 2: Run** `python -m unittest tests.test_cli -v` → FAIL.

- [ ] **Step 3: Implement `main`** wiring: validate → scan → sections → overrides (`ValueError` → exit 2 with message) → resolve → render → write UTF-8. Add `TmdbAuthError` to `mlib/tmdb.py` (401 → raise immediately, no retry). `if __name__ == "__main__": sys.exit(main())`.

- [ ] **Step 4: Run** the full suite `python -m unittest discover -s tests -v` → all PASS.

- [ ] **Step 5: Real run** (needs the user's TMDb key in `TMDB_API_KEY`):
  `python movie_library.py "E:\FILM"` → completes; console summary reports ~900 movies. Open `library.html` in a browser and check: sections match the genre folders, `Science Fiction\EXTRAS` absent, posters show, an IMDb link opens the right title, a folder link opens the folder listing, search and sort work. Run again → finishes in seconds with no lookups.
  Report the "not matched" list to the user; wrong/unmatched ones get fixed via `overrides.json`.

- [ ] **Step 6: Commit** `git add movie_library.py README.md tests/test_cli.py mlib && git commit -m "feat: movie library CLI"`
