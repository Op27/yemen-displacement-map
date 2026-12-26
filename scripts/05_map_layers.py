"""Map layers: governorates of Yemen, their labels, and the countries around it.

Input : data/raw/yem_adm1.geojson (geoBoundaries gbOpen, OpenStreetMap 2017, ODbL), data/raw/ne_50m_admin_0_countries.zip (Natural Earth)
Output: data/processed/base.gpkg (not published: it holds OpenStreetMap data)

These lines differ in places from OCHA's own (COD-AB), which come through HDX.

Usage:
    python scripts/05_map_layers.py
"""
import importlib
import pathlib
import re
import sys
import unicodedata

import geopandas as gpd
from shapely.geometry import box

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT, UTM = ROOT / "data" / "processed" / "base.gpkg", "EPSG:32638"
ALSO = {"taizz": "Ta'iz", "adan": "Aden", "lahij": "Lahj", "alhudaydah": "Al Hodeidah", "hadhramaut": "Hadramawt", "addali": "Ad Dali'", "sana": "Sana'a", "almahrah": "Al Maharah"}

if __name__ == "__main__":
    names = {**importlib.import_module("02_iom_weekly").NAMES, **ALSO}
    g = gpd.read_file(ROOT / "data" / "raw" / "yem_adm1.geojson").to_crs(UTM)
    plain = lambda s: re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s.replace(" Governorate", "")).encode("ascii", "ignore").decode().lower())  # noqa: E731
    g["name"] = [names[plain(s)] for s in g["shapeName"]]
    g.loc[g["shapeName"] == "Sanʿaʾ", "name"] = "Sana'a City"
    assert g["name"].is_unique and len(g) == 22, sorted(g["name"])
    g["geometry"] = g.geometry.make_valid().simplify(250)
    g[["name", "geometry"]].to_file(OUT, layer="governorates", driver="GPKG")
    n = gpd.read_file(f"zip://{(ROOT / 'data' / 'raw' / 'ne_50m_admin_0_countries.zip').as_posix()}")
    n = n[n["ADM0_A3"] != "YEM"].clip(box(38, 8, 58, 22)).to_crs(UTM)
    n[["NAME", "geometry"]].rename(columns={"NAME": "name"}).to_file(OUT, layer="neighbours", driver="GPKG")
    print(sorted(g["name"]), "|", sorted(n["NAME"]))
    print((g.set_index("name").area / 1e6).round(0).to_dict())
