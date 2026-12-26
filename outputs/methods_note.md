# Methods note: displacement in Yemen, 2026

**Question.** When did the households that IOM tracked in Yemen in 2026 move, which governorates did they leave and reach, what do they need, how large is the displacement relative to the population, and how much of the response plan is funded?

**Area and period.** The southern areas of Yemen run by the Internationally Recognized Government, as covered by IOM's tracking, 1 January to 12 December 2026. This is not a national total.

## Data

| Theme | Source | Licence | Note |
|---|---|---|---|
| Displacement, reasons, needs | IOM DTM, Rapid Displacement Tracking, file of 6–12 December 2026 on HDX | CC BY | 12,512 rows since 1 January; key informants |
| Check of the totals | the summary texts of IOM's 48 weekly files | CC BY | first reports |
| Needs of the whole country | response plan 2026 and DG ECHO, on the DG ECHO page of 2 December 2026 | CC BY 4.0 | the response plan itself was not read |
| Risk of Famine | FEWS NET, November 2026; DG ECHO | attribution; CC BY 4.0 | a projection with a condition |
| Second count, 1–18 September | the Yemeni government's Executive Unit for the Management of Displaced Persons Camps, in a report by Anadolu Agency on ANews, 20 September 2026 | quoted with link | the Unit's own report was not read |
| Population | Yemen: Population Estimates 2025, Population Taskforce (CSO, UNFPA, IOM and OCHA), on HDX | CC BY | projected from the 2004 census; made for humanitarian planning |
| Funding | OCHA FTS, plan 1520, 26 December 2026 | attribution | money received plus transfers within the plan, less money moved out |
| Boundaries | geoBoundaries gbOpen (OpenStreetMap, 2017); Natural Earth | ODbL; public domain | differ in places from OCHA's own boundaries |

## Steps (scripts 01–10)

1. `01` fetches the open pages once and keeps them. The HDX page and file are saved by hand.
2. `02` reads IOM's weekly summaries. They serve as a check.
3. `03` reads the funding table and checks the page against the FTS interface.
4. `04` sums IOM's file by week of displacement, governorate, reason and need, and drops the districts. It stops if the file holds personal details, or if the sums differ from IOM's own governorate table or published summary.
5. `05` prepares the map layers.
6. `06` divides the households displaced into or within each governorate by its residents. Governorates that the tracking does not cover get no rate.
7. `09`, `08` and `10` build the dashboard, the A3 snapshot and the video.
8. `07` counts IOM's file a second time in another way and lists every figure with its source in `outputs/tables/numbers_check.csv`. It stops if a product shows a number that is not in the list.

## How to read the figures

- **Households come first.** In IOM's summaries, people equal households times six. The number of people is an estimate.
- **It counts movements, not people displaced today.** It does not show whether a household had moved before, or has since returned.
- **Weeks use the date of displacement.** They run from Sunday to Saturday, as in IOM's reports.
- **IOM's weekly summaries give lower numbers**, because reports come in late. Their first reports add up to 41,240 households; the file holds 71,967. On 5 September, IOM had reported 5,063 households; by date of displacement it was 7,308. For the same reason, the most recent weeks are likely to rise.
- **Arrivals include moves within a governorate.** That is 53% of the households.
- **Needs.** The file counts every household under exactly one need, so the shares are read as the main need. IOM's questionnaire was not read.
- **Rates per 1,000 residents** are a rough guide, not exact values. Residents are estimates for the whole governorate, while IOM's tracking covers only part of some governorates, so their true rates may be higher. About half of the moves stayed within a governorate, so the rate shows displacement into or within it, not newcomers.
- **Shelter need and shelter funding** have different areas: displaced households in the areas IOM covers, and the plan for the whole country.

## Limits

- **The total for the year has no second count.** FEWS NET quotes IOM, and the European Commission names no source.
- **There is a separate count for 1–18 September**, by the Yemeni government's Executive Unit (table below). The total, Ta'iz and Lahj are close. Aden is not: IOM's file has more than twice as many. The report does not say how the Unit counts, or whether the two share informants, so this is a comparison and not a confirmation. IOM's side includes reports that came in later.
- **The number of people depends on the household size.** The Unit reports 146,943 people in 21,583 families, almost seven per family. IOM's reports use six.
- **The data shows who counted, not who delivers aid.** Other organizations work in these areas too.
- IOM marks nine governorates as not covered: Al Mahwit, Amran, Dhamar, Hajjah, Ibb, Raymah, Sa'dah, Sana'a and Sana'a City. They are hatched on the maps and are not zero.
- About 15% of the households come from what the file calls "Other Tracking"; the rest from "Rapid Tracking". The difference is not explained in the file.
- The population estimates start from the census of 2004. They include people displaced before 2025, partly counted with IOM data, and not this year's displacement.
- Governorate boundaries differ in places from OCHA's own.

### Two counts, 1–18 September 2026, by governorate of arrival

| | Executive Unit, families | IOM's file, households |
|---|---|---|
| Total | 21,583 | 23,021 |
| Ta'iz | 11,534 | 11,365 |
| Lahj | 5,472 | 5,551 |
| Aden | 1,622 | 3,852 |
| Al Hodeidah (the Unit's figure is for part of it) | 1,471 | 943 |
| Abyan | 1,278 | 753 |
| Hadramawt | 110 | 180 |
| Al Maharah | 70 | 43 |
| Shabwah | 26 | 33 |
| Ma'rib | not listed | 185 |
| Ad Dali' | not listed | 116 |

## Neutrality and safety

Reasons are given as IOM records them. Governorate totals only: no districts, routes, front lines, areas of control, sites for displaced people or personal data. The famine text reports a risk stated by FEWS NET and the European Commission. It is not a finding that Famine is taking place.

Independent product based on open data; not a United Nations publication. Data retrieved 26 December 2026 (UTC).
