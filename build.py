"""Create build/: a self-contained folder that runs the film library on any 64-bit Windows PC.

    python build.py [--film-dir "E:\\FILM" [--film-dir "F:\\MOVIES" ...]] [--out build] [--no-cache]

build/
  run.bat            double-click: update library.html and open it
  python/            official embeddable Python (same version as the one running this script)
  app/               movie_library.py + mlib/
  .env               TMDb key + FILM_DIR (copied from the project's .env)
  overrides.json     manual match fixes
  watchlist.json     movies marked "To watch" on the page
  library_cache/     posters + lookup cache (copied, so the first run is fast)
  README.html        full guide (copied from build_readme.html)
  README.txt         short plain-text version

Re-running updates python/, app/, run.bat and the read-me files, and never overwrites
.env, overrides.json, watchlist.json, library_cache/ or library.html that are already in build/.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
DOWNLOAD_CACHE = PROJECT / ".build-cache"
README_HTML = PROJECT / "build_readme.html"
EMBED_URL = "https://www.python.org/ftp/python/{v}/python-{v}-embed-amd64.zip"

RUN_BAT = r"""@echo off
setlocal
cd /d "%~dp0"
"%~dp0python\python.exe" "%~dp0app\movie_library.py" --out "%~dp0library.html" %*
if errorlevel 1 (
  echo.
  echo Something went wrong - see the message above.
  pause
  exit /b 1
)
if not defined NO_OPEN start "" "%~dp0library.html"
"""

README = """Film Library
============

The full guide is README.html in this folder (open it in your browser).

Double-click run.bat. It scans the movie folder, updates library.html and opens it
in your browser. The first run on a new library takes a few minutes; after that it
only looks up new or renamed files.

Settings live in .env (open it with Notepad):

  TMDB_API_KEY=...      your TMDb key (themoviedb.org -> Settings -> API)
  FILM_DIR=E:\\FILM      the folder to scan; for several, separate them with ;
                        e.g. FILM_DIR=E:\\FILM;F:\\MOVIES
                        Same-named folders (genres) are merged on the page.
                        An unplugged drive is skipped with a warning.

Open folder on the page opens Windows Explorer with the movie selected. The first
click asks whether to open Film Library: tick "Always allow". run.bat sets this up
for your Windows user each time it runs, so after moving or copying this folder,
run it once again.

"+ To watch" in a movie's details (or the W key) marks it to watch, through the
same link, so the first click may ask too. Marks are saved in watchlist.json.

Options (run from a terminal in this folder):

  run.bat --refresh                  look every movie up again
  run.bat "D:\\Other Movies"          scan a different folder this time
  run.bat "E:\\FILM" "F:\\MOVIES"      scan several folders this time

Fix a wrong or missing match in overrides.json, keyed by the file's path inside
the movie folder, with the TMDb id from the movie's themoviedb.org address
(themoviedb.org/movie/949-heat -> 949), or null to show the file by name only:

  {
    "Crime & Thriller/Crime & Thriller [1990's]/Heat (1995) Mann, Michael [1080p].mp4": 949
  }

TV series (episode files) get one card each on the Series shelf. To fix a series,
key its folder with "tv:" and the id from its themoviedb.org/tv/... address:

  {
    "ROUGHNECKS": "tv:1890"
  }

  run.bat --dry-run                  list what counts as movies and as series

Everything needed is in this folder (it includes its own Python), so it can be
copied to another Windows PC. The .env file holds your TMDb key: don't share the
folder with other people unless you remove it.
"""


def log(msg: str) -> None:
    print(msg, flush=True)


def python_version() -> str:
    return "%d.%d.%d" % sys.version_info[:3]


def fetch_embeddable(version: str) -> Path:
    DOWNLOAD_CACHE.mkdir(exist_ok=True)
    target = DOWNLOAD_CACHE / f"python-{version}-embed-amd64.zip"
    if target.exists() and zipfile.is_zipfile(target):
        log(f"Using cached {target.name}")
        return target
    url = EMBED_URL.format(v=version)
    log(f"Downloading {url}")
    tmp = target.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=120) as resp, open(tmp, "wb") as fh:
        shutil.copyfileobj(resp, fh)
    if not zipfile.is_zipfile(tmp):
        tmp.unlink()
        raise SystemExit(f"error: {url} did not return a zip file")
    tmp.replace(target)
    return target


def install_python(zip_path: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(dest)
    # The embeddable Python ignores the script's folder on sys.path; point it at app/.
    pth_files = list(dest.glob("python*._pth"))
    if len(pth_files) != 1:
        raise SystemExit(f"error: expected one ._pth file in {dest}, found {len(pth_files)}")
    pth = pth_files[0]
    lines = pth.read_text(encoding="utf-8").splitlines()
    if r"..\app" not in lines:
        lines.insert(2, r"..\app")
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")


def install_app(dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "mlib").mkdir(parents=True)
    shutil.copy2(PROJECT / "movie_library.py", dest / "movie_library.py")
    for src in sorted((PROJECT / "mlib").glob("*.py")):
        shutil.copy2(src, dest / "mlib" / src.name)


def copy_if_missing(src: Path, dest: Path) -> bool:
    if dest.exists() or not src.exists():
        return False
    if src.is_dir():
        shutil.copytree(src, dest)
    else:
        shutil.copy2(src, dest)
    return True


def write_env(dest: Path, film_dir: str) -> None:
    if dest.exists():
        return
    src = PROJECT / ".env"
    text = src.read_text(encoding="utf-8-sig") if src.exists() else "TMDB_API_KEY=\n"
    if "film_dir" not in text.lower():
        text = text.rstrip("\n") + f"\nFILM_DIR={film_dir}\n"
    dest.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--film-dir", action="append",
                    help="folder to scan, written to build/.env as FILM_DIR if it has none; "
                         r"repeat for several folders (default: E:\FILM)")
    ap.add_argument("--out", default=str(PROJECT / "build"), help="output folder (default: build)")
    ap.add_argument("--python-version", default=python_version(), help="embeddable Python version")
    ap.add_argument("--no-cache", action="store_true", help="don't copy library_cache/ (posters)")
    args = ap.parse_args(argv)

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    install_python(fetch_embeddable(args.python_version), out / "python")
    log(f"Python {args.python_version} -> {out / 'python'}")
    install_app(out / "app")
    log(f"App -> {out / 'app'}")
    (out / "run.bat").write_text(RUN_BAT.replace("\n", "\r\n"), encoding="ascii", newline="")
    (out / "README.txt").write_text(README, encoding="utf-8")
    shutil.copy2(README_HTML, out / "README.html")

    write_env(out / ".env", ";".join(args.film_dir or [r"E:\FILM"]))
    if copy_if_missing(PROJECT / "overrides.json", out / "overrides.json"):
        log("Copied overrides.json")
    if copy_if_missing(PROJECT / "watchlist.json", out / "watchlist.json"):
        log("Copied watchlist.json")
    if not args.no_cache and copy_if_missing(PROJECT / "library_cache", out / "library_cache"):
        log("Copied library_cache/ (posters and lookups)")
    if copy_if_missing(PROJECT / "library.html", out / "library.html"):
        log("Copied library.html")

    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    log(f"Done: {out} ({size / 1e6:.0f} MB). Double-click run.bat to use it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
