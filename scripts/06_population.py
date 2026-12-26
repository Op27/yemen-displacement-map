"""Households displaced into or within each governorate, per 1,000 residents.

Input : data/source/yem_population_projection_2025*.xlsx     "Yemen: Population Estimates" 2025, saved by hand from HDX (CC BY)
        outputs/tables/governorate_totals.csv                households since 1 January (script 04)
Output: outputs/tables/households_per_1000_residents.csv     governorate, population, households, rate

Residents are an estimate for the whole governorate, projected from the 2004 census. They include people displaced
before 2025. IOM's tracking covers only part of some governorates, so a rate can be too low, never too high for that reason.
Governorates that the tracking does not cover get no row: no rate, and no zero. Districts are summed here and never written.

Usage:
    python scripts/06_population.py
"""
import importlib
import pathlib
import re
import sys

import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
ROOT = pathlib.Path(__file__).resolve().parents[1]
TAB = ROOT / "outputs" / "tables"
TOTAL = 34_879_018            # printed in the methodology note that comes with the file

if __name__ == "__main__":
    files = sorted((ROOT / "data" / "source").glob("yem_population_projection_2025*.xlsx"))
    if not files:
        raise SystemExit("no population file in data/source/: the table from the last run is kept")
    name = importlib.import_module("02_iom_weekly").NAMES
    d = pd.read_excel(files[-1], sheet_name="Population 2025 SAAD", header=1)
    d.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in d.columns]
    d = d[d["Governorate_PCODE"].astype(str).str.fullmatch(r"YE\d\d")]
    pop = pd.to_numeric(d["Current Estimated Population"]).groupby(d["Governorate_EN"].map(lambda s: name[re.sub(r"[^a-z]", "", s.lower())])).sum().astype(int)
    assert len(d) == 333 and len(pop) == 22 and pop.sum() == TOTAL, "the population file does not add up to the published total"
    t = pd.read_csv(TAB / "governorate_totals.csv")
    t = t[(t.direction == "into") & t.covered].set_index("governorate")
    out = pd.DataFrame({"population": pop.reindex(t.index), "households": t.households.astype(int)})
    out["rate"] = (1000 * out.households / out.population).round(2)
    out.sort_values("rate", ascending=False).to_csv(TAB / "households_per_1000_residents.csv", encoding="utf-8")
    print(out.sort_values("rate", ascending=False).to_string())
