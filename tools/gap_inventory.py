"""Count what each mainland city is missing and write audit/gaps.json. No model, no network.

Reads civ/web/data/c/<code>.json (one file per city; 337 mainland ones, Hong Kong, Macao and Taiwan are left out).
A "row for year Y" means the city's headline economy year is Y, or its GDP history series prints a value for Y.
usage: python tools/gap_inventory.py [--data DIR] [--out FILE]
"""
import argparse
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "civ" / "web" / "data" / "c"
DEFAULT_OUT = ROOT / "audit" / "gaps.json"
NOT_MAINLAND = ("71", "81", "82")

# field key -> (label, 8 Dec inventory "missing" count it should roughly reproduce, or None)
FIELDS = {
    "row_2025": ("2025 GDP row", 64),
    "row_2024": ("2024 GDP row", 110),
    "row_2023": ("2023 GDP base", 15),
    "gdp_per_capita": ("Per-capita GDP", 106),
    "budget_revenue": ("Budget revenue", 46),
    "retail": ("Retail sales", 54),
    "income_urban": ("Urban income", 28),
    "income_all": ("All-resident income", 119),
    "sector_split": ("Sector split", 17),
    "census_people": ("Census people profile", 191),
    "gdp_history_5y": ("GDP history 5+ yrs", 140),
    "pop_history": ("Population history 3+ yrs", 181),
}


def _gdp_years(c):
    """Years printed in the GDP history series (list-shaped history only)."""
    h = c.get("history")
    if not isinstance(h, dict) or not isinstance(h.get("indicators"), list):
        return set()
    for ind in h["indicators"]:
        if ind.get("key") == "地区生产总值":
            return {s.get("year") for s in ind.get("series", []) if s.get("value") not in (None, "")}
    return set()


def _pop_years(c):
    h = c.get("history")
    if not isinstance(h, dict) or not isinstance(h.get("indicators"), list):
        return set()
    for ind in h["indicators"]:
        if ind.get("key") == "年末常住人口":
            return {s.get("year") for s in ind.get("series", []) if s.get("value") not in (None, "")}
    return set()


def missing_fields(c):
    ce = c.get("city_economy") or {}
    gy = _gdp_years(c)
    has_gdp = ce.get("gdp_yi") is not None
    lead = ce.get("year") if has_gdp else None

    def row(y):
        return lead == y or y in gy

    miss = []
    for y in (2025, 2024, 2023):
        if not row(y):
            miss.append(f"row_{y}")
    if ce.get("gdp_per_capita_yuan") is None:
        miss.append("gdp_per_capita")
    if ce.get("budget_revenue_yi") is None:
        miss.append("budget_revenue")
    if ce.get("retail_yi") is None:
        miss.append("retail")
    if ce.get("income_urban_yuan") is None:
        miss.append("income_urban")
    if ce.get("income_all_yuan") is None:
        miss.append("income_all")
    if any(ce.get(k) is None for k in ("primary_yi", "secondary_yi", "tertiary_yi")):
        miss.append("sector_split")
    if not c.get("census_people"):
        miss.append("census_people")
    if len(gy) < 5:
        miss.append("gdp_history_5y")
    if len(_pop_years(c)) < 3:
        miss.append("pop_history")
    return miss


def compute(data_dir):
    cities = {}
    for f in sorted(Path(data_dir).glob("*.json")):
        c = json.loads(f.read_text(encoding="utf-8"))
        code = str(c.get("code") or f.stem)
        if code[:2] in NOT_MAINLAND:
            continue
        cities[code] = {"name": c.get("name"), "province": c.get("province"), "missing": missing_fields(c)}
    counts = {k: sum(1 for v in cities.values() if k in v["missing"]) for k in FIELDS}
    return {"generated": date.today().isoformat(), "universe": len(cities), "counts": counts, "cities": cities}


def table(gaps):
    n = gaps["universe"]
    rows = [f"{'field':<28}{'have':>6}{'missing':>9}{'8 Dec':>8}"]
    for k, (label, ref) in FIELDS.items():
        m = gaps["counts"][k]
        rows.append(f"{label:<28}{n - m:>6}{m:>9}{(ref if ref is not None else '-'):>8}")
    return "\n".join(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(DEFAULT_DATA))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args(argv)
    gaps = compute(a.data)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(gaps, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{gaps['universe']} mainland cities -> {out}")
    print(table(gaps))


if __name__ == "__main__":
    main()
