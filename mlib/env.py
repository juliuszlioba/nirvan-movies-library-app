"""Minimal .env support (no third-party dotenv package)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

KEY_NAMES = ("TMDB_API_KEY", "TMDB_KEY", "TMDB_TOKEN")


def read_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines; ignores blanks, comments and an optional `export ` prefix."""
    values: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        if name:
            values[name] = value
    return values


ROOT_NAMES = ("FILM_DIR",)


def find_value(environ: Mapping[str, str], env_files: list[Path], names: tuple[str, ...]) -> str:
    """First non-empty value for any of `names` (any letter case): environment, then .env files."""
    sources = [dict(environ)] + [read_env_file(p) for p in env_files]
    for values in sources:
        upper = {k.upper(): v for k, v in values.items()}
        for name in names:
            if upper.get(name, "").strip():
                return upper[name].strip()
    return ""


def find_api_key(environ: Mapping[str, str], env_files: list[Path]) -> str:
    """API key from the environment first, then the first .env file that has one.

    Accepts TMDB_API_KEY, TMDB_KEY or TMDB_TOKEN in any letter case (e.g. `TMDB_key`).
    """
    return find_value(environ, env_files, KEY_NAMES)


def default_env_files() -> list[Path]:
    """.env in the current folder, then next to movie_library.py."""
    here = Path(__file__).resolve().parent.parent / ".env"
    cwd = Path.cwd() / ".env"
    return [cwd] if cwd.resolve() == here else [cwd, here]
