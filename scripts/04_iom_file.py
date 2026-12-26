"""Displacement by date, governorate, reason and need, from IOM's weekly file.

Input : data/source/iom-yemen-dtm*.xlsx      newest "DTM Yemen Displacement Tracking" file, saved by hand from HDX (CC BY)
        outputs/tables/households_by_week.csv, governorates_by_week.csv     IOM's published summaries (script 02)
        data/processed/executive_unit_sept2026.csv      the Yemeni government's separate count for 1-18 September, typed in from the news report
Output: outputs/tables/displaced_by_week.csv      week of displacement, direction (into, from), governorate, households
        outputs/tables/displaced_by_reason.csv, displaced_by_need.csv       households
        outputs/tables/governorate_totals.csv     direction, governorate, households since 1 January, covered by the tracking or not
        outputs/tables/second_count.csv           1-18 September: families counted by the government's unit next to households in IOM's file

The file has one row per group of households, by district. Districts are dropped here and never written.
Weeks run from Sunday to Saturday, as in IOM's reports, and use the date of displacement, not the date of the report.

The run stops, and writes nothing, if a column looks like personal data or an exact place, or if the sums differ from
IOM's own governorate table in the same file or from the summary that IOM published with it.

Usage:
    python scripts/04_iom_file.py
"""
import importlib
import pathlib
import re
import sys

import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC, TAB = ROOT / "data" / "source", ROOT / "outputs" / "tables"
SENSITIVE = r"phone|mobile|contact|enumerator|informant|person name|full name|head of|\bid ?(no|number|card)\b|latitude|longitude|\blat\b|\blon\b|\bgps\b|\bsite\b|camp name|coordinates"
HH, WHEN, WAYS = "Total Number Of Households", "Date of Event", {"into": "Governorate", "from": "Governorate Coming From"}
NEEDS = {"Shelter": "Shelter", "Food Assistance": "Food", "Financial Support": "Financial support", "Protection Services": "Protection", "Non Food Items": "Household items",
         "Livelihood": "Livelihood", "Health Service": "Health", "Water": "Water", "Sanitation and Hygien": "Sanitation", "Education": "Education"}

if __name__ == "__main__":
    files = sorted(SRC.glob("iom-yemen-dtm*.xlsx"), key=lambda p: p.stat().st_mtime)
    if not files:
        raise SystemExit("no IOM file in data/source/: the tables from the last run are kept")
    name = importlib.import_module("02_iom_weekly").NAMES
    clean = lambda s: name[re.sub(r"[^a-z]", "", str(s).lower())]  # noqa: E731
    book = pd.read_excel(files[-1], sheet_name=["IDPs", "Analysis"], header=None, dtype=object)
    d = book["IDPs"].iloc[1:].copy()
    d.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in book["IDPs"].iloc[0]]
    d = d.dropna(how="all")
    if bad := [c for c in d.columns if re.search(SENSITIVE, c, re.I)]:
        raise SystemExit(f"STOP: these columns may hold personal data or exact places, tell the user before going on: {bad}")
    d["n"] = pd.to_numeric(d[HH])
    d["week_end"] = pd.to_datetime(d[WHEN]).dt.to_period("W-SAT").dt.end_time.dt.date

    # IOM's own table: households by governorate since 1 January; N/A = the tracking does not cover it
    a = book["Analysis"]
    top = next(i for i in a.index if "Governorate of Displacement" in a.loc[i].tolist()) + 2
    own = {clean(r_[1]): r_[4] for r_ in a.loc[top:].itertuples(index=False) if str(r_[1]) != "Total" and pd.notna(r_[1])}
    covered = {g for g, v in own.items() if pd.notna(v) and str(v) != "N/A"}
    ours = d.groupby(d[WAYS["into"]].map(clean))["n"].sum()
    assert len(own) == 22 and all(ours.get(g, 0) == own[g] for g in covered) and set(ours.index) <= covered, "the sums differ from IOM's own governorate table"
    week, gov = pd.read_csv(TAB / "households_by_week.csv").iloc[-1], pd.read_csv(TAB / "governorates_by_week.csv")
    last = d[d.week_end.astype(str) == week.week_end]
    assert d.n.sum() == week.households_since_1_jan and last.n.sum() == week.households_in_week, "the sums differ from the summary that IOM published with the file"
    for way, col in WAYS.items():
        for x in gov[(gov.week_end == week.week_end) & (gov.direction == way)].itertuples():
            assert last[last[col].map(clean) == x.governorate].n.sum() == x.households, (way, x.governorate)
    need = pd.DataFrame({short: pd.to_numeric(d[f"Needs {long}"]).fillna(0) for long, short in NEEDS.items()})
    assert (need.sum(axis=1) == d.n).all(), "a household has no need or more than one"

    weeks, totals = [], []
    for way, col in WAYS.items():
        g = d[col].map(clean)
        weeks += [{"week_end": w, "direction": way, "governorate": k, "households": int(v)} for (w, k), v in d.groupby(["week_end", g])["n"].sum().items() if v]
        totals += [{"direction": way, "governorate": k, "households": int(v), "covered": k in covered} for k, v in d.groupby(g)["n"].sum().sort_values(ascending=False).items() if v]
    totals += [{"direction": "into", "governorate": k, "households": 0 if k in covered else None, "covered": k in covered} for k in sorted(set(own) - set(ours.index))]
    pd.DataFrame(weeks).to_csv(TAB / "displaced_by_week.csv", index=False, encoding="utf-8")
    t = pd.DataFrame(totals).astype({"households": "Int64"})
    t.to_csv(TAB / "governorate_totals.csv", index=False, encoding="utf-8")
    why = d.groupby(d["Reason for Displacement"].str.strip())["n"].sum().sort_values(ascending=False).astype(int)
    why.rename_axis("reason").rename("households").to_csv(TAB / "displaced_by_reason.csv", encoding="utf-8")
    need.sum().astype(int).sort_values(ascending=False).rename_axis("need").rename("households").to_csv(TAB / "displaced_by_need.csv", encoding="utf-8")
    # the same 18 days in both counts, side by side
    unit = pd.read_csv(ROOT / "data" / "processed" / "executive_unit_sept2026.csv").set_index("governorate")
    assert unit.families.drop("Total").sum() == unit.families["Total"], "the unit's governorates do not add up to its total"
    days = d[pd.to_datetime(d[WHEN]).between("2026-09-01", "2026-09-18 23:59")]
    iom = days.groupby(days[WAYS["into"]].map(clean))["n"].sum()
    iom["Total"] = iom.sum()
    both = pd.DataFrame({"families_executive_unit": unit.families, "households_iom": iom}).astype("Int64").sort_values("households_iom", ascending=False)
    both.rename_axis("governorate").to_csv(TAB / "second_count.csv", encoding="utf-8")
    inside = d[d["Displaced from Same Governorate"] == "Yes"].n.sum()
    pd.DataFrame([{"households": int(d.n.sum()), "within_own_governorate": int(inside), "file": files[-1].name}]).to_csv(TAB / "displaced_total.csv", index=False, encoding="utf-8")
    print(f"{files[-1].name}: {len(d):,} rows, {d.n.sum():,} households, the same as IOM's own table and summary; not covered: {sorted(set(own) - covered)}")
    print(t[t.direction == "into"].dropna().to_string(index=False))
