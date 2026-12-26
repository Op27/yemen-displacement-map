"""Narrated video of displacement in Yemen (1080 x 1350, MP4) for LinkedIn, with a female and a male voice.

Input : content/common.json, content/video.json (words on screen and spoken), templates/video.html.j2,
        outputs/dashboard/index.html, tables and base.gpkg (see report_lib)
Output: outputs/linkedin/yemen_displacement_voice_female.mp4, ..._male.mp4, subtitles (.srt) for each, video_cover.png

The length of each scene follows the narration. The speech model runs on this computer (see video_lib).

Usage:
    python scripts/10_video.py [--draft]        --draft writes data/interim/video_sheet.png only, without speech
"""
import json
import math
import pathlib
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report_lib as R  # noqa: E402
import video_lib as V  # noqa: E402

OUT = R.ROOT / "outputs" / "linkedin"
VOICES = {"female": "af_heart", "male": "am_michael"}
WEEKS = ["2026-09-05", "2026-09-12", "2026-10-10", "2026-10-17", "2026-11-14", "2026-11-28", "2026-12-12"]      # last days of the weeks shown on the map
LEAST = {"cover": 5, "curve": 8, "weeks": 9, "needs": 6, "funding": 6, "end": 5}


def spoken(n) -> dict[str, bool]:
    """Figures spoken in content/video.json; the run stops when the data no longer supports the words."""
    w, total = n["raw"]["weeks"], n["raw"]["weeks"][-1]["total"]
    turn, peak = next(x for x in w if x["end"] == R.TURN), max(w, key=lambda x: x["week"])
    arrived = lambda a, b: {g: sum(x["into"].get(g, 0) for x in w if a <= x["end"] <= b) for g in R.CLASS}  # noqa: E731
    early, late = arrived("2026-08-08", "2026-10-10"), arrived("2026-10-17", "2026-12-12")
    share = {s["name"]: s["pct"] for s in n["raw"]["sectors"]}
    return {"about seventy-two thousand households": 71500 <= total < 72500, "For eight months, the line is almost flat": next(x for x in w if x["end"] == "2026-08-29")["total"] < .05 * total,
            "Then comes September": turn["total"] < .11 * total, "In the worst week alone, about twelve thousand households": 11500 <= peak["week"] < 12500 and "September" in peak["label"],
            "At first, Ta'iz had the most arrivals": early["Ta'iz"] > 2 * max(early["Lahj"], early["Aden"]), "From mid-October, more households reached Lahj and Aden": min(late["Lahj"], late["Aden"]) > 1.5 * late["Ta'iz"],
            "At six people per household": n["people"] == R.r(6 * total), "roughly four hundred and thirty thousand people": 425000 <= 6 * total < 435000,
            "For four in ten households, the need reported is shelter": 38 <= n["raw"]["needs"][0]["value"] < 42 and n["raw"]["needs"][0]["name"] == "Shelter",
            "shelter is only eleven percent funded": round(share["Shelter and NFI"]) == 11, "This is IOM's count, and it leaves out nine of Yemen's twenty-two governorates": len(n["raw"]["uncovered"]) == 9 and len(n["raw"]["uncovered"]) + len(n["raw"]["totals"]["into"]) == 22,
            "about a quarter": 24 <= float(n["funded_pct"]) < 27}


