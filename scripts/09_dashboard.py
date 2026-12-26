"""Interactive dashboard as one self-contained HTML file (no server, no external requests).

Input : content/common.json, content/dashboard.json, templates/dashboard.html.j2, tables and base.gpkg (see report_lib)
Output: outputs/dashboard/index.html, docs/index.html (the copy GitHub Pages would serve)

The page carries a Content-Security-Policy that blocks every network request, form and foreign script;
only the one inline script, identified by its SHA-256, may run.

Usage:
    python scripts/09_dashboard.py
"""
import base64
import hashlib
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report_lib as R  # noqa: E402

OUT = R.ROOT / "outputs" / "dashboard" / "index.html"
PAGES = R.ROOT / "docs"
CSP = ("default-src 'none'; script-src 'sha256-{}'; style-src 'unsafe-inline'; img-src data:; "
       "base-uri 'none'; form-action 'none'")
START = "2026-08-29"      # autoplay begins a week before the sharp rise

if __name__ == "__main__":
    n = R.numbers()
    weeks = n["raw"]["weeks"]
    # each chart is drawn twice, for wide and for narrow screens; the style sheet shows one of them
    curve = {"wide": R.curve(weeks, 720, 296, live=True), "slim": R.curve(weeks, 360, 230, live=True)}
    cols = {way: {"wide": R.columns(weeks, way, 720, 246, live=True), "slim": R.columns(weeks, way, 360, 210, live=True, every=6)} for way in ("into", "from")}
    titles = {way: t.replace("{{ n.peak_week }}", n["peak_week"]) for way, t in json.loads((R.CONTENT / "dashboard.json").read_text(encoding="utf-8"))["weekly"]["title"].items()}
    data = {"weeks": [{k: x[k] for k in ("label", "week", "into", "from")} for x in weeks], "classes": R.CLASS, "titles": titles,
            "first": next(i for i, x in enumerate(weeks) if x["end"] == START), "top": {way: max(max(x[way].values()) for x in weeks) for way in ("into", "from")}}
    html = R.render("dashboard.html.j2", "dashboard", n=n, curve=curve, cols=cols,
                    map=R.Maps().draw(470, 350, live=True, inset=True), sectors=R.sectors(n), classes=R.CLASS, data=data, csp="CSP-PLACEHOLDER")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(scripts) == 1, "the policy covers exactly one inline script"
    html = html.replace("CSP-PLACEHOLDER", CSP.format(base64.b64encode(hashlib.sha256(scripts[0].encode("utf-8")).digest()).decode()))
    # links the reader can click are fine; anything the page would load by itself is not
    loads = re.findall(r'(?:src\s*=\s*["\']?|url\(["\']?|@import\s+["\']?|<link[^>]+href\s*=\s*["\']?)https?://[^"\')\s]+', html)
    assert not loads, f"the page loads external files: {loads}"
    for path in (OUT, PAGES / "index.html"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8", newline="\n")
    (PAGES / ".nojekyll").touch()
    print(f"dashboard written, {len(html) / 1e3:.0f} KB")
