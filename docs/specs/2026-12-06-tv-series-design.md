# TV Series — Design

## Intent
Folders like `E:\ANIMATION` mix movies with TV series (whole seasons, one file per
episode). Today every episode becomes its own movie card and its own TMDb *movie*
search (~300 mostly wrong lookups for that drive). Series should instead appear as
**one card per show**, looked up once on TMDb as a TV show, with its episodes listed
inside.

## Goals
- Tell episodes from movies automatically, including in mixed folders
  (a show folder holding its movie, a collection of numbered movies).
- One card, one TMDb lookup, one poster per show, however many files/folders it spans.
- All shows on **their own "Series" shelf**, separate from the movie sections.
- Episodes grouped by season inside the show's drawer, each with an open link.
- Existing movie drives (`E:\FILM`, `E:\DOCUMENTARY`) keep working unchanged, except
  genuine series (the 24-part lecture course in `E:\DOCUMENTARY`) become shows.

## Non-goals
- **No watched / progress tracking** per episode (decided 2026-12-06).
- No per-episode TMDb data (stills, plots) in v1; episode titles come from file names.
- No renaming or reorganising files on disk.

## Anti-goals
- A movie silently swallowed into a show (or a show split into dozens of movie cards)
  with no way to fix it → overrides can force either.
- TMDb movie and TV ids colliding (movie 1399 ≠ TV 1399) and overwriting posters,
  cache entries or watchlist keys.

## Design

### 1. Episode or movie (`mlib/series.py`, done)
A file is an **episode** when its name has an explicit marker:
`S01E02` / `S01 E02` / `1x02` / `Episode 01` / `Ep 01`, **or** it starts with a number
(`01_Asteroid_Blues`, `1 Pluto`, `1-Building Blocks`) in a folder with ≥3 such files
and the name contains no year (so `12 Monkeys (1995)` and the numbered Superman shorts
`01. … (1941 - 480p)` stay movies). Everything else is a movie.

### 2. Grouping into shows (done)
- **Show folder** = the episode's folder with trailing season folders removed
  (`Season 2 (1992)`, `S01`, `Series 3`, `Specials`, `Disc 1`).
- A show folder inside another show folder joins the outer show
  (`ROUGHNECKS/7 Trackers (and clipshows)/clipshows`).
- Episodes whose file-name prefix names a different show than the folder (or that sit
  in the scan root) are **loose**: grouped by that prefix, key `<folder>::<name>`
  (`Twilight.of.the.Gods.S01E01.mkv`).
- Shows with the same normalised name merge (`Love, Death & Robots` / `Love Death and
  Robots` / `Love.Death.and.Robots` → one show, seasons 1–3). After the TMDb lookup,
  shows with the same TV id merge too.
- Non-episode files inside a show folder: a film if the name or its folder below the
  show says `movie`/`film` (`Movie (2005)/…`, `Escaflowne.The.Movie`), otherwise an
  extra of the show (`Trackers.mkv`).
- Episode groups in the drawer: `Season N`, then `Specials` (season 0), then
  `Episodes` (no season) and subfolder groups. When two copies of a show are merged,
  unnumbered groups are labelled by source (`The Vision of Escaflowne [bonkai77]`).

`python movie_library.py "E:\ANIMATION" --dry-run` prints this classification
without TMDb or writing anything.

### 3. TMDb
- `TmdbClient.search_tv(query, year)` → `/search/tv` (`first_air_date_year`),
  `tv_details(id)` → `/tv/{id}?append_to_response=external_ids` (name, first air
  year, overview, poster, `imdb_id` from `external_ids`, `number_of_seasons`,
  per-season `episode_count`).
- Lookup reuses the movie matcher (title similarity + year); search with the year
  first, then without (a season folder's year is not the first-air year).
- `MovieInfo` gains `kind: "movie" | "tv"` (default `"movie"`); TV adds
  `seasons: int | None`, `episode_total: int | None`.

### 4. Cache, keys, posters
- Show cache entries keyed `tv::<show key>` in the same `cache.json`, so pruning works
  as for files. Adding an episode costs no lookup.
- Every id that leaves the cache is kind-qualified: posters `posters/tv-<id>.jpg`
  (movies keep `<id>.jpg` so existing posters stay valid), watchlist keys `tv:<id>`.

### 5. Overrides
`overrides.json` keeps `path → int` (movie) and `null`. New string values:
`"tv:<id>"` and `"movie:<id>"`. A folder override `tv:<id>` also **forces that folder
to be a show** (all videos below are its episodes, unless a deeper override says
otherwise); a file/folder override with a movie id forces movies.

### 6. Page
- A **Series** shelf after the movie sections (TOC entry + count).
- Show card: poster, title (first-air year), badge `Series · 3 seasons · 35 files`.
- Drawer: plot, IMDb link, open-folder link (show folder; first one if merged), then
  episode groups, each row `S01E02 · title from file name` with the file's open link.
- Search matches show names; "recently added" uses the newest episode's mtime.
- Watchlist: per show (`tv:<id>`), never per episode.
- Summary line: `N movies, M shows (K episodes), U unmatched`.

## Left to the builder
Exact drawer styling, episode-title extraction from file names, console wording.
