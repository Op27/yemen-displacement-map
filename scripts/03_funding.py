"""Funding of the Yemen Humanitarian Needs and Response Plan 2026, from OCHA's Financial Tracking Service (FTS).

Input : data/raw/fts_plan.html, fts_plans_2026.json, fts_flow.json
Output: outputs/tables/funding.csv      total and each sector: required and funded, US$ million, share funded, date

The plan page counts money coming in and moved within the plan, less money moved out. In the API that is report3;
report2 leaves out the transfers and is lower. The run stops if page and API disagree.

Usage:
    python scripts/03_funding.py
"""
import html
import json
import pathlib
import re

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW, TAB, PLAN = ROOT / "data" / "raw", ROOT / "outputs" / "tables", 1520

if __name__ == "__main__":
    t = re.sub(r"(?s)<(script|style).*?</\1>", "", (RAW / "fts_plan.html").read_text(encoding="utf-8"))
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    day, req, got, _, pct = re.search(r"Coordinated plan snapshot for 2026 (\d+-\w+-2026) US\$([\d.]+)bn total requirements of plan \$([\d.]+)m \$([\d.]+)bn ([\d.]+)% funded", t).groups()
    plan = next(p for p in json.loads((RAW / "fts_plans_2026.json").read_text(encoding="utf-8"))["data"] if p["id"] == PLAN)
    flow = json.loads((RAW / "fts_flow.json").read_text(encoding="utf-8"))["data"]
    total = {r: next(x["totalFunding"] for x in flow[r]["fundingTotals"]["objects"][0]["singleFundingObjects"] if str(x.get("id")) == str(PLAN)) for r in ("report2", "report3")}
    need = plan["revisedRequirements"]
    assert abs(need / 1e9 - float(req)) < .006 and abs(total["report3"] / 1e6 - float(got)) < .06, "the plan page and the API differ"
    assert abs(100 * total["report3"] / need - float(pct)) < .06
    asof = pd.to_datetime(day, dayfirst=True).date()
    rows = [{"sector": "Total", "required_musd": round(need / 1e6, 1), "funded_musd": round(total["report3"] / 1e6, 1), "funded_pct": float(pct), "as_of": asof}]
    body = re.search(r"Required \(US\$m\) Funded \(US\$m\) Coverage \(%\) (.*?) Not specified n/a", t)[1]
    for name, a, b, c in re.findall(r"([A-Z][A-Za-z&,() ]+?) ([\d,.]+) ([\d,.]+) ([\d.]+)%", body):
        rows.append({"sector": name.strip(), "required_musd": float(a.replace(",", "")), "funded_musd": float(b.replace(",", "")), "funded_pct": float(c), "as_of": asof})
    d = pd.DataFrame(rows)
    s = d[d.sector != "Total"]
    assert abs(s.required_musd.sum() - need / 1e6) < 1, "the sectors do not add up to the plan"
    assert ((s.funded_musd / s.required_musd * 100 - s.funded_pct).abs() < 5).all()
    d.to_csv(TAB / "funding.csv", index=False, encoding="utf-8")
    print(d.to_string(index=False))
    print(f"report2 would give {100 * total['report2'] / need:.1f}%; not tied to a sector: {need and total['report3'] / 1e6 - s.funded_musd.sum():.1f}m")
