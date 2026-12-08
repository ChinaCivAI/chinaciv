"""Add 最近核对 rows to data/manual/city_checked.csv after a wiring (run from civ/).

  uv run python tools/city_checked.py add web_city_latest_k7_2025.csv --date 2026-12-07 [--evidence "HANDOFF.md, 7 Dec: blind re-read"]
  uv run python tools/city_checked.py report

`add` writes one row (code, date, file name) for every city whose NEWEST economy record comes from that file and that has
no row for this batch yet. Run it only after the file's cells were re-read against the saved originals and wired; the date
is the day that happened. A city whose newest record later moves to another file loses its date until you add that batch.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.build import city_checked as cc  # noqa: E402


def add(batch: str, date: str, evidence: str = "") -> int:
    if not cc.ISO.match(date):
        raise SystemExit(f"--date {date!r} is not YYYY-MM-DD")
    codes = sorted(c for c, f in cc.current_sources().items() if f == batch)
    if not codes:
        raise SystemExit(f"no city's newest economy record comes from {batch!r}")
    cc.read()  # refuses a bad file before anything is written
    keep = []  # the file as it is, minus any older row of these cities (a re-check replaces the old date)
    for line in cc.CHECKED.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("#") or not line.strip() or line.split(",")[0] not in codes:
            keep.append(line)
    if evidence:
        keep.append(f"# {batch}: {evidence}")
    keep += [f"{c},{date},{batch}" for c in codes]
    cc.CHECKED.write_text("\n".join(keep) + "\n", encoding="utf-8")
    return len(codes)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("batch")
    a.add_argument("--date", required=True)
    a.add_argument("--evidence", default="")
    sub.add_parser("report")
    args = ap.parse_args(argv)
    if args.cmd == "report":
        src, rows = cc.current_sources(), cc.read()
        eff = cc.effective(sources=src)
        print(f"{len(src)} cities with economy figures; {len(rows)} rows; {len(eff)} dated and current; "
              f"{len(src) - len(eff)} without a current date")
        return 0
    n = add(args.batch, args.date, args.evidence)
    print(f"{n} rows added for {args.batch}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
