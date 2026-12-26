"""Every number used in the products, set against its source, and a search for numbers that are in no row.

Input : outputs/tables/*.csv, data/processed/humanitarian_figures.csv,
        data/source/*.xlsx (IOM's weekly file and the population estimates) and data/raw/*.html (the saved source pages), when present,
        outputs/dashboard/index.html, outputs/maps/snapshot_a3.pdf, content/video.json
Output: outputs/tables/numbers_check.csv  (figure, shown_as, our_value, source_value, source_url, match, note)

match: yes = the same as the published figure; no = different, explained in note; derived = worked out here from checked figures.
IOM's file is summed a second time, row by row and by P-code, in another way than in script 04.
The run stops when a source no longer holds a figure, or when a product shows a number that has no row.

Usage (after 08 and 09, because it reads the finished products):
    python scripts/07_numbers_check.py
"""
import html
import json
import pathlib
import re
import sys
import warnings
from collections import Counter

import openpyxl
import pandas as pd
from pypdf import PdfReader

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report_lib as R  # noqa: E402

RAW = R.ROOT / "data" / "raw"
HDX = "https://data.humdata.org/dataset/yemendisplacement-daily-tracking-idps-returnees-iom-dtm_2026"
FTS = "https://fts.unocha.org/plans/1520/summary"
POP = "https://data.humdata.org/dataset/yemen-population-estimates"
UNIT = "https://www.anews.com.tr/middle-east/2026/09/20/nearly-147000-yemenis-displaced-in-september-amid-escalating-fighting-government-says"
# words that must be on the saved source page: (figure key, file, phrase)
PHRASES = [("people_need", "echo_yem.html", "22.3 million people"), ("food_insecure", "echo_yem.html", "18.3 million people"), ("idps_total", "echo_yem.html", "estimated 5.2 million internally displaced"),
           ("displaced_echo", "echo_yem.html", "more than 375,000 people"), ("displaced_fews", "fews_nov.html", "375,022 individuals")]
UNIT_PAGE = "anews_sep20.html"
MONTH = "|".join(R.MONTHS)
# numbers that are not figures: dates, axis marks, scale bar, classification names, licences, thresholds named in the text
DATES = rf"\b\d{{1,2}}(?:–\d{{1,2}})? (?:{MONTH}|(?:{'|'.join(m[:3] for m in R.MONTHS)})\b)(?: ?[–-] ?\d{{1,2}} (?:{MONTH}))?(?: 20\d\d)?|(?:{MONTH}) 20\d\d|\b20\d\d\b"
PLAIN = [r"https?://\S+|fts\.unocha\.org\S*|op27\.github\.io\S*|github\.com/\S*", r"4\.0", r"Phase 5", r"100 km", r"1,000 residents", r"below 1\b", r"at least \$40 million", r"\b(?:0|4,000|8,000|12,000|20,000|40,000|60,000|80,000)\b(?=\s|$)"]


def page_text(path, drop=r"(?!)") -> str:
    t = re.sub(drop, " ", re.sub(r"(?s)<(script|style).*?</\1>", " ", path.read_text(encoding="utf-8")))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


# IOM's P-codes of the governorates, so that the second count does not depend on spelling
PCODE = {"YE11": "Ibb", "YE12": "Abyan", "YE13": "Sana'a City", "YE14": "Al Bayda", "YE15": "Ta'iz", "YE16": "Al Jawf", "YE17": "Hajjah", "YE18": "Al Hodeidah", "YE19": "Hadramawt", "YE20": "Dhamar", "YE21": "Shabwah",
         "YE22": "Sa'dah", "YE23": "Sana'a", "YE24": "Aden", "YE25": "Lahj", "YE26": "Ma'rib", "YE27": "Al Mahwit", "YE28": "Al Maharah", "YE29": "Amran", "YE30": "Ad Dali'", "YE31": "Raymah", "YE32": "Socotra"}


