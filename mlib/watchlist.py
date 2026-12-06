"""The to-watch marks, kept on disk next to library.html.

`watchlist.json` (a sorted list of keys: an IMDb id, or the file path for movies TMDb
couldn't identify) is the record you can read or edit. The page can't read JSON from
disk, so a copy is also written as `library_cache/watchlist.js`, which the page loads.
The page changes marks through `filmlib:watch/add/<key>` and `filmlib:watch/remove/<key>`
links (see mlib.opener).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

FILE = "watchlist.json"
SCRIPT = Path("library_cache") / "watchlist.js"
MAX_KEY = 1000
_LOCK = "watchlist.lock"
_STALE = 10.0  # seconds after which a leftover lock file is ignored


def load(home: Path) -> list[str]:
    """The marked keys in `home/watchlist.json`; [] if it's missing or unreadable."""
    try:
        raw = json.loads((Path(home) / FILE).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    if not isinstance(raw, list):
        return []
    return sorted({k for k in raw if isinstance(k, str) and valid_key(k)})


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_script(home: Path, keys: list[str]) -> None:
    """Write the copy the page loads."""
    data = json.dumps(sorted(keys), ensure_ascii=True).replace("</", "<\\/")
    _write(Path(home) / SCRIPT, f"window.FILMLIB_WATCH={data};\n")


def save(home: Path, keys: list[str]) -> None:
    keys = sorted(set(keys))
    _write(Path(home) / FILE, json.dumps(keys, ensure_ascii=False, indent=1) + "\n")
    write_script(home, keys)


def valid_key(key: str) -> bool:
    return 0 < len(key) <= MAX_KEY and key.strip() == key and not any(ord(c) < 32 for c in key)


class _Lock:
    """Several links clicked quickly run as separate processes; take turns on the file."""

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


def change(home: Path, op: str, key: str) -> list[str]:
    """Add or remove one key and save. Returns the new list."""
    if op not in ("add", "remove"):
        raise ValueError(f"unknown watch-list action: {op!r}")
    if not valid_key(key):
        raise ValueError("invalid watch-list key")
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    with _Lock(home):
        keys = set(load(home))
        if op == "add":
            keys.add(key)
        else:
            keys.discard(key)
        save(home, sorted(keys))
    return sorted(keys)