def draw(tmp, n):
    m, weeks = R.Maps(), n["raw"]["weeks"]
    turn = next(i for i, x in enumerate(weeks) if x["end"] == R.TURN)
    steps = [turn, *range(turn + 1, len(weeks))]                       # the curve grows week by week after 5 September
    shown = [i for i, x in enumerate(weeks) if x["end"] in WEEKS]
    assert len(shown) == len(WEEKS)
    curve = lambda i: R.curve(weeks, 1012, 940, unit=2.0, upto=i)  # noqa: E731
    pages = {"cover": 1, "curve": len(steps), "weeks": len(shown), "needs": 2, "funding": 2, "end": 1}
    maps = {"cover": m.draw(1080, 860, n["raw"]["totals"]["into"], unit=2.0, furniture=False, inset=True),
            "weeks": [m.draw(1080, 640, {g: v for g, v in weeks[i]["into"].items() if v >= weeks[i]["week"] / 100}, bbox=(42.0, 12.3, 46.4, 14.8), unit=2.3, furniture=False) for i in shown]}
    pdf = pathlib.Path(tmp) / "frames.pdf"
    R.to_pdf(R.render("video.html.j2", "video", n=n, maps=maps, curves=[curve(i) for i in steps], weeks=[weeks[i] for i in shown], sectors=R.sectors(n),
                      columns=[R.columns(weeks, "into", 1012, 330, unit=2.0, upto=i, every=6) for i in shown], shot=V.screenshot(R.ROOT / "outputs" / "dashboard" / "index.html", R.BROWSERS, (1000, 902))), pdf)
    count = R.to_png(pdf, f"{tmp}/f{{i}}.png", 96)
    assert count == sum(pages.values()), f"{count} pages instead of {sum(pages.values())}: a scene runs over its page"
    return pages, [np.asarray(Image.open(f"{tmp}/f{i + 1}.png").convert("RGB").resize((V.W, V.H))) for i in range(count)]


def timeline(pages: dict[str, int], sec: dict[str, float]) -> list[tuple[int, float, float]]:
    """Which page is shown for how long: (page, seconds, change from the page before)."""
    first = dict(zip(pages, np.cumsum([0, *pages.values()])))
    t = [(first["cover"], sec["cover"], 0), (first["curve"], sec["curve"] * .4, V.SCENE)]
    grow = pages["curve"] - 1
    t += [(first["curve"] + i, .16, 0) for i in range(1, grow)] + [(first["curve"] + grow, sec["curve"] * .6 - .16 * (grow - 1), 0)]
    for scene, share in (("weeks", [.13, .17, .14, .14, .13, .12, .17]), ("needs", [.55, .45]), ("funding", [.5, .5])):
        assert abs(sum(share) - 1) < 1e-9 and len(share) == pages[scene]
        t += [(first[scene] + i, sec[scene] * x, V.STEP if i else V.SCENE) for i, x in enumerate(share)]
    return [*t, (first["end"], sec["end"], V.SCENE)]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    words = json.loads((R.CONTENT / "video.json").read_text(encoding="utf-8"))
    n = R.numbers()
    said = " ".join(x["say"] for x in words["scenes"].values())
    for phrase, holds in spoken(n).items():
        assert phrase in said and holds, f"spoken figure to check: '{phrase}'"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        counts, pages = draw(tmp, n)
    assert list(words["scenes"]) == list(counts) == list(LEAST), "content/video.json and this script list different scenes"
    c0 = 1 + counts["curve"]
    keep = [0, 1, 1 + counts["curve"] // 2, c0 - 1, *range(c0, len(pages))]
    cols = math.ceil(len(keep) / 2)
    sheet = Image.new("RGB", (cols * 440, 2 * 550), "#888")
    for j, i in enumerate(keep):
        sheet.paste(Image.fromarray(pages[i]).resize((432, 540), Image.LANCZOS), (j % cols * 440 + 4, j // cols * 550 + 5))
    (R.ROOT / "data" / "interim").mkdir(parents=True, exist_ok=True)
    sheet.save(R.ROOT / "data" / "interim" / "video_sheet.png")
    if "--draft" in sys.argv:
        raise SystemExit
    texts = [x["say"] for x in words["scenes"].values()]

    def make(kind):
        speech = V.speak(texts, VOICES[kind], words["say"])
        seconds = V.scene_seconds(speech, list(LEAST.values()))
        name = OUT / f"yemen_displacement_voice_{kind}.mp4"
        V.encode(name, pages, timeline(counts, dict(zip(counts, seconds))), speech, seconds)
        V.srt(name.with_suffix(".srt"), texts, speech, seconds)
        return f"{name.name}: " + " + ".join(f"{s:.1f}" for s in seconds) + f" = {sum(seconds):.1f} s"

    with ThreadPoolExecutor() as pool:
        print(*pool.map(make, VOICES), sep="\n")
    Image.fromarray(pages[0]).save(OUT / "video_cover.png")