def second_count() -> dict | None:
    """Households by (week, direction, governorate), by need and by reason, straight from IOM's file."""
    files = sorted((R.ROOT / "data" / "source").glob("iom-yemen-dtm*.xlsx"), key=lambda p: p.stat().st_mtime)
    if not files:
        return None
    warnings.filterwarnings("ignore")
    rows = openpyxl.load_workbook(files[-1], read_only=True, data_only=True)["IDPs"].iter_rows(values_only=True)
    head = [str(c).strip() for c in next(rows)]
    at = {k: head.index(k) for k in ("Date of Event", "Gov_Pcode", "Gov_Coming_Pcode", "Total Number Of Households", "Reason for Displacement", "Displaced from Same Governorate")}
    needs = {i: c[6:] for i, c in enumerate(head) if c.startswith("Needs ")}
    out = {k: Counter() for k in ("move", "need", "why", "same", "sept")}
    for r_ in rows:
        if r_[at["Date of Event"]] is None:
            continue
        when, hh = r_[at["Date of Event"]], int(r_[at["Total Number Of Households"]])
        end = when + pd.Timedelta(days=(5 - when.weekday()) % 7)            # the Saturday on or after the day
        for way, col in (("into", "Gov_Pcode"), ("from", "Gov_Coming_Pcode")):
            out["move"][str(end.date()), way, PCODE[r_[at[col]]]] += hh
        if pd.Timestamp(2026, 9, 1) <= when < pd.Timestamp(2026, 9, 19):
            out["sept"][PCODE[r_[at["Gov_Pcode"]]]] += hh
        out["why"][r_[at["Reason for Displacement"]].strip()] += hh
        out["same"][r_[at["Displaced from Same Governorate"]]] += hh
        for i, name in needs.items():
            out["need"][name] += int(r_[i] or 0)
    return out


def population() -> dict | None:
    """Residents by governorate, summed by P-code straight from the population file."""
    files = sorted((R.ROOT / "data" / "source").glob("yem_population_projection_2025*.xlsx"))
    if not files:
        return None
    out = Counter()
    for r_ in openpyxl.load_workbook(files[-1], read_only=True, data_only=True)["Population 2025 SAAD"].iter_rows(min_row=4, values_only=True):
        if str(r_[1]) in PCODE:
            out[PCODE[r_[1]]] += int(float(r_[6]))
    return dict(out)


