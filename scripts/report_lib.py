"""Shared engine for every designed output (dashboard, A3 snapshot, video).

  numbers()    every figure used in the products, formatted once from outputs/tables and data/processed
  Maps         draws the maps as inline SVG (vector) from data/processed/base.gpkg
  curve(), columns()   the two charts, also as inline SVG
  render()     fills a Jinja2 template from templates/ with content/<name>.json + numbers + maps
  to_pdf()     prints the HTML to PDF with the locally installed Edge, Chrome or Chromium (headless, no network)
  to_png()     renders PDF pages to PNG

Text lives in content/*.json and may use {{ n.<key> }}, so no figure is typed by hand.
Colours, type sizes and spacing live in templates/tokens.css only.
"""
from __future__ import annotations

import json
import math
import os
import pathlib
import subprocess
import tempfile

import geopandas as gpd
import jinja2
import pandas as pd
import pyogrio
from markupsafe import Markup
from pypdf import PdfReader, PdfWriter
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon, box

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "processed" / "base.gpkg"
TAB = ROOT / "outputs" / "tables"
PROC = ROOT / "data" / "processed"
TEMPLATES = ROOT / "templates"
CONTENT = ROOT / "content"
UTM, WGS = "EPSG:32638", "EPSG:4326"
WEST = (42.25, 12.25, 47.45, 16.35)       # western Yemen, where the displacement was tracked
YEMEN = (41.6, 11.9, 54.7, 19.2)
# CHROME_PATH comes first, so a cloud machine can name its own browser
BROWSERS = [p for p in [os.environ.get("CHROME_PATH")] if p] + [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"]
# Chrome refuses to start as root with its sandbox on, which is how cloud machines run. The pages are our own files.
AS_ROOT = ["--no-sandbox"] if getattr(os, "geteuid", lambda: 1)() == 0 else []
TURN = "2026-09-05"                       # the last weekly file before the sharp rise
FIRST_COLUMN = "2026-08-08"               # weekly columns start with the week that ends on this day
CLASS = {"Ta'iz": "taiz", "Lahj": "lahj", "Aden": "aden"}   # colours of their own; all others share one grey
# label of each governorate: (lon, lat, anchor); a name in the sea gets a thin line to its governorate
LABELS = {"Ta'iz": (43.78, 13.42, "middle"), "Lahj": (44.72, 13.30, "middle"), "Aden": (45.22, 12.52, "start"), "Al Hodeidah": (42.98, 14.20, "end"), "Ma'rib": (45.45, 15.38, "middle"),
          "Shabwah": (46.75, 14.78, "middle"), "Ibb": (44.17, 14.02, "middle"), "Abyan": (46.05, 13.62, "middle"), "Al Bayda": (45.32, 14.30, "middle"), "Ad Dali'": (44.72, 13.90, "middle"), "Sana'a": (44.25, 15.45, "middle"), "Al Jawf": (45.5, 16.15, "middle")}
SEA_LINES = {"Aden": ((45.18, 12.58), (44.95, 12.80)), "Al Hodeidah": ((43.0, 14.24), (43.2, 14.36))}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


# ---------------------------------------------------------------- numbers
def r(v: float, step: float = 1) -> str:
    """Round half up (616.5 -> 617), the way the dashboard's JavaScript rounds; Python's round() would give 616."""
    return f"{math.floor(float(v) / step + 0.5) * step:,.0f}"


def k(v: float) -> str:
    """Nearest thousand: 67800 -> 68,000."""
    return r(v, 1000)


def h(v: float) -> str:
    """Nearest hundred: 25676 -> 25,700."""
    return r(v, 100)


def _span(low, high, fmt) -> str:
    a, b = fmt(low), fmt(high)
    return a if a == b else f"{a}–{b}"


def day(d) -> str:
    d = pd.Timestamp(d)
    return f"{d.day} {MONTHS[d.month - 1]}"


def span(end) -> str:
    """Name of the week that ends on `end`: "6–12 September", "30 August–5 September"."""
    b = pd.Timestamp(end)
    a = max(b - pd.Timedelta(days=6), pd.Timestamp(b.year, 1, 1))
    return f"{a.day}–{day(b)}" if a.month == b.month else f"{day(a)}–{day(b)}"


def numbers() -> dict:
    d = pd.read_csv(TAB / "displaced_by_week.csv")
    first = pd.read_csv(TAB / "households_by_week.csv")            # IOM's published summaries, as first reported
    gt = pd.read_csv(TAB / "governorate_totals.csv")
    need = pd.read_csv(TAB / "displaced_by_need.csv").set_index("need")["households"]
    why = pd.read_csv(TAB / "displaced_by_reason.csv").set_index("reason")["households"]
    one = pd.read_csv(TAB / "displaced_total.csv").iloc[0]
    two = pd.read_csv(TAB / "second_count.csv").set_index("governorate").astype("Int64")      # 1-18 September, two counts side by side
    rate = pd.read_csv(TAB / "households_per_1000_residents.csv").set_index("governorate")["rate"]
    f = pd.read_csv(TAB / "funding.csv").set_index("sector")
    hf = pd.read_csv(PROC / "humanitarian_figures.csv").set_index("key")
    q = lambda key: float(hf.loc[key, "value"])  # noqa: E731
    weeks, total = [], 0
    for end, x in d.groupby("week_end"):
        by = {way: {r_.governorate: int(r_.households) for r_ in x[x.direction == way].sort_values("households", ascending=False).itertuples()} for way in ("into", "from")}
        new = sum(by["into"].values())
        assert new == sum(by["from"].values())
        total += new
        weeks.append({"end": end, "label": span(end), "day": day(end), "total": total, "week": new, **by})
    assert len(weeks) == 50 and total == one.households == first["households_since_1_jan"].iloc[-1]
    turn, peak, last = next(x for x in weeks if x["end"] == TURN), max(weeks, key=lambda x: x["week"]), weeks[-1]
    totals = {way: {x.governorate: int(x.households) for x in gt[(gt.direction == way) & gt.households.notna()].itertuples()} for way in ("into", "from")}
    pct = lambda v: 100 * v / total  # noqa: E731
    three = sum(totals["into"][g] for g in CLASS)
    outside = ("Hadramawt", "Al Maharah")                          # covered, but east of the map
    tot = f.loc["Total"]
    n = {
        "hh": r(total), "hh_k": k(total), "people": r(first["people_since_1_jan"].iloc[-1]), "people_k": k(first["people_since_1_jan"].iloc[-1]), "last_day": last["day"],
        "turn_day": turn["day"], "hh_turn": r(turn["total"]), "after_share": r(pct(total - turn["total"])), "peak_week": peak["label"], "peak_hh": r(peak["week"]),
        "conflict": r(pct(why["Conflict Reasons"])), "within": r(pct(one.within_own_governorate)), "three_share": r(pct(three)), "outside": r(sum(totals["into"][g] for g in outside)),
        **{f"to_{c}": r(pct(totals["into"][g])) for g, c in CLASS.items()}, "from_taiz": r(pct(totals["from"]["Ta'iz"])), "from_lahj": r(pct(totals["from"]["Lahj"])), "from_hodeidah": r(pct(totals["from"]["Al Hodeidah"])),
        "need_shelter": r(pct(need["Shelter"])), "need_food": r(pct(need["Food"])), "need_money": r(pct(need["Financial support"])),
        **{f"{who}_{key}": r(two.loc[g, col]) for who, col in (("unit", "families_executive_unit"), ("iom18", "households_iom")) for key, g in (("total", "Total"), ("taiz", "Ta'iz"), ("lahj", "Lahj"), ("aden", "Aden"))},
        "pop_m": f"{q('population') / 1e6:.1f}", **{f"rate_{c}": r(rate[g]) for g, c in CLASS.items()}, "rate_low": ("no", "one", "two", "three", "four", "five", "six")[int((rate < 1).sum())],
        "sum_weekly": r(first["households_in_week"].sum()), "first_turn": r(first.loc[first.week_end == TURN, "households_since_1_jan"].iloc[0]), "files": str(len(first)),
        "funded_pct": f"{tot.funded_pct:.1f}", "funded_r": r(tot.funded_pct), "required_bn": f"{tot.required_musd / 1000:.2f}", "funded_m": r(tot.funded_musd), "gap_bn": f"{(tot.required_musd - tot.funded_musd) / 1000:.1f}",
        "funding_day": day(tot.as_of), "shelter_pct": r(f.loc["Shelter and NFI", "funded_pct"]), "nutrition_pct": r(f.loc["Nutrition", "funded_pct"]),
        "need_m": f"{q('people_need') / 1e6:.1f}", "food_m": f"{q('food_insecure') / 1e6:.1f}", "idps_m": f"{q('idps_total') / 1e6:.1f}", "fews": r(q("displaced_fews")), "echo": r(q("displaced_echo")),
        "raw": {"weeks": weeks, "totals": totals, "uncovered": sorted(gt[~gt.covered & (gt.direction == "into")].governorate), "first": first, "two": two,
                "rates": [{"name": g, "value": v} for g, v in rate.items() if v >= 1], "needs": short_list([(g, pct(v)) for g, v in need.items()], 5), "lists": {way: short_list(list(x.items()), 7) for way, x in totals.items()},
                "sectors": [{"name": s, "required": x.required_musd, "funded": x.funded_musd, "pct": x.funded_pct} for s, x in f.drop(index="Total").sort_values("funded_pct").iterrows()],
                "quoted": hf.astype(object).where(hf.notna(), "").to_dict("index")},
    }
    return n


def short_list(rows: list, keep: int) -> list[dict]:
    """The largest `keep` rows, and the rest as "Other"."""
    rows = sorted(rows, key=lambda x: -x[1])
    return [{"name": a, "value": b} for a, b in rows[:keep]] + [{"name": "Other", "value": sum(b for _, b in rows[keep:])}]


def sectors(n: dict, least: float = 40) -> list[dict]:
    """Sectors asking for at least `least` million dollars, lowest share first, with the short names from content/common.json."""
    names = json.loads((CONTENT / "common.json").read_text(encoding="utf-8"))["sector_names"]
    return [{**s, "name": names.get(s["name"], s["name"])} for s in n["raw"]["sectors"] if s["required"] >= least]


# ---------------------------------------------------------------- maps
class Maps:
    """Inline-SVG maps. CSS classes (tokens.css) give every fill and line its colour."""

    def __init__(self):
        self.gov = pyogrio.read_dataframe(BASE, layer="governorates").to_crs(UTM).set_index("name").geometry
        self.near = pyogrio.read_dataframe(BASE, layer="neighbours").to_crs(UTM).set_index("name").geometry.map(make_valid)
        t = pd.read_csv(TAB / "governorate_totals.csv")
        self.uncovered = set(t[~t.covered & (t.direction == "into")].governorate)
        self.country = make_valid(self.gov.union_all().buffer(300).buffer(-300).simplify(2500))

    @staticmethod
    def _polys(geom):
        for p in ([geom] if isinstance(geom, Polygon) else getattr(geom, "geoms", [])):
            if isinstance(p, MultiPolygon):
                yield from p.geoms
            elif isinstance(p, Polygon):
                yield p

    @classmethod
    def _path(cls, geom, view, tol: float, min_m2: float, tf, q: float) -> str:
        """Relative integer path in steps of q px (the caller scales the group by q)."""
        geom = make_valid(geom.simplify(tol)) if tol else geom
        if not view.contains(box(*geom.bounds)):
            geom = geom.intersection(view)
        out = []
        for poly in cls._polys(geom):
            if poly.area < min_m2:
                continue
            for ring in [poly.exterior, *[i for i in poly.interiors if Polygon(i).area >= min_m2]]:
                pts = [(round(a / q), round(b / q)) for a, b in (tf(x, y) for x, y in ring.coords[:-1])]
                keep = [pts[0]] + [b for a, b in zip(pts, pts[1:]) if a != b]
                if len(keep) > 2:
                    out.append(f"M{keep[0][0]} {keep[0][1]}l" + " ".join(f"{b[0] - a[0]} {b[1] - a[1]}" for a, b in zip(keep, keep[1:])) + "z")
        return "".join(out)

    @staticmethod
    def _lines(geom, view, tol: float, tf) -> str:
        """Outline of a polygon, clipped to the view without drawing the view's own edge."""
        g = geom.simplify(tol).boundary.intersection(view)
        parts = [g] if g.geom_type == "LineString" else list(getattr(g, "geoms", []))
        return "".join("M" + "L".join("{:.1f},{:.1f}".format(*tf(x, y)) for x, y in p.coords) for p in parts if p.geom_type == "LineString")

    @staticmethod
    def frame(w, h_, bbox):
        x0, y0, x1, y1 = gpd.GeoSeries([box(*bbox)], crs=WGS).to_crs(UTM).total_bounds
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        s = max((x1 - x0) / w, (y1 - y0) / h_)  # metres per px; the box is widened to fill w x h_
        return cx - s * w / 2, cy + s * h_ / 2, s

    @staticmethod
    def _pt(lon, lat):
        p = gpd.GeoSeries.from_xy([lon], [lat], crs=WGS).to_crs(UTM).iloc[0]
        return p.x, p.y

    def draw(self, w: int, h_: int, values=None, bbox=WEST, unit=1.0, suffix="", names=True, furniture=True, inset=False, live=False, km=100, detail=0.4, seas=True) -> Markup:
        """`values` = {governorate: number}: colours those governorates and writes the number (one colour each, so the size is read from the number, not the shade); `live` adds empty numbers for the page's script to fill."""
        values = values or {}
        x0, y1, s = self.frame(w, h_, bbox)
        tf = lambda x, y: ((x - x0) / s, (y1 - y) / s)  # noqa: E731
        view = box(x0, y1 - s * h_, x0 + s * w, y1)
        path = lambda g, t=detail: self._path(g, view, s * t, (s * 1.2) ** 2, tf, 0.1)  # noqa: E731
        T = lambda x, y, txt, cls, anchor="middle", size=11, attrs="": f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}" font-size="{size * unit:.1f}" {attrs}>{txt}</text>'  # noqa: E731
        o = [f'<svg class="map" viewBox="0 0 {w} {h_}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Map of governorates in western Yemen">',
             '<defs><pattern id="hatch" width="60" height="60" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="60" height="60" fill="#F1F1EF"/><rect width="14" height="60" fill="#D3D3D0"/></pattern></defs>', f'<rect class="m-sea" width="{w}" height="{h_}"/><g transform="scale(.1)">']
        o += [f'<path class="m-out" d="{path(g)}"/>' for g in self.near if g.intersects(view)]
        for name, g in self.gov.items():
            if g.intersects(view):
                o.append(f'<path class="m-gov {CLASS.get(name, "rest")}{" on" if name in values else " no" if name in self.uncovered else ""}" data-gov="{name}" d="{path(g)}"/>')
        o.append("</g>")
        if seas:
            for txt, lon, lat in [("RED SEA", 42.62, 13.72), ("GULF OF ADEN", 46.55, 12.72)] if bbox == WEST else []:
                x, y = tf(*self._pt(lon, lat))
                o.append(T(x, y, txt, "t-water", size=9))
        if names:
            for name, (lon, lat, anchor) in LABELS.items():
                x, y = tf(*self._pt(lon, lat))
                main = name in CLASS or name in values
                inv = " inv" if CLASS.get(name) == "taiz" and name in values else ""      # white on the dark blue
                if not main and not live and names != "all":
                    continue
                if name in SEA_LINES:
                    (ax, ay), (bx, by) = (tf(*self._pt(*p)) for p in SEA_LINES[name])
                    o.append(f'<path class="m-lead" d="M{ax:.1f},{ay:.1f}L{bx:.1f},{by:.1f}"/>')
                o.append(T(x, y, name, ("t-town" if main else "t-town dim") + inv, anchor, 11, f'data-name="{name}"'))
                if live or name in values:
                    o.append(T(x, y + 14.5 * unit, f"{values[name]:,.0f}{suffix}" if name in values else "", "t-num" + inv, anchor, 14, f'data-num="{name}"'))
        if furniture:
            L_ = km * 1000 / s
            bx, by = 12 * unit, h_ - 12 * unit
            o.append(f'<path class="m-scale" d="M{bx:.1f},{by - 4 * unit:.1f}V{by:.1f}H{bx + L_:.1f}V{by - 4 * unit:.1f}"/>' + T(bx + L_ / 2, by - 5 * unit, f"{km} km", "t-note", size=9.5))
        if inset:
            iw, ih = 128 * unit, 76 * unit
            px, py = w - iw - 8 * unit, 8 * unit
            a, b_, c, d = self.country.bounds
            si = max((c - a) / (iw - 10 * unit), (d - b_) / (ih - 10 * unit))
            ox, oy = px + (iw - (c - a) / si) / 2, py + (ih - (d - b_) / si) / 2
            ti = lambda x, y: (ox + (x - a) / si, oy + (d - y) / si)  # noqa: E731
            o.append(f'<rect class="m-inset" x="{px:.1f}" y="{py:.1f}" width="{iw:.1f}" height="{ih:.1f}"/>')
            o.append(f'<g transform="scale(.1)"><path class="m-whole" d="{self._path(self.country, box(*self.country.bounds).buffer(10), si * 0.5, (si * 2) ** 2, ti, 0.1)}"/></g>')
            (rx0, ry0), (rx1, ry1) = ti(view.bounds[0], view.bounds[3]), ti(view.bounds[2], view.bounds[1])
            rx0, ry1 = max(rx0, px), min(ry1, py + ih)
            o.append(f'<rect class="m-frame" x="{rx0:.1f}" y="{ry0:.1f}" width="{rx1 - rx0:.1f}" height="{ry1 - ry0:.1f}"/>' + T(px + iw * .70, py + ih * .52, "YEMEN", "t-adm", size=9))
        o.append("</svg>")
        return Markup("".join(o))


