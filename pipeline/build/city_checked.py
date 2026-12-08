"""最近核对: the date a city's current economy figures were wired after a re-read, from data/manual/city_checked.csv.

The CSV (code, checked_on, batch) is written by hand or by `tools/city_checked.py add`, only from evidence of when a
batch was re-read and wired (HANDOFF.md, data/changelog.csv, audit/<date>/). `batch` is the name of the city-economy file
that supplied the city's newest record. A row counts only while that is still true: if a later file replaces the city's
newest record, the old date no longer describes what the page shows, so it is dropped (`effective`) until someone re-checks
and adds a row for the new batch. A city with no row, or a stale one, shows no date.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from ..core.paths import DATA
from . import city_economy as ce

REQUIRES: list[str] = []
PRODUCES: list[str] = []

CHECKED = DATA / "manual" / "city_checked.csv"
HEADER = ["code", "checked_on", "batch"]
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def read(path: Path = CHECKED) -> dict[str, tuple[str, str]]:
    """{code: (checked_on, batch)}; `#` lines are comments. A bad date, a bad code or a code twice raises ValueError."""
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        lines = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
    out: dict[str, tuple[str, str]] = {}
    for n, r in enumerate(csv.DictReader(lines), start=1):
        code, date, batch = ((r.get(k) or "").strip() for k in HEADER)
        if not re.fullmatch(r"\d{6}", code):
            raise ValueError(f"city_checked row {n}: code {code!r} is not 6 digits")
        if not ISO.match(date):
            raise ValueError(f"city_checked row {n}: {code}: date {date!r} is not YYYY-MM-DD")
        if not batch:
            raise ValueError(f"city_checked row {n}: {code}: no batch")
        if code in out:
            raise ValueError(f"city_checked row {n}: {code} twice")
        out[code] = (date, batch)
    return out


def economy_files(latest: list[Path] | None = None) -> list[tuple[Path, bool, bool, bool]]:
    """The files read_all_records reads, in its order, with their read flags."""
    latest = ce.LATEST_FILES if latest is None else latest
    return [(ce.PATH, False, False, False), (ce.PATH2, True, False, False), (ce.PATH3, True, True, False),
            (ce.PATH4, True, True, False), (ce.PATH5, True, True, False), (ce.PATH6, True, True, False)] + \
           [(p, True, True, True) for p in latest]


def current_sources(latest: list[Path] | None = None) -> dict[str, str]:
    """{code: name of the file that supplies the city's newest economy record} (the record the page leads with)."""
    best: dict[str, tuple[int, str]] = {}
    for p, strict, verbatim, need_year in economy_files(latest):
        recs, _ = ce.read_records(p, strict, verbatim, need_year)
        for code, rec in recs:
            if code not in best or rec["year"] > best[code][0]:
                best[code] = (rec["year"], p.name)
    return {code: name for code, (_, name) in best.items()}


def effective(path: Path = CHECKED, sources: dict[str, str] | None = None) -> dict[str, str]:
    """{code: checked_on} for the rows whose batch is still the file that supplies the city's newest record."""
    rows = read(path)
    sources = current_sources() if sources is None else sources
    return {code: date for code, (date, batch) in rows.items() if sources.get(code) == batch}


def oldest(codes, checked: dict[str, str]) -> str | None:
    """The oldest date among `codes`, only when every one has a date (a page is no fresher than its stalest city)."""
    codes = list(codes)
    if not codes or any(c not in checked for c in codes):
        return None
    return min(checked[c] for c in codes)
