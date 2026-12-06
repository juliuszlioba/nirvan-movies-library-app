# Film Library

Turns a movie folder into one HTML page you open in your browser: a poster grid
with a short plot, an IMDb link and a link to each movie's folder, organised by
the folder structure on disk.

Built for `E:\FILM` (about 900 movies, genre → decade folders). Personal use,
local files only. Python 3.9+ standard library only, so there is nothing to install,
and `build.py` makes a portable copy that needs no Python at all.

![Film Library: poster grid with genre sidebar](docs/images/screenshot-desktop.png)

**Contents:** [Features](#features) · [Setup](#setup-once) · [Usage](#usage) ·
[Keyboard](#keyboard-shortcuts) · [Portable build](#portable-build-no-python-needed) ·
[Matching](#how-movies-are-matched) · [Fixing a match](#fixing-a-wrong-match) ·
[Folder links](#folder-links) · [Troubleshooting](#troubleshooting) ·
[Project layout](#project-layout) · [Tests](#tests)

## Features

- **Video files only.** `.mkv .mp4 .avi .mov .wmv .m4v .mpg .mpeg .ts .m2ts .webm .flv .vob`.
  Subtitles, images, text files and the like are ignored.
- **Skips extras.** Folders named `EXTRAS`, `Sample(s)`, `Trailers` or
  `Featurettes` are left out, along with files named like `sample.mkv` or `movie-trailer.mkv`.
- **Movie details from [TMDb](https://www.themoviedb.org/).** Poster, title, year,
  plot (cut to about 200 characters) and IMDb link.
- **One or several folders.** For example `E:\FILM` and `F:\MOVIES`, with
  same-named genre folders merged.
- **Grouped by folder.** One section per top-level folder (genre) and a sub-heading
  per deeper folder (decade or collection). A folder named after a single movie,
  such as `Australia (2008)`, is folded into its parent.
- **TV series.** Episodes (`S01E02`, `1x02`, `Episode 01`, or numbered files like
  `01_Asteroid_Blues.mkv`) are grouped into one card per show on a separate **Series**
  shelf, looked up once on TMDb as a TV show. Its details panel lists the episodes by
  season, each with a play link (opens it in your video player) and a **Show in folder**
  link. A show spread over several folders
  (`Season 1`, `Season 2`…, or differently named downloads) is one card. See
  [How series are recognised](#how-series-are-recognised).
- **Poster grid.** Each card shows the poster, title and year; the plot appears when
  you hover over the poster. Poster size S, M or L (remembered).
- **Left sidebar.** Search, then *All titles*, the to-watch list, *Recently added*
  (newest 50) and *Not identified*, then one entry per genre with movie counts. Clicking
  a genre shows only that genre; its decades open underneath and highlight as you scroll,
  and appear as jump buttons above the grid. The sidebar footer shows library totals
  (movies, series, episode files, not matched) and when the page was last updated. On
  narrow windows the sidebar hides behind the menu button and search moves to the top bar.
- **Shareable views.** The address keeps the current view, search, sort and open movie
  (`library.html#sec-6?q=heat&sort=year`), so Back works and a bookmark reopens the same view.
- **Browse by folders or genres.** The **Folders / Genres** switch in the sidebar
  (remembered) swaps the folder list for the movies' IMDb-style genres from TMDb (Action,
  Crime, Drama, Sci-Fi…). A movie is listed under each of its genres; movies TMDb couldn't
  identify have none. Like a folder, a genre opens into its decades (by release year, newest
  first; *Unknown year* last), shown in the sidebar, as headings in the grid and as jump
  buttons above it. Genres are kept in `library_cache/cache.json`. A cache made before
  this feature gets them on the next run: one extra TMDb call per movie, once.
- **To-watch list.** Click **+ To watch** in the details panel (or press `W`) to put any
  movie on the list; marked posters get an amber bookmark. Movies in the
  `[To-Be-Watched List]` folder are always on it; to take one off, move its file out of
  the folder. The sidebar entry shows them all together. Marks are saved in
  `watchlist.json` next to `library.html` (a list of IMDb ids, or file paths for movies
  TMDb couldn't identify), through the same `filmlib:` link as Open folder, so the first
  click may ask to open Film Library. You can edit the file by hand; the next run picks
  it up.
- **Details panel.** Click a movie for its full plot, **▶ Play** (opens the file in your
  default video player), **Open on IMDb**, **Open folder** and **Copy path**. Under the
  file path it shows the picture size and file size, e.g. `1920 × 800 (1080p) · 1.85 GB`
  (read from the file header for MKV, MP4 and AVI and kept in `library_cache/media.json`). Click its poster to see it full size. ← and → step through the
  movies, Esc closes.
- **Search and sort.** Search by title or file name (press `/` to start typing).
  Sort by title, year or newest (remembered).
- **Open folder** shows the movie in Windows Explorer, with the file selected
  (see [Folder links](#folder-links)).
- **Movies it can't identify** still appear, marked *Not identified*, showing the file
  name, with Open folder and Copy path in the details panel.
- **Works offline.** Posters are saved locally, so the page doesn't need internet
  once it's built.
- **Fast updates.** Results are cached, so a re-run only looks up new or renamed
  files and takes a second or two.

## Setup (once)

1. Create a free account at <https://www.themoviedb.org/signup>.
2. Open **Settings → API** (<https://www.themoviedb.org/settings/api>) and request
   a **Developer** key for personal use.
3. Put the **API Key** or the **API Read Access Token** (either works) in a `.env`
   file next to `movie_library.py`:

   ```
   TMDB_API_KEY=your-key-here
   ```

   `TMDB_KEY` / `TMDB_TOKEN` work too, in any letter case. `.env` is in `.gitignore`,
   so the key is never committed.

   Alternatives: set it once with `setx TMDB_API_KEY "your-key-here"` (then open a new
   terminal), or pass `--api-key`. Order of precedence: `--api-key`, then the
   environment variable, then `.env` in the current folder, then `.env` next to the
   script.

## Usage

```powershell
python movie_library.py "E:\FILM"
```

Then open `library.html`. Run the same command again after adding movies.
With `FILM_DIR=E:\FILM` in `.env` you can leave the folder out:
`python movie_library.py`.

### Several folders

```powershell
python movie_library.py "E:\FILM" "F:\MOVIES"
```

or in `.env`, separated by `;`:

```
FILM_DIR=E:\FILM;F:\MOVIES
```

- **Same-named folders are merged.** `E:\FILM\Action & Thriller` and
  `F:\MOVIES\Action & Thriller` form one section, and their decade sub-folders
  merge the same way. Each card's **Open folder** link still goes to the drive
  the file is on, and hovering a card shows its full path.
- **A missing folder is skipped** with a warning, e.g. an unplugged external
  drive. Its cached lookups are kept, so nothing is looked up again when it's back.
- Cache and override keys stay relative to each scanned folder. The same
  `Genre/file.mkv` on two drives is treated as the same movie.

| Option | Meaning |
|---|---|
| `--out PATH` | Where to write the page (default `library.html`). `library_cache\` and `overrides.json` sit next to it. |
| `--api-key KEY` | Use this key instead of the one from the environment or `.env`. |
| `--refresh` | Ignore the cache and look every movie up again. |
| `--dry-run` | Only list which files count as movies and which as series (with their seasons). No TMDb, no API key, nothing written. Applies `overrides.json`. |

Files next to `library.html`:

| File | |
|---|---|
| `library.html` | The page. Works offline once built. |
| `library_cache\` | `cache.json` (TMDb lookups), `posters\`, and `watchlist.js` (the copy of the to-watch list the page loads). Delete it to start fresh. |
| `overrides.json` | Manual match fixes (see [Fixing a wrong match](#fixing-a-wrong-match)). |
| `watchlist.json` | The to-watch list. |

The first run makes about 2,000 requests to TMDb and takes a few minutes. If the
network drops, those movies are retried on the next run, and nothing else is lost.

## Keyboard shortcuts

| Key | Action |
|---|---|
| `/` | Jump to search |
| `Esc` | Clear the search, close the details panel or the full-size poster |
| `←` `→` | Previous / next movie in the details panel |
| `W` | Add to or remove from the to-watch list (details panel open) |

## Portable build (no Python needed)

```powershell
python build.py
```

This creates `build\`, a folder that runs on any 64-bit Windows PC with nothing
installed. Copy it anywhere and double-click **`run.bat`**, which updates
`library.html` and opens it.

| In `build\` | |
|---|---|
| `run.bat` | Double-click to run. Extra arguments are passed on, e.g. `run.bat --refresh`. |
| `python\` | Official embeddable Python, the same version as the one that ran `build.py`. It is downloaded once into `.build-cache\` and reused. |
| `app\` | `movie_library.py` and `mlib\`. |
| `.env` | Copied from the project's `.env`, with `FILM_DIR` added if it has none (`--film-dir` sets it, default `E:\FILM`; repeat `--film-dir` for several folders). To change it later, edit `build\.env`. |
| `overrides.json`, `watchlist.json`, `library_cache\`, `library.html` | Copied so the first run is instant and keeps your fixes and marks. Skip the posters with `--no-cache`. |
| `README.html` | The full user guide for the build: quick start, using the page, keyboard, to-watch list, settings, run options, fixing matches, moving the folder, troubleshooting, uninstalling. Copied from `build_readme.html`; edit that file, not the copy. |
| `README.txt` | Short plain-text version, pointing to `README.html`. |

`build.py` options:

| Option | Meaning |
|---|---|
| `--film-dir PATH` | Folder to write as `FILM_DIR` into a new `build\.env`. Repeat for several. Default `E:\FILM`. |
| `--out PATH` | Output folder (default `build`). |
| `--python-version X.Y.Z` | Embeddable Python version to bundle (default: the one running `build.py`). |
| `--no-cache` | Don't copy `library_cache\` (posters). |

`run.bat` passes its arguments to `movie_library.py` (e.g. `run.bat --refresh` or
`run.bat "D:\Other Movies"`). Set `NO_OPEN=1` to update the page without opening
the browser: `set NO_OPEN=1 & run.bat`.

Re-running `build.py` updates `python\`, `app\`, `run.bat`, `README.html` and
`README.txt` only. It never overwrites `.env`, `overrides.json`, `watchlist.json`,
`library_cache\` or `library.html` that are already in `build\`. `build\` contains your TMDb key, so it is in
`.gitignore`. Don't share it without removing `.env`.

## How movies are matched

The title and year are read from the file name. The parser handles the naming
styles used on `E:\FILM`:

| File name | Searched as |
|---|---|
| `Accountant, The (2016) O'Connor, Gavin [1080p].mp4` | The Accountant, 2016 |
| `Balle perdue [a.k.a. Lost Bullet] (2020) …` | Balle perdue, then Lost Bullet |
| `Kon, Satoshi (2006) Paprika [1080p].mp4` (director first) | Paprika, 2006 |
| `Killer, The—Girl Who Deserves to Die (2022) …` | The Killer: Girl Who Deserves to Die |
| `Some.Movie.2010.1080p.BluRay.x264.mkv` | Some Movie, 2010 |

TMDb is then searched in this order, and the first hit wins:

1. Exact title released in the file's year (± 1).
2. The most similar title from that year, e.g. "Dune Part 2" → *Dune: Part Two*.
3. Exact title from any year, nearest year first. This catches typos in the year.
4. TMDb's top result from the file's year.

## How series are recognised

A file is an **episode** when its name has an episode marker (`S01E02`, `S01 E02`,
`1x02`, `Episode 01`, `Ep 01`), or when it starts with a number (`01_Asteroid_Blues`,
`1 Pluto`) in a folder holding at least three such files and its name has no year.
Everything else is a movie, so `12 Monkeys (1995)` stays a movie, and so does a movie
inside a series folder (`Aeon Flux/Movie (2005)/…`, `Escaflowne.The.Movie.mkv`).

- **Show folder:** the episode's folder, minus season folders (`Season 2 (1992)`,
  `S01`, `Series 3`, `Specials`, `Disc 1`). Its name, cleaned of tags, years and
  quality notes, is the TMDb search (`Cowboy Bebop (1998) 720p (BrRip) …` → Cowboy
  Bebop, 1998).
- A numbered folder inside a show folder belongs to that show
  (`ROUGHNECKS/7 Trackers/clipshows`). Other files in it are listed as extras.
- Episodes lying loose next to other things (`Twilight.of.the.Gods.S01E01.mkv` in a
  genre folder) are grouped by the show name in the file name.
- Folders with the same show name are one show (`Love, Death & Robots - Season 1`,
  `Love.Death.and.Robots.S03…`), and so are folders TMDb matches to the same show.
- Episode titles in the details panel come from the file names.

Check with `python movie_library.py "E:\ANIMATION" --dry-run` before building.

## Fixing a wrong match

Find the right film on themoviedb.org. The number in its address is the TMDb ID
(`themoviedb.org/movie/949-heat` → `949`). Add it to `overrides.json` next to
`library.html`:

```json
{
  "Crime & Thriller/Crime & Thriller [1990's]/Heat (1995) Mann, Michael [1080p].mp4": 949,
  "Martial Arts/Musashi Miyamoto (1954)": 12345,
  "Science Fiction/Some Fan Edit.mkv": null
}
```

- Keys are paths relative to the scanned folder, with `/` or `\\`.
- A folder key applies to every file in it. A file key takes priority over a folder key.
- `null` shows the file (or series) by name only and never searches for it.
- **Series:** use `"tv:<id>"` with the id from `themoviedb.org/tv/1890-…`, keyed by the
  show's folder: `"ROUGHNECKS": "tv:1890"`. This also makes *everything* in that folder
  one series, which helps when files aren't recognised as episodes. For episodes lying
  loose in a folder the key is `"<folder>::<show name>"` as printed by `--dry-run`.
- `"movie:<id>"` (or a plain number) on a file makes it a movie even if its name looks
  like an episode.
- Re-run the script, and only the changed entries are fetched again.

You can also rename a file with a typo in its name (e.g. `Donnie Brascoe` →
`Donnie Brasco`) and re-run.

## Folder links

**Open folder** opens Windows Explorer with the movie file selected. Browsers can't
start programs from a web page, so the links use a custom `filmlib:` address that
Windows passes to `movie_library.py --open`, run with `pythonw` so no console window
appears. Each run of `movie_library.py` (or `run.bat`) registers `filmlib:` for your
Windows user under `HKEY_CURRENT_USER\Software\Classes\filmlib`. No admin rights are
needed. Because of this, the links keep working if you move or copy the folder, once
you've run it again.

The first click asks something like *"Open Film Library?"*. Tick *Always allow* and
click Open. If the movie file has been renamed or moved since the page was built,
the nearest folder that still exists opens instead. The links only ever open
Explorer. They never play or run a file.

To remove the registration: `reg delete HKCU\Software\Classes\filmlib /f`.

## Troubleshooting

| Message / symptom | Fix |
|---|---|
| `error: no TMDb API key` | Put `TMDB_API_KEY=...` in `.env` (see [Setup](#setup-once)). |
| `TMDb rejected the API key` | The key is wrong or revoked. Copy it again from <https://www.themoviedb.org/settings/api>. |
| `error: folder not found` | The drive is unplugged or the path in `FILM_DIR` / the argument is wrong. |
| `warning: TMDb unreachable` | No internet. The page is built from cached data; new movies are looked up next run. |
| `error: ...overrides.json: invalid JSON` | A single `\` in a key must be written `\\` or `/`. |
| Open folder / + To watch does nothing | Run the script (or `run.bat`) again so `filmlib:` is registered, then reload the page. If the browser prompt was cancelled, click again and choose Open. |
| `couldn't register filmlib: links` | Windows refused the registry write under `HKCU\Software\Classes`. The page still works, just without Open folder and to-watch marks. |
| Wrong poster or plot | See [Fixing a wrong match](#fixing-a-wrong-match). |

## Project layout

```
movie_library.py     command-line entry point
build.py             creates the portable build\ folder
mlib/
  parse.py           file name -> title candidates + year
  scan.py            find video files, group them into sections
  series.py          tell episodes from movies, group them into shows
  tmdb.py            TMDb client and match logic
  library.py         cache, overrides, poster downloads
  env.py             reads the TMDb key from .env
  opener.py          filmlib: links (open Explorer, change the to-watch list)
  watchlist.py       watchlist.json read/write
  render.py          the HTML page (styles and script inline)
build_readme.html    user guide copied into build\README.html
tests/               unit tests (run offline against a fake TMDb)
docs/                design and implementation plan
overrides.json       manual match fixes
watchlist.json       to-watch marks            (created on first mark)
library.html         generated page            (not in git)
library_cache/       cache.json + posters/     (not in git)
.env                 your TMDb key + FILM_DIR  (not in git)
build/               portable build            (not in git)
```

## Tests

```powershell
python -m unittest discover -s tests -t . -v
```
