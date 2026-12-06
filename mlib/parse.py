"""Turn a movie file name into TMDb search candidates."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedName:
    titles: list[str]  # search candidates, best first; never empty
    year: int | None


GENERIC_STEMS = {"movie", "film", "video"}
YEAR_PAREN = re.compile(r"[(\[{]((?:19|20)\d\d)[)\]}]")
YEAR_TOKEN = re.compile(r"\b((?:19|20)\d\d)\b")
QUALITY_TOKEN = re.compile(r"(?i)\b(\d{3,4}p|bluray|brrip|bdrip|web-?dl|webrip|hdtv|dvdrip|x26[45]|h\.?26[45])\b")
SQUARE = re.compile(r"\[([^\]]*)\]")
CURLY = re.compile(r"\{[^}]*\}")
PAREN = re.compile(r"\([^)]*\)")
TAG = re.compile(r"(?i)remake|remaster|^anth\.?$|silent|\bcut\b|edition|\b\d{3,4}p\b|extended|direct-to|"
                 r"composite|unrated|uncut|dubbed|subbed|restored")
AKA = re.compile(r"(?i)(?:^|\s)a\.?k\.?a\.?(?=\s)")
SUBTITLE_SPLIT = re.compile(r"\s*(?:—|--)\s*")
TRAILING_ARTICLE = re.compile(r"(?i)^(.*),\s*(the|a|an)$")
ARTICLES = {"the", "a", "an"}


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" ,.-")


def _fix_article(title: str) -> str:
    m = TRAILING_ARTICLE.match(title)
    if not m:
        return title
    art = m.group(2)
    return f"{art[0].upper()}{art[1:].lower()} {m.group(1).strip()}"


def _normalise(title: str) -> tuple[str, str | None]:
    """Return (normalised title, first segment if there was a subtitle)."""
    parts = [p for p in SUBTITLE_SPLIT.split(title) if p]
    if not parts:
        return title, None
    parts[0] = _fix_article(parts[0])
    if len(parts) == 1:
        return parts[0], None
    return ": ".join(parts), parts[0]


def _dedupe(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.append(item)
    return seen


def _parse_scene(stem: str) -> ParsedName:
    text = re.sub(r"[._]", " ", stem)
    year = None
    # Last year-like token with a title before it: "Blade.Runner.2049.2017" -> 2017, "1917.2019" -> 2019.
    m = next((t for t in reversed(list(YEAR_TOKEN.finditer(text))) if text[: t.start()].strip()), None)
    if m:
        year = int(m.group(1))
        text = text[: m.start()]
    else:
        q = QUALITY_TOKEN.search(text)
        if q:
            text = text[: q.start()]
    text = PAREN.sub(" ", SQUARE.sub(" ", text))
    return ParsedName([_squash(text) or stem], year)


def parse_filename(stem: str, folder_name: str) -> ParsedName:
    stem = stem.strip()
    if stem.lower() in GENERIC_STEMS or not stem:
        if folder_name and folder_name.lower() not in GENERIC_STEMS:
            return parse_filename(folder_name, "")
        return ParsedName([stem or "Unknown"], None)

    m = YEAR_PAREN.search(stem)
    if not m and ("." in stem or "_" in stem) and (" " not in stem or YEAR_TOKEN.search(stem)):
        return _parse_scene(stem)

    if m:
        year: int | None = int(m.group(1))
        before, after = stem[: m.start()], stem[m.end():]
    else:
        year, before, after = None, stem, ""
    after = after.lstrip(" ,")

    alts: list[str] = []
    for content in SQUARE.findall(before):
        if AKA.search(" " + content):
            alts += [_squash(p) for p in AKA.split(" " + content)]
        elif not TAG.search(content.strip()):
            alts.append(_squash(content))
    before_clean = _squash(CURLY.sub(" ", SQUARE.sub(" ", before)))
    after_clean = _squash(CURLY.sub(" ", SQUARE.sub(" ", after)))

    fallbacks: list[str] = []
    primary = before_clean
    halves = re.fullmatch(r"([^,]+), ([^,]+)", before_clean)
    if (halves and halves.group(2).strip().lower() not in ARTICLES
            and after_clean and "," not in after_clean):
        primary = after_clean
        fallbacks.append(before_clean)

    if not primary:
        if folder_name:
            return parse_filename(folder_name, "")
        primary = stem

    primary, *aka_parts = [_squash(p) for p in AKA.split(primary)]
    alts = [a for a in aka_parts if a] + alts
    primary, first_segment = _normalise(primary)
    if first_segment:
        fallbacks.insert(0, first_segment)
    return ParsedName(_dedupe([primary, *alts, *fallbacks]), year)
