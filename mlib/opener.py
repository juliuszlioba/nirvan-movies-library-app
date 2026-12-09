"""`filmlib:` links that open a movie's folder in Windows Explorer.

Browsers won't launch programs from a web page, but they do hand custom URL schemes
to whatever Windows has registered for them. `register()` points `filmlib:` (per user,
no admin needed) at `pythonw movie_library.py --out library.html --open "%1"`, which
calls `open_url()`.

Four kinds of link:
  filmlib:<quoted path>                    show the file in Explorer
  filmlib:play/<quoted path>               open a video file in the default player (video files only)
  filmlib:watch/add/<quoted key>           put a movie on the to-watch list (or watch/remove/...)
  filmlib:match/<kind>/<val>/<quoted key>  save a TMDb match override (or none/reset)
A path link never contains a literal "/" (it's quoted), so they can't be confused.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote

from mlib import overrides, watchlist
from mlib.env import default_env_files, find_api_key
from mlib.scan import VIDEO_EXTS
from mlib.tmdb import TmdbClient

SCHEME = "filmlib"
_KEY = rf"Software\Classes\{SCHEME}"


def link(path: Path) -> str:
    """The `filmlib:` URL that shows `path` (a video file) selected in Explorer."""
    return f"{SCHEME}:{quote(str(path), safe='')}"


def watch_link(op: str, key: str) -> str:
    """The `filmlib:` URL that adds `key` to the to-watch list, or removes it."""
    return f"{SCHEME}:watch/{op}/{quote(key, safe='')}"


def play_link(path: Path) -> str:
    """The `filmlib:` URL that opens `path` (a video file) in the default player."""
    return f"{SCHEME}:play/{quote(str(path), safe='')}"


def match_link(kind: str, value: int | str, key: str) -> str:
    """The `filmlib:` URL that saves a TMDb match override (id, 'none', or 'reset')."""
    return f"{SCHEME}:match/{kind}/{value}/{quote(key, safe='')}"


def _body(url: str) -> str:
    prefix = SCHEME + ":"
    if not url.lower().startswith(prefix):
        raise ValueError(f"not a {SCHEME}: link: {url!r}")
    # Some browsers add slashes after the scheme or at the end.
    return url[len(prefix):].strip("/").strip()


def parse_watch(url: str) -> tuple[str, str] | None:
    """("add" | "remove", key) for a to-watch link, None for any other `filmlib:` link."""
    parts = _body(url).split("/")
    if parts[0].lower() != "watch":
        return None
    if len(parts) != 3 or parts[1] not in ("add", "remove"):
        raise ValueError(f"bad to-watch link: {url!r}")
    return parts[1], unquote(parts[2])


def parse_play(url: str) -> Path | None:
    """The video path inside a play link, None for any other `filmlib:` link."""
    parts = _body(url).split("/")
    if parts[0].lower() != "play":
        return None
    if len(parts) != 2 or not unquote(parts[1]).strip():
        raise ValueError(f"bad play link: {url!r}")
    return Path(unquote(parts[1]).strip())


def parse_match(url: str) -> tuple[str, int | str, str] | None:
    """(kind, tmdb_id | 'none' | 'reset', key) for a match link, None for any other `filmlib:` link."""
    parts = _body(url).split("/")
    if parts[0].lower() != "match":
        return None
    if len(parts) != 4:
        raise ValueError(f"bad match link: {url!r}")
    kind = parts[1].lower()
    if kind not in ("movie", "tv"):
        raise ValueError(f"bad match link: {url!r}")
    raw = parts[2].lower()
    if raw in ("none", "reset"):
        val: int | str = raw
    elif raw.isdigit() and int(raw) > 0:
        val = int(raw)
    else:
        raise ValueError(f"bad match link: {url!r}")
    key = unquote(parts[3]).strip()
    if not overrides.valid_key(key):
        raise ValueError(f"bad match link: {url!r}")
    return kind, val, key


def playable(path: Path) -> bool:
    """Only local video files: a play link must never be able to start a program."""
    return (path.suffix.lower() in VIDEO_EXTS and not str(path).startswith(("\\\\", "//"))
            and path.is_file())


def parse(url: str) -> Path:
    """The path inside a `filmlib:` URL. Raises ValueError for anything else."""
    text = unquote(_body(url)).strip()
    if not text:
        raise ValueError(f"empty {SCHEME}: link")
    return Path(text)


def explorer_command(target: Path) -> str | None:
    """The Explorer command line for `target`: the file selected, else the nearest existing folder."""
    if target.is_file():
        # explorer.exe parses /select itself and needs this exact quoting; paths can't contain ".
        return f'explorer.exe /select,"{target}"'
    for folder in (target, *target.parents):
        if folder.is_dir():
            return f'explorer.exe "{folder}"'
    return None


def open_url(url: str, home: Path | None = None, client: TmdbClient | None = None) -> int:
    """Show the linked file in Explorer, play a linked video file, change the
    to-watch list, or save a TMDb match override in `home` (the folder holding library.html)."""
    video = parse_play(url)
    if video is not None:
        if not playable(video):
            return 1
        os.startfile(video)  # the player registered for the extension
        return 0
    watch = parse_watch(url)
    if watch is not None:
        if home is None:
            raise ValueError("no library folder for the to-watch list")
        watchlist.change(home, *watch)
        return 0
    match = parse_match(url)
    if match is not None:
        if home is None:
            raise ValueError("no library folder for match overrides")
        if client is None and isinstance(match[1], int):
            api_key = find_api_key(os.environ, [Path(home) / ".env", *default_env_files()])
            if api_key.strip():
                client = TmdbClient(api_key)
        overrides.apply_match(home, *match, client=client)
        return 0
    command = explorer_command(parse(url))
    if command is None:
        return 1
    subprocess.Popen(command)  # explorer.exe exits with 1 even on success, so don't wait or check
    return 0


def handler_command(script: Path, out: Path | None = None, python: Path | None = None) -> str:
    """Command line Windows runs for a `filmlib:` link: windowless Python if there is one.
    `out` is the library page, so to-watch changes land next to it."""
    python = python or Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")
    if pythonw.exists():
        python = pythonw
    where = f' --out "{out}"' if out else ""
    return f'"{python}" "{script}"{where} --open "%1"'


def register(command: str) -> bool:
    """Register `filmlib:` for the current user. Returns False where that isn't possible."""
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _KEY) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "URL:Film Library")
            winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _KEY + r"\shell\open\command") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command)
    except OSError:
        return False
    return True
