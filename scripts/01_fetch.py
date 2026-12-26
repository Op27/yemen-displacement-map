"""Download the open sources that allow automated access, once each, and keep them.

Output: data/raw/ (not published)
  fts_plans_2026.json, fts_flow.json, fts_plan.html      OCHA Financial Tracking Service
  yem_adm1.geojson                                       geoBoundaries gbOpen, Yemen ADM1 (OpenStreetMap, ODbL)
  ne_50m_admin_0_countries.zip                           Natural Earth (public domain)
  echo_yem.html, fews_nov.html                           pages of the European Commission and FEWS NET with quoted figures
  anews_sep20.html                                       news report with the count of the government's Executive Unit

Not downloaded here: the IOM page and files on HDX, whose robots.txt asks automated clients to stay away.
Save the dataset page by hand as data/raw/hdx_iom_page.html, and the newest weekly file into data/source/.

A file that exists is not fetched again; delete it to refresh. The run stops at the first refusal.

Usage:
    python scripts/01_fetch.py
"""
import pathlib
import time

import requests

RAW = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw"
GB = "https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/YEM/ADM1/geoBoundaries-YEM-ADM1.geojson"
FILES = {
    "fts_plans_2026.json": "https://api.hpc.tools/v2/public/plan/year/2026",
    "fts_flow.json": "https://api.hpc.tools/v1/public/fts/flow?year=2026&groupby=plan",
    "fts_plan.html": "https://fts.unocha.org/plans/1520/summary",
    "yem_adm1.geojson": GB,
    "ne_50m_admin_0_countries.zip": "https://naciscdn.org/naturalearth/50m/cultural/ne_50m_admin_0_countries.zip",
    "echo_yem.html": "https://civil-protection-humanitarian-aid.ec.europa.eu/where/middle-east-and-northern-africa/yemen_en",
    "fews_nov.html": "https://fews.net/middle-east-and-europe/yemen/key-message-update/november-2026",
    "anews_sep20.html": "https://www.anews.com.tr/middle-east/2026/09/20/nearly-147000-yemenis-displaced-in-september-amid-escalating-fighting-government-says",
}

if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        if (RAW / name).exists():
            print("kept   ", name)
            continue
        r = requests.get(url, timeout=60)
        if r.status_code != 200:
            raise SystemExit(f"{url} answered {r.status_code}: stop and look for the reason, do not retry")
        (RAW / name).write_bytes(r.content)
        print("fetched", name, len(r.content))
        time.sleep(5)
