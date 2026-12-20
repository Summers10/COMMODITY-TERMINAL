# WINNIPEG COMMODITY TRADING

Research terminal for grains, oilseeds, softs, energy, and livestock. Every figure is taken from an official published source. A missing figure reads **not available**.

## Signal summary

The summary page is a rule-based board. Each cell is bullish, bearish, neutral, or a dash. The thresholds live in `config/signals.json` and are copied into `data/signals.json` when `scripts/build_signals.py` runs. The Rules block on the page is that same text.

| Rule | Threshold |
| --- | --- |
| Stocks/use percentile, every year on the sheet including the current year | the same rank the Fundamentals page prints. At or below the 33rd percentile bullish; at or above the 67th bearish. A stocks revision the other way makes the cell neutral. |
| Managed money, last 156 weeks | at or above the 85th percentile is extended long (bearish); at or below the 15th is extended short (bullish). |
| Money flow | both the 1-week and 4-week changes in managed-money net up, or both down. Mixed or zero is neutral. |
| Seasonal | average of the typed weekly scores for this calendar week and the next four, wrapping from December into January. +1 or higher is bullish, −1 or lower is bearish. The same scores are reused every year and do not expire. No typed score is a dash. |
| Colour | each cell on its own: bullish green, bearish red, neutral plain. The cell shows the figure only. A missing figure is a dash with no colour. No row total and no section score. |
| Demand | export commitment versus a year ago, the same percent the Exports page uses. At least +5% is bullish and at least −5% is bearish. Canola uses CGC exports versus a year ago with the same band. |
| Energy stocks | 3% versus the 5-year average. Gas uses the published WNGSR percent. Petroleum uses the computed percent. Energy has no seasonal column. |
| Energy week versus normal | 3 percentage points versus the same-week percent change of the prior five years. |
| Live cattle supply and marketings | Cattle on Feed printed percent of a year ago. At or below 98 is bullish and at or above 102 is bearish. |
| Feeder placements | the same printed percent, reversed: at or above 102 is bullish and at or below 98 is bearish. |
| Feeder supply outside feedlots | the percent printed in the January and July Cattle report. At or below 98 is bullish and at or above 102 is bearish. It stays current until 10 days after the next scheduled release. |

A cell older than its cadence (WASDE and AAFC 45 days, the monthly Cattle on Feed figures 45 days, the weekly feeds 14, weather 2) is a dash. The semiannual outside-feedlots figure stays until 10 days after the next January 31 or July 31. Seasonal scores are not on that clock. The summary lists each feed's as-of date, the last successful run, and whether it is OK or stale. `scripts/build_signals.py` runs after each fetch. Update the typed seasonal scores, and `SEASONALS_REVIEWED`, only when the chart itself changes.

## Pages

- Fundamentals opens first. The crop calendar, including the monthly seasonal scores, shares one panel with the CFTC COT chart and the weather for that commodity. The full CFTC table stays on the CFTC tab. One supply-and-demand table switches among World, the major exporters, and each origin. Demand sits underneath as tables only: export sales, and processing where one is published (soybean crush, soybean oil and meal, corn for ethanol). Canola demand switches among CGC weekly producer deliveries, domestic disappearance, Canada exports, visible stocks, and ABS monthly Australian canola exports. Canola can switch the Canada sheet between USDA and CGC. Canola crush stays on the CGC sheet. Vegoils shows the MPOB month-over-month table, one metric at a time.
- CFTC
- Data sits on the top right, immediately left of the dark/light toggle: the freshness table and the typed seasonal scores.

The Livestock sheet shows Cattle on Feed, Quarterly Hogs and Pigs, lean-hog and cattle seasonals, and CFTC positioning for live cattle, feeder cattle, and lean hogs.

## Secrets

Add these in the repository Actions secrets if the workflow should refresh that source. Nothing is committed.

| Secret | Used by |
| --- | --- |
| `EIA_API_KEY` | Not used. Energy and fuel ethanol are read from the public WPSR files. |
| `NASS_API_KEY` | Not used. Crush is read from the published NASS text files. |
| `FRED_API_KEY` | Not used. |

