"""IOM's weekly summaries on displacement in Yemen, from the text of the HDX dataset page.

Input : data/raw/hdx_iom_page.html (the page saved by hand; optional once the next file exists)
        data/source/iom_weekly_summaries.csv (the summary text of each weekly file, as published, CC BY)
Output: data/source/iom_weekly_summaries.csv
        outputs/tables/households_by_week.csv       week, households and people since 1 January, households in the week
        outputs/tables/governorates_by_week.csv     week, direction (into, from), governorate, households

IOM names three governorates a week, so the second table is not a full count: what is left over is "other".

Usage:
    python scripts/02_iom_weekly.py
"""
import html
import pathlib
import re

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE, SRC, TAB = ROOT / "data" / "raw" / "hdx_iom_page.html", ROOT / "data" / "source" / "iom_weekly_summaries.csv", ROOT / "outputs" / "tables"
NAMES = {"taiz": "Ta'iz", "marib": "Ma'rib", "lahj": "Lahj", "aden": "Aden", "alhodeidah": "Al Hodeidah", "shabwah": "Shabwah", "abyan": "Abyan", "albayda": "Al Bayda",
         "ibb": "Ibb", "aljawf": "Al Jawf", "hadramawt": "Hadramawt", "almahwit": "Al Mahwit", "sanaa": "Sana'a", "aldhalee": "Ad Dali'", "addali": "Ad Dali'", "addale": "Ad Dali'",
         "aldali": "Ad Dali'", "hajjah": "Hajjah", "sadah": "Sa'dah", "dhamar": "Dhamar", "amran": "Amran", "almaharah": "Al Maharah", "almahrah": "Al Maharah", "raymah": "Raymah",
         "sanaacity": "Sana'a City", "socotra": "Socotra", "adali": "Ad Dali'", "addhale": "Ad Dali'", "addhalee": "Ad Dali'"}
SHOWN = pd.Timestamp("2026-08-08")            # the products show governorates from this week on
num = lambda s: int(s.replace(",", ""))  # noqa: E731


def from_page() -> pd.DataFrame:
    t = re.sub(r"(?s)<(script|style|nav).*?</\1>", "", PAGE.read_text(encoding="utf-8"))
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    found = re.findall(r"XLSX DTM Yemen Displacement Tracking (.{5,45}?2026) (From 1 January.{0,2600}?) (?:Show more )?More information Download \(", t)
    return pd.DataFrame([{"file": f"DTM Yemen Displacement Tracking {a}", "summary": b.removesuffix(" Show more")} for a, b in found][::-1])


def places(text: str) -> list[tuple[str, int]]:
    """Governorates are the names followed by a count and a dash; the districts after the dash are not kept."""
    out = []
    for name, n in re.findall(r"([A-Z][A-Za-z’'\- ]*?)[- ]*\(([\d,]+) ?HHs?\) ?[–-]", text):
        out.append((NAMES[re.sub(r"[^a-z]", "", name.lower())], num(n)))
    return out


if __name__ == "__main__":
    if PAGE.exists():
        SRC.parent.mkdir(parents=True, exist_ok=True)
        from_page().to_csv(SRC, index=False, encoding="utf-8")
    if not SRC.exists():
        raise SystemExit("no saved HDX page in data/raw/: the tables from the last run are kept")
    weeks, govs = [], []
    for s in pd.read_csv(SRC)["summary"]:
        end, hh, people = re.search(r"to (\d+ \w+ 2026), IOM Yemen DTM tracked ([\d,]+) households \(HH\) \(([\d,]+) [Ii]ndividuals\)", s).groups()
        span, week, week_people = re.search(r"Between (.{5,45}?) 2026, IOM Yemen DTM tracked ([\d,]+) households? \(([\d,]+) [Ii]ndividuals?\)", s).groups()
        end = pd.to_datetime(end, dayfirst=True)
        weeks.append({"week_end": end.date(), "week": span.replace(" and ", "–"), "households_since_1_jan": num(hh), "people_since_1_jan": num(people), "households_in_week": num(week), "people_in_week": num(week_people)})
        parts = re.split(r"people moved from|governorates and districts of origin", s)
        assert len(parts) == 2, s
        for direction, part in zip(("into", "from"), (parts[0].split("districts:", 1)[1], parts[1])):
            found = places(part)
            assert found, (end, direction)
            if (over := sum(n for _, n in found) - num(week)) > 0:       # a slip in the published text: reported, never corrected
                print(f"note: {end.date()} {direction}: the named governorates exceed the week's total by {over}")
                assert end < SHOWN, "a week that is shown in the products does not add up"
            govs += [{"week_end": end.date(), "direction": direction, "governorate": g, "households": n} for g, n in found]
    w, g = pd.DataFrame(weeks), pd.DataFrame(govs)
    assert (w["people_since_1_jan"] == 6 * w["households_since_1_jan"]).all(), "people are no longer six times households"
    assert w["households_since_1_jan"].is_monotonic_increasing and w["week_end"].is_unique
    TAB.mkdir(parents=True, exist_ok=True)
    w.to_csv(TAB / "households_by_week.csv", index=False, encoding="utf-8")
    g.to_csv(TAB / "governorates_by_week.csv", index=False, encoding="utf-8")
    gaps = pd.to_datetime(w["week_end"]).diff().dt.days
    print(len(w), "weeks; gaps after", [str(w["week_end"][i - 1]) for i in gaps[gaps > 7].index])
    print(g.groupby(["week_end", "direction"]).size().value_counts().to_dict(), "governorates named per week and direction")
    print(g[pd.to_datetime(g.week_end) > "2026-08-25"].pivot_table(index=["direction", "week_end"], columns="governorate", values="households").fillna(0).astype(int).to_string())
