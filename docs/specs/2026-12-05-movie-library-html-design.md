# Movie Library HTML — Design

## Intent
A personal tool: point a script at a movie folder on a local drive and get one HTML
page that shows every movie as a card (poster, short description, IMDb link, link to
its folder). Personal use only, on this PC, local files only.

## Goals
- Recursively scan a given folder and all subfolders.
- Include **only video files**; ignore everything else.
- One card per movie: poster, short plot, year, IMDb link, link to the containing folder.
- Re-runs are fast: only new movies are looked up.
- The page works offline once generated (posters stored locally).

## Non-goals
- No hosting, network access from other devices, or phones/TVs.
- No playback inside the page, no editing the library.
- No TV-show grouping (season/episode) in v1.

## Anti-goals
- A page full of silently wrong posters with no way to fix them.
- Needing internet just to *view* the page.

## Constraints
- Windows 11, Python 3 (installed). Prefer standard library only (`urllib`, `json`,
  `pathlib`, `html`) so there is nothing to install.
- TMDb API needs a free key (user signs up once).
- Browsers cannot open Windows Explorer from a page: folder links are `file:///` URLs
  that open the browser's directory listing, from which the video can be clicked.

## Approaches considered
1. **TMDb lookup + local cache** — best matching, large posters, no daily limit; needs
   a free API key. **Chosen.**
2. OMDb lookup — returns IMDb ID + short plot directly, but 1,000 requests/day on the
   free key and weaker matching/posters.
3. Local `.nfo`/poster files only — offline, but only works if the library already has
   that metadata.

## Design
**Usage:** `python movie_library.py "E:\FILM" [--out library.html] [--refresh]`

**Scan**
- Video extensions: `.mkv .mp4 .avi .mov .wmv .m4v .mpg .mpeg .ts .m2ts .webm .flv .vob`
  (case-insensitive). Everything else ignored.
- Skip files/folders named like `sample`, `trailer`, `extras`, `featurettes` (my call).

**Title parsing:** from the file name (fall back to folder name if the file name is
generic, e.g. `movie.mkv`): take text before the year/quality tags (`1999`, `1080p`,
`BluRay`, `x264`…), replace `.`/`_` with spaces, extract the 4-digit year if present.

**Lookup (TMDb):** search `/search/movie` with title (+ year), take the top result,
then `/movie/{id}` for `imdb_id` and overview. Download the `w342` poster.
API key read from env var `TMDB_API_KEY` (or `--api-key`).

**Cache:** `library_cache/` next to the output HTML:
- `cache.json` — file path → TMDb id, title, year, overview, imdb_id, poster filename.
- `posters/` — downloaded poster images.
Already-cached files are not looked up again unless `--refresh`.

**Fixing wrong matches:** `overrides.json` (path or folder → TMDb id, or `null` to
mark "no match"). Overrides win over search.

**One file = one card.** No multi-part movies exist in the library, so no grouping.

**Categorised by folder.** Library root is `E:\FILM` (~900 movies). Layout is
genre → era, e.g. `Crime & Thriller\Crime & Thriller [1980's]\<file>`.
- One **section per first-level folder** (genre), **sub-heading per deeper folder**
  (era / collection, e.g. `Animation › Studio Ghibli`), folders keep disk order sorted
  alphabetically.
- A folder whose name contains a year (not a decade like `[1980's]`), holding exactly
  one movie and no subfolders with movies (e.g.
  `Drama & Biopics\Australia (2008)`, `Mr Lonesome (2019) [1080p] ...`) is not its own
  heading; its movie appears under the parent (root-level → "Other").
- Empty folders produce no heading.
- Top of the page: a table of contents linking to each section with movie counts;
  sections are collapsible.
- `[To-Be-Watched List]` is treated like any other section (my call).

**Excluded folders:** any folder named `EXTRAS` / `Extras` (and everything beneath it),
e.g. `Science Fiction\EXTRAS\...` (~100 bonus/deleted-scene videos).

**File naming in this library** (parser must handle):
- `Title, The (Year) Director [1080p].mp4` → title "The Title"; the trailing
  article (`, The` / `, A` / `, An`) moves to the front.
- `Title [a.k.a. Other Title] (Year) ...` → search primary title, fall back to the
  a.k.a. title(s) if no result.
- `Director, First (Year) Title [1080p]` (e.g. `Kon, Satoshi (2006) Paprika`) → when
  the part before the year looks like the folder name / "Last, First", use the part
  after the year.
- Extra tags in `[...]` or `{...}` (`[1976 Remake]`, `[Remastered]`, `{Direct-to-Video}`)
  are dropped. Em dashes / `--` in titles become `: ` for search.
- Scene-style names (`Yol.1982.(The.Road-Turkish).720p..x264-Classics`) → generic dot
  parsing as above.
- Year in `(YYYY)` is always passed to TMDb when present.
- Files sitting next to videos (`.srt`, `.txt`, `.m4a`, `.jpg`, `.sqlite`...) are ignored.

**Page:** single self-contained HTML (inline CSS/JS), poster grid, dark theme.
- Card: poster, title (year), short plot (trimmed ~200 chars), "IMDb" link
  (`https://www.imdb.com/title/<imdb_id>/`, new tab), "Open folder" link (`file:///`).
- Unmatched files still get a card with a placeholder poster and the folder link,
  flagged "not matched".
- Search box filtering by title; sort by title / year / recently added.
- Summary line: N movies, M unmatched, generated date.

## Left to the builder
Exact parsing regexes, card styling, error handling for network failures (skip and
mark unmatched, retry next run), console progress output.
