# Displacement in Yemen, 2026

**[Open the dashboard](https://op27.github.io/yemen-displacement-map/)**

When did people move, where to, and what do they need? This project reads the displacement data that IOM publishes for Yemen and sets it next to population, humanitarian need and funding.

![Situation snapshot](outputs/maps/snapshot_a3_preview.png)

## Key results

| | Value | Source |
|---|---|---|
| Households displaced at least once, 1 January–12 December 2026 | 71,967 | IOM DTM |
| People, at six per household | ~432,000 (estimate) | IOM DTM |
| Displaced after 5 September | 90% | derived from IOM DTM |
| Worst week, 6–12 September | 12,290 households | derived from IOM DTM |
| Moved into or within Ta'iz, Lahj and Aden | 25,684, 18,525 and 16,862 households | IOM DTM |
| Displaced into or within, per 1,000 residents | Lahj 16, Aden 14, Ta'iz 7 households | derived from IOM DTM and the 2025 population estimates |
| Need reported most | shelter, 41% of the households | derived from IOM DTM |
| Response plan 2026 funded | 25.9% of $2.16 billion | OCHA FTS, 26 December 2026 |
| Shelter sector funded | 10.9% of $152 million | OCHA FTS, 26 December 2026 |

This is not a national total. IOM's tracking covers only the southern areas run by the Internationally Recognized Government. Figures and sources: [`numbers_check.csv`](outputs/tables/numbers_check.csv). Method and limits: [`methods_note.md`](outputs/methods_note.md).

## What is here

- `docs/index.html`: the dashboard, one self-contained file that makes no network requests
- `outputs/maps/`: A3 snapshot (PDF and PNG)
- `outputs/tables/`: households by week, governorate, reason and need; households per 1,000 residents; a second count for 1–18 September; funding; numbers check. `households_by_week.csv` and `governorates_by_week.csv` hold the first reports from IOM's weekly summaries. They are lower than the later file and serve only as a check
- `scripts/`: the processing steps
- `templates/` and `content/`: design and text, kept apart from the numbers
- `data/processed/`: figures quoted from other publishers, each with its source
- `data/manifest.csv`: every source, with licence and link (raw data is not included)

## Reproduce

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Run the scripts in this order: `01`, `02`, `03`, `04`, `05`, `06`, `09`, `08`, `07`, `10`. No account is needed. `01` fetches the open pages once and never touches HDX. `05` makes the map layers. The PDF is printed with an installed Edge or Chrome.

**Data to save by hand.** Save the [HDX dataset page](https://data.humdata.org/dataset/yemendisplacement-daily-tracking-idps-returnees-iom-dtm_2026) as `data/raw/hdx_iom_page.html`, and its newest weekly file in `data/source/`. Each file holds all rows since 1 January, so only the newest is needed. The [population estimates](https://data.humdata.org/dataset/yemen-population-estimates) go in the same folder. Without these files, `02`, `04` and `06` stop and the tables in `outputs/tables/` are used as they are; `07` still looks for numbers without a source, but keeps its table.

The narrated video (`10`) also needs a speech model that runs on your own computer: [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (MIT; model Apache 2.0). The video itself is not included. Set `KOKORO_HOME` to a folder that holds its Python environment (`.venv`) and the two model files (`model/`).

## Responsible use

- Public data only, at governorate level.
- Causes are described as each source describes them. This project takes no position.
- No front lines, areas of control, military sites, routes, sites for displaced people or personal data.
- The boundaries and names shown do not imply official endorsement or acceptance.

This is a personal project. It is not a United Nations publication. It was built with an AI coding assistant (Claude Code).

## Licences

Code: [MIT](LICENSE). Data and maps: see [LICENSE-DATA.md](LICENSE-DATA.md).