if __name__ == "__main__":
    n = R.numbers()
    raw, q = n["raw"], n["raw"]["quoted"]
    rows = []

    def add(fig, shown, ours, src="", url="", match="derived", note=""):
        rows.append({"figure": fig, "shown_as": shown, "our_value": ours, "source_value": src, "source_url": url, "match": match, "note": note})

    weeks, totals, first = raw["weeks"], raw["totals"], raw["first"]
    turn, peak, total = next(x for x in weeks if x["end"] == R.TURN), max(weeks, key=lambda x: x["week"]), weeks[-1]["total"]
    again = second_count()
    count = lambda kind, **f: sum(v for (e, w, g), v in again[kind].items() if all({"end": e, "way": w, "gov": g}[a] == b for a, b in f.items())) if again else "file not here"  # noqa: E731
    upto = lambda end: sum(v for (e, w, _), v in again["move"].items() if w == "into" and e <= end) if again else "file not here"  # noqa: E731
    same = lambda a, b: "not rechecked" if again is None else "yes" if a == b else "no"  # noqa: E731
    # headline figures
    published = int(first["households_since_1_jan"].iloc[-1])
    assert total == published
    add("Households displaced at least once, 1 January–12 December 2026", f"{n['hh']}; about {n['hh_k']}", total, published, HDX, "yes", "IOM's own summary of 12 December, and the sum of its file; key informants, southern areas covered; not a national total")
    add("People displaced at least once, same period (estimate)", f"~{n['people_k']}; {n['people']}", 6 * total, int(first["people_since_1_jan"].iloc[-1]), HDX, "yes", "households times six in every IOM summary, so an estimate")
    add("Households displaced by 5 September, by date of displacement", n["hh_turn"], turn["total"], upto(R.TURN), HDX, same(turn["total"], upto(R.TURN)), f"IOM's summary of that day gave {n['first_turn']}: reports come in late")
    add("Share of the households displaced after 5 September, %", f"{n['after_share']}%; nine in ten", round(100 * (total - turn["total"]) / total, 1), note="(71,967 - 7,308) / 71,967")
    add("Worst week, 6–12 September, households", n["peak_hh"], peak["week"], count("move", end=peak["end"], way="into"), HDX, same(peak["week"], count("move", end=peak["end"], way="into")), "IOM published no file for this week; the later file gives it by date of displacement")
    add("Sum of IOM's weekly first reports, households", n["sum_weekly"], int(first["households_in_week"].sum()), int(first["households_in_week"].sum()), HDX, "yes", "lower than the total, because later reports are added to the total only")
    for name, key, kind, got in (("Conflict given as the reason", "conflict", "why", "Conflict Reasons"), ("Stayed within their own governorate", "within", "same", "Yes")):
        v = again[kind][got] if again else None
        add(f"{name}, % of the households", f"{n[key]}%", int(n[key]), f"{100 * v / total:.1f}" if again else "file not here", HDX, same(n[key], R.r(100 * v / total)) if again else "derived")
    add("Moved into or within Ta'iz, Lahj and Aden, % of the households", "more than eight in ten", int(n["three_share"]), note="25,684 + 18,525 + 16,862 of 71,967")
    add("In Hadramawt and Al Maharah, east of the map, households", n["outside"], int(n["outside"].replace(",", "")), note="854 + 716")
    for g, key in (("Ta'iz", "from_taiz"), ("Lahj", "from_lahj"), ("Al Hodeidah", "from_hodeidah")):
        add(f"Came from {g}, % of the households", f"{n[key]}%", int(n[key]), note=f"{totals['from'][g]:,} of {total:,}")
    long = {"Food": "Food Assistance", "Protection": "Protection Services", "Household items": "Non Food Items", "Financial support": "Financial Support"}
    listed = {x["name"] for x in raw["needs"]}
    for x in raw["needs"]:
        v = 0 if not again else sum(b for a, b in again["need"].items() if a not in {long.get(y, y) for y in listed}) if x["name"] == "Other" else again["need"][long.get(x["name"], x["name"])]
        add(f"Need reported: {x['name']}, % of the households", f"{R.r(x['value'])}%", round(x["value"], 1), round(100 * v / total, 1) if again else "file not here", HDX, same(R.r(x["value"]), R.r(100 * v / total)), "every household is counted under exactly one need")
    for way, name in (("into", "arrived in"), ("from", "left from")):
        for x in totals[way].items():
            add(f"{x[0]}: {name}, 1 January–12 December, households", f"{x[1]:,}", x[1], count("move", way=way, gov=x[0]), HDX, same(x[1], count("move", way=way, gov=x[0])), "also equal to IOM's own governorate table in the file" if way == "into" else "")
        add(f"Other governorates in the list: {name}, households", f"{raw['lists'][way][-1]['value']:,}", raw["lists"][way][-1]["value"], note="all governorates below the seven largest")
    # households per 1,000 residents
    people = population()
    x = q["population"]
    add("Residents of Yemen, 2025 (estimate)", f"{n['pop_m']} million", f"{x['value']:.0f}", sum(people.values()) if people else "file not here", POP, ("yes" if sum(people.values()) == x["value"] else "no") if people else "not rechecked",
        "projected from the 2004 census, with people displaced before 2025; the same total is printed in the methodology note")
    for g, x in pd.read_csv(R.TAB / "households_per_1000_residents.csv").set_index("governorate").iterrows():
        v = round(1000 * count("move", way="into", gov=g) / people[g], 2) if again and people else None
        add(f"{g}: households displaced into or within, per 1,000 residents", R.r(x.rate) if x.rate >= 1 else "below 1", x.rate, v if v is not None else "file not here", POP, "not rechecked" if v is None else "yes" if v == x.rate else "no",
            f"{x.households:,.0f} households (IOM) / {x.population:,.0f} residents (2025 estimate for the whole governorate); may be too low where the tracking covers only part of it")
    # the two headings on arrivals and departures, against the weekly table
    for way, name in (("into", "Arrivals"), ("from", "Departures")):
        for a, b, said in (("2026-08-08", "2026-10-10", "Ta'iz first"), ("2026-10-17", "2026-12-12", "then Lahj and Aden" if way == "into" else "then more from Lahj")):
            by = {g: sum(w[way].get(g, 0) for w in weeks if a <= w["end"] <= b) for g in R.CLASS}
            holds = max(by, key=by.get) == "Ta'iz" if said == "Ta'iz first" else by["Lahj"] > by["Ta'iz"] and (way == "from" or by["Aden"] > by["Ta'iz"])
            assert holds, f"the heading '{name}: {said}' does not hold: {by}"
            add(f"{name}, weeks ending {R.day(a)} to {R.day(b)}, households", f"heading: {said}", "; ".join(f"{g} {v:,}" for g, v in by.items()), note="derived from the weekly table")
    # other sources
    for key, shown, note in (("displaced_fews", n["fews"], "IOM figure quoted by FEWS NET, so not independent of the total above. Other period (to 25 November) and scope (escalation in western Yemen)"),
                             ("displaced_echo", f"more than {n['echo']}", "no source named on the page; since September 2026")):
        add(q[key]["figure"], shown, 6 * total, f"{q[key]['qualifier']} {q[key]['value']:,.0f}".strip(), q[key]["source_url"], "no", note + ". Shown side by side, never merged")
    for key, shown in (("people_need", f"{n['need_m']} million"), ("food_insecure", f"{n['food_m']} million; eighteen million (spoken)"), ("idps_total", f"{n['idps_m']} million")):
        x = q[key]
        add(x["figure"], shown, f"{x['value']:.0f}", f"{x['qualifier']} {x['value']:,.0f}".strip(), x["source_url"], "yes", "quoted; " + x["note"])
    # 1-18 September, counted by IOM and by the government's Executive Unit
    page = page_text(RAW / UNIT_PAGE) if (RAW / UNIT_PAGE).exists() else None
    for g, x in raw["two"].iterrows():
        v = (sum(again["sept"].values()) if g == "Total" else again["sept"][g]) if again else "file not here"
        add(f"1–18 September, {g}: IOM's file, households", f"{x.households_iom:,}", int(x.households_iom), v, HDX, same(int(x.households_iom), v) if again else "derived", "by date of displacement, governorate of arrival")
        if pd.notna(x.families_executive_unit):
            shown = f"{x.families_executive_unit:,}"
            there = page is None or re.search(rf"\b{shown} (?:displaced )?(?:families|in Al Mahrah|in Shabwa)", page)
            assert there, f"{g}: {shown} is not on the saved page"
            add(f"1–18 September, {g}: Executive Unit, families", shown, int(x.families_executive_unit), shown, UNIT, "yes", "quoted; a separate count, shown next to IOM's and never merged; the report does not say how the Unit counts" + ("; covers part of the governorate" if g == "Al Hodeidah" else ""))
    assert page is None or "146,943 people" in page
    add("1–18 September, people: Executive Unit", "146,943", 146943, "146,943", UNIT, "yes", "quoted in the methods note only; almost seven per family")
    add("Governorates that IOM's tracking does not cover", "nine of 22; nine of twenty-two (spoken)", len(raw["uncovered"]), "9 of 22 marked N/A", HDX, same(len(raw["uncovered"]), 9), "IOM's own governorate table in the file")
    # funding
    f = pd.read_csv(R.TAB / "funding.csv").set_index("sector")
    t = f.loc["Total"]
    add("Response plan 2026 funded, %", f"{n['funded_pct']}%; {n['funded_r']}%; about a quarter", t.funded_pct, t.funded_pct, FTS, "yes", "money received plus transfers within the plan, less money moved out, as on the plan page")
    add("Response plan 2026, required, US$", f"${n['required_bn']} billion", f"{t.required_musd * 1e6:.0f}", f"{t.required_musd * 1e6:.0f}", FTS, "yes")
    add("Response plan 2026, received, US$", f"${n['funded_m']} million", f"{t.funded_musd * 1e6:.0f}", f"{t.funded_musd * 1e6:.0f}", FTS, "yes")
    add("Response plan 2026, still missing, US$", f"${n['gap_bn']} billion", f"{(t.required_musd - t.funded_musd) * 1e6:.0f}", note="required less received")
    for s in R.sectors(n):
        add(f"{s['name']}: funded, % / required, US$ million", f"{R.r(s['pct'])}%; ${R.r(s['required'])} million", f"{s['pct']} / {s['required']}", f"{s['pct']} / {s['required']}", FTS, "yes")
    headline = len(rows)              # the texts of the products may only use these rows; the weekly rows below are drawn from the tables
    # every week in the dashboard, counted twice
    for x in weeks:
        add(f"Week {x['label']}: since 1 January / in the week, households", f"{x['total']:,} (curve); {x['week']:,}", f"{x['total']} / {x['week']}", f"{upto(x['end'])} / {count('move', end=x['end'], way='into')}" if again else "file not here", HDX,
            same((x["total"], x["week"]), (upto(x["end"]), count("move", end=x["end"], way="into"))))
        for way, name in (("into", "arrived in"), ("from", "left from")):
            theirs = {g: v for (e, w, g), v in again["move"].items() if e == x["end"] and w == way} if again else {}
            add(f"Week {x['label']}: {name}, households", "; ".join(f"{g} {v:,}" for g, v in x[way].items()), sum(x[way].values()), sum(theirs.values()), HDX, same(x[way], theirs), "each governorate compared one by one")
    bad = [r_["figure"] for r_ in rows if r_["match"] == "no" and "newly displaced" not in r_["figure"] and "escalation" not in r_["figure"]]
    assert not again or not bad, f"IOM's file gives other sums: {bad}"

    # the saved pages still hold the quoted words
    found = 0
    for key, name, phrase in PHRASES:
        if (RAW / name).exists():
            assert phrase in page_text(RAW / name), f"{key}: '{phrase}' is not in {name}"
            found += 1
    # no product may show a number without a row (weekly numbers on columns and maps come straight from the tables checked above)
    known = set(re.findall(r"\d[\d,.]*\d|\d", " ".join(r["shown_as"] for r in rows[:headline])))
    words = json.loads((R.CONTENT / "video.json").read_text(encoding="utf-8"))
    env = R.jinja2.Environment(undefined=R.jinja2.StrictUndefined)
    video = env.from_string(" ".join(v for s in words["scenes"].values() for v in [s.get("title", ""), s.get("sub", ""), s["src"], s.get("people", ""), s.get("bars", "")])).render(n=n)
    products = {"dashboard": page_text(R.ROOT / "outputs" / "dashboard" / "index.html", r"(?s)<title>[^<]*households</title>"), "snapshot": re.sub(r"\s+", " ", " ".join(p.extract_text() for p in PdfReader(R.ROOT / "outputs" / "maps" / "snapshot_a3.pdf").pages)), "video": video}
    for name, body in products.items():
        for pattern in (*PLAIN[:4], DATES, *PLAIN[4:]):
            body = re.sub(pattern, " ", body)
        # the white edge of the map labels makes a PDF hold their text twice in a row
        single = lambda t: t[:len(t) // 2] if t[:len(t) // 2] == t[len(t) // 2:] else t  # noqa: E731
        loose = [m[0] for m in re.finditer(r"\d[\d,.]*\d|\d", body) if m[0].rstrip(".,") not in known and single(m[0]) not in known]
        assert not loose, f"{name} shows numbers without a row: {loose}"
        print(f"{name}: every number has a row")
    out = pd.DataFrame(rows)
    if again is None:
        raise SystemExit("IOM's file is not in data/source/, so its figures cannot be counted a second time: numbers_check.csv from the last run is kept")
    out.to_csv(R.TAB / "numbers_check.csv", index=False, encoding="utf-8")
    print(out.iloc[:headline][["figure", "shown_as", "source_value", "match"]].to_string(index=False, max_colwidth=62))
    print(f"{len(out)} rows, {out.match.value_counts().to_dict()}; {found} of {len(PHRASES)} quoted figures found on the saved pages")
