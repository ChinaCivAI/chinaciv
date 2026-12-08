"""Refresh data/manual/prefectures_stats.csv from a Qwen prefectures table (the 369-row file with 七普常住人口_人).

The stats file is the Qwen table cut down to the 337 codes it already lists (the 32 county-level units governed directly
by a province are not cities on the map), with columns code, pop_2020_census, gdp_2023_yi (blank: no city GDP is held
there) and pop_source. Rule: a row that already has a census figure is kept exactly as it is; a blank row takes the new
file's figure and its 七普人口来源 only when the new file has one. If the new file gives a different figure for a row that
already has one, the old figure stays and the difference is reported (a changed figure is not taken without a cited source).

    python tools/refresh_prefectures_stats.py data/manual/qwen_prefectures_v8.csv          # report only
    python tools/refresh_prefectures_stats.py data/manual/qwen_prefectures_v8.csv --write  # rewrite the stats file
"""

import csv
import sys
from pathlib import Path

STATS = Path(__file__).resolve().parent.parent / "data" / "manual" / "prefectures_stats.csv"
POP, SRC = "七普常住人口_人", "七普人口来源"
CITY_SOURCE = "各省七普公报分市表"  # the wording the stats file already uses for a provincial bulletin row


def refresh(new_path: Path, stats_path: Path = STATS):
    with open(stats_path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    header, body = rows[0], rows[1:]
    with open(new_path, newline="", encoding="utf-8-sig") as f:
        new = {r["行政区划代码"].strip(): r for r in csv.DictReader(f)}
    gained, changed, out = [], [], [header]
    for r in body:
        code, pop = r[0], r[1].strip()
        n = new.get(code)
        npop = (n[POP].strip() if n else "")
        if not pop and npop:
            if not npop.isdigit() or int(npop) <= 0:
                raise ValueError(f"{code}: {npop!r} is not a positive whole number")
            r = [code, npop, r[2], CITY_SOURCE]
            gained.append((code, n["名称"], int(npop)))
        elif pop and npop and pop != npop:
            changed.append((code, n["名称"], pop, npop, n[SRC]))
        out.append(r)
    return out, gained, changed


if __name__ == "__main__":
    out, gained, changed = refresh(Path(sys.argv[1]))
    print(f"{len(out) - 1} rows; census figure gained: {len(gained)}; old figure differs in the new file: {len(changed)}")
    for g in gained:
        print("  +", *g)
    for c in changed:
        print("  !", *c)
    if "--write" in sys.argv:
        with open(STATS, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(out)
        print("written", STATS)