# ---------------------------------------------------------------- charts
def curve(weeks, w=720, h_=270, unit=1.0, upto=None, live=False) -> Markup:
    """Households displaced since 1 January, by date of displacement, one point a week. `upto` = index of the last week drawn."""
    ml, mr, mt, mb, top = 46 * unit, 14 * unit, 8 * unit, 24 * unit, 95000
    d0, d1 = pd.Timestamp("2026-01-01"), pd.Timestamp("2026-12-14")
    X = lambda d: ml + (pd.Timestamp(d) - d0).days / (d1 - d0).days * (w - ml - mr)  # noqa: E731
    Y = lambda v: mt + (top - v) / top * (h_ - mt - mb)  # noqa: E731
    o = [f'<svg class="chart" viewBox="0 0 {w} {h_}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Households displaced at least once since 1 January 2026, by week">']
    for v in range(0, 80001, 20000):
        o.append(f'<path class="{"axis" if v == 0 else "grid"}" d="M{ml:.0f},{Y(v):.1f}H{w - mr:.0f}"/><text class="t-axis" x="{ml - 6 * unit:.0f}" y="{Y(v) + 4 * unit:.1f}" text-anchor="end" font-size="{11 * unit}">{v:,}</text>')
    for m in range(1, 13):
        x = X(f"2026-{m:02}-01")
        if w / unit < 500 and m % 2 == 0:
            continue
        o.append(f'<path class="axis" d="M{x:.1f},{Y(0):.1f}v{4 * unit}"/><text class="t-axis" x="{x + 2 * unit:.1f}" y="{Y(0) + 17 * unit:.1f}" font-size="{11 * unit}">{MONTHS[m - 1][:3]}</text>')
    part = weeks[:len(weeks) if upto is None else upto + 1]
    pts = [(ml, Y(0))] + [(X(x["end"]), Y(x["total"])) for x in part]
    P = lambda a: "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in a)  # noqa: E731
    o.append(f'<path class="area" d="{P(pts)}L{pts[-1][0]:.1f},{Y(0):.1f}Z"/>')
    turn = next(i for i, x in enumerate(weeks) if x["end"] == TURN) + 1            # +1: the first point is 1 January
    o.append(f'<path class="line" stroke-width="{2.6 * unit}" d="{P(pts)}"/>')
    if len(pts) > turn:
        x, y = pts[turn]
        o.append(f'<path class="m-lead" d="M{x:.1f},{y - 6 * unit:.1f}V{Y(27000):.1f}"/><circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="{4 * unit}"/>')
        o.append(f'<text class="t-val" x="{x + 4 * unit:.1f}" y="{Y(27000) - 20 * unit:.1f}" text-anchor="end" font-size="{17 * unit}">{weeks[turn - 1]["total"]:,}</text><text class="t-note" x="{x + 4 * unit:.1f}" y="{Y(27000) - 5 * unit:.1f}" text-anchor="end" font-size="{11.5 * unit}">by {weeks[turn - 1]["day"]}</text>')
    if len(pts) > turn + 1:
        (x, y), last = pts[-1], part[-1]
        at = y - 24 * unit
        o.append(f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="{4.5 * unit}"/>')
        if len(pts) > turn + 3:
            o.append(f'<text class="t-val" x="{x + 5 * unit:.1f}" y="{at:.1f}" text-anchor="end" font-size="{21 * unit}">{last["total"]:,}</text><text class="t-note" x="{x + 5 * unit:.1f}" y="{at + 14 * unit:.1f}" text-anchor="end" font-size="{11.5 * unit}">by {last["day"]}</text>')
    if live:
        o[0] = o[0].replace("<svg ", f'<svg data-base="{Y(0):.1f}" data-at="{" ".join(f"{px:.1f},{py:.1f}" for px, py in pts[1:])}" ')
        o.append(f'<g class="now"><path class="cur"/><circle class="dot sel" r="{5 * unit}"/></g>')
        o.append(f'<rect class="curhit" x="{ml}" y="{mt}" width="{w - ml - mr}" height="{h_ - mt - mb}" fill="transparent"/>')
    o.append("</svg>")
    return Markup("".join(o))


def columns(weeks, way="into", w=720, h_=210, unit=1.0, upto=None, live=False, every=3) -> Markup:
    """Households displaced in each week, stacked by governorate."""
    ml, mr, mt, mb, top = 46 * unit, 14 * unit, 10 * unit, 24 * unit, 13000
    d0, d1 = pd.Timestamp(FIRST_COLUMN), pd.Timestamp(weeks[-1]["end"])
    slots = (d1 - d0).days // 7 + 1
    step = (w - ml - mr) / slots
    X = lambda d: ml + (pd.Timestamp(d) - d0).days / 7 * step  # noqa: E731
    H = lambda v: v / top * (h_ - mt - mb)  # noqa: E731
    base = h_ - mb
    o = [f'<svg class="chart" viewBox="0 0 {w} {h_}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Households displaced each week, by governorate">']
    for v in range(0, top, 4000):
        o.append(f'<path class="{"axis" if v == 0 else "grid"}" d="M{ml:.0f},{base - H(v):.1f}H{w - mr:.0f}"/><text class="t-axis" x="{ml - 6 * unit:.0f}" y="{base - H(v) + 4 * unit:.1f}" text-anchor="end" font-size="{11 * unit}">{v:,}</text>')
    for i in range(slots):
        d = d0 + pd.Timedelta(days=7 * i)
        if i % every == 0:
            o.append(f'<text class="t-axis" x="{X(d) + step / 2:.1f}" y="{base + 17 * unit:.1f}" text-anchor="middle" font-size="{11 * unit}">{d.day} {MONTHS[d.month - 1][:3]}</text>')
    for i, x in enumerate(weeks):
        if x["end"] < FIRST_COLUMN or (upto is not None and i > upto):
            continue
        y, body = base, ""
        order = [(g, x[way].get(g, 0), c) for g, c in CLASS.items()]
        order.append(("Other", x["week"] - sum(v for _, v, _ in order), "rest"))
        for g, v, c in order:
            if v > 0:
                y -= H(v)
                body += f'<rect class="{c}" x="{X(x["end"]) + step * .11:.1f}" y="{y:.1f}" width="{step * .78:.1f}" height="{H(v):.1f}"/>'
        hit = f'<rect class="hit" x="{X(x["end"]):.1f}" y="{mt}" width="{step:.1f}" height="{base - mt:.1f}"/>' if live else ""
        o.append(f'<g class="col" data-w="{i}"><title>{x["label"]}: {x["week"]:,} households</title>{hit}{body}</g>')
    o.append("</svg>")
    return Markup("".join(o))


# ---------------------------------------------------------------- templates
def render(template: str, content: str, **ctx) -> str:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(TEMPLATES), autoescape=True, trim_blocks=True,
                             lstrip_blocks=True, undefined=jinja2.StrictUndefined)
    n = ctx.setdefault("n", numbers())

    def fill(o):
        if isinstance(o, str):
            return env.from_string(o).render(n=n)
        if isinstance(o, list):
            return [fill(x) for x in o]
        return {a: fill(b) for a, b in o.items()} if isinstance(o, dict) else o

    c = {**json.loads((CONTENT / "common.json").read_text(encoding="utf-8")),
         **json.loads((CONTENT / f"{content}.json").read_text(encoding="utf-8"))}
    env.filters.update(r0=r, r100=h, r1000=k, nf=lambda v: f"{v:,.0f}")
    env.globals["css"] = lambda name: Markup((TEMPLATES / name).read_text(encoding="utf-8"))
    env.globals["span"] = lambda pair, f: _span(pair[0], pair[1], {"r0": r, "r100": h, "r1000": k}[f])
    return env.get_template(template).render(c=fill(c), **ctx)