## Data

Each source has its own workflow in `.github/workflows`. A failure in one leaves the other files, and the Pages deploy, alone. A report that is not published yet (USDA answers the next WASDE URL with "not yet available") exits 0 from `scripts/not_released.py` and keeps the previous file. The commit script is `scripts/commit_fetch.sh`: it stages only that workflow's files, rebases and retries so two pushes do not collide, and rebuilds `data/signals.json` after a rebase. Pages deploys when a data commit lands. A push made with the workflow token does not start the deploy, so the fetch dispatches it.

| Workflow | When it runs (UTC) | Files |
| --- | --- | --- |
| Fetch PSD and WASDE | 17:20, 19:20, and 21:20 on the 8th–14th (12:20, 2:20, and 4:20 p.m. Eastern in winter); 17:20 on the 15th and 20th. Noon Eastern release. Later passes the same day cover the PSD file and a delayed or skipped GitHub cron slot. | `data/psd_data.json`, `data/wheat_class.json` |
| Fetch CFTC | 20:50, 21:15, and 22:30 Wednesday and Friday; 20:50 Thursday; 15:30 Saturday; 20:50 Monday; 15:30 Tuesday. Wednesday and Friday 3:30 p.m. Eastern release. | `data/cftc_data.json` |
| Fetch export sales | 13:45, 16:15, and 19:30 Thursday; 13:45 and 16:15 Friday; 13:45 Monday. Thursday 8:30 a.m. Eastern release. | `data/export_sales.json`, `data/export_sales_history.json` |
| Fetch weather | 11:15, 16:15, and 21:15 daily. | `data/weather_data.json`, `data/weather_normals.json` |
| Fetch EIA energy | 15:50, 17:20, and 20:45 Wednesday; 15:50 Thursday; 16:30 Monday; 18:30 Saturday. Wednesday 10:30 a.m. Eastern petroleum. | `data/energy.json` |
| Fetch CGC canola | 21:20 Thursday, 14:30 Friday, 16:30 Saturday, 15:30 Monday; 17:20 and 21:20 on the 15th–25th for AAFC. | `data/cgc.json`, `data/sd.json`, `data/aafc/` |
| Fetch cattle | 20:20 and 21:20 weekdays, 16:20 Friday, 18:20 Saturday, 16:30 Monday and Tuesday. Cattle on Feed is 3:00 p.m. Eastern. | `data/cattle.json` |
| Fetch hogs | 20:20 on the 20th–28th of March, June, September, and December; 16:20 Monday. Hogs and Pigs is 3:00 p.m. Eastern. | `data/hogs.json` |
| Fetch crush and ethanol | 15:50 and 18:30 Wednesday to Friday; 20:20 and 22:20 on the 1st–5th. EIA weekly ethanol, then the NASS month at 3:00 p.m. Eastern. | `data/processing.json` |
| Fetch crop progress | 21:20 Monday and 14:30 Tuesday for NASS; 16:30 Tuesday and Friday for Conab and FranceAgriMer. | `data/crop_progress.json` |
| Fetch production shares | 16:40 on the 15th–20th. NASS annual summary, StatCan, and Eurostat. | `data/region_shares.json` |
| Fetch yield model | 18:40 on the 8th–14th, after WASDE, and 18:20 Monday in season. | `data/yield_model.json` |
| Fetch MPOB palm | 04:50, 10:20, and 16:20 on the 10th–14th; 16:20 on the 15th. 12:30 Malaysia time is 04:30 UTC. | `data/palm.json` |
| Fetch prairie crop reports | 18:30 Tuesday, Thursday, and Friday; 21:30 Tuesday and Thursday. Saskatchewan, Alberta, and Manitoba canola yield. | `data/prairie_crop_reports.json` |
| Fetch ABS canola exports | 18:40 on the 8th–16th. | `data/abs_canola.json` |