def to_pdf(html: str, pdf: pathlib.Path) -> None:
    exe = next((b for b in BROWSERS if pathlib.Path(b).exists()), None)
    if exe is None:
        raise SystemExit("Edge or Chrome is needed to print the PDF (open the HTML and print to PDF by hand instead).")
    pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src, out = pathlib.Path(tmp) / "page.html", pathlib.Path(tmp) / "page.pdf"
        src.write_text(html, encoding="utf-8")
        subprocess.run([exe, *AS_ROOT, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                        f"--user-data-dir={tmp}/profile", f"--print-to-pdf={out}", src.as_uri()],
                       check=True, capture_output=True, timeout=180)
        # keep the title only: the browser also writes its version and the operating system into the file
        reader, writer = PdfReader(out), PdfWriter()
        writer.append(reader)
        writer.metadata = {"/Title": (reader.metadata or {}).get("/Title", "")}
        writer.write(pdf)


def to_png(pdf: pathlib.Path, pattern: str, dpi: int) -> int:
    """Render pages to `pattern` ('{i}' = page number); returns the page count."""
    import pypdfium2

    doc = pypdfium2.PdfDocument(pdf)
    for i in range(len(doc)):
        doc[i].render(scale=dpi / 72).to_pil().save(pattern.format(i=i + 1), dpi=(dpi, dpi))
    count = len(doc)
    doc.close()
    return count
