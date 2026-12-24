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

- Fundamentals opens first. The crop calendar, including the monthly seasonal scores, shares one panel with the CFTC COT chart. The full CFTC table stays on the CFTC tab. One supply-and-demand table switches among World, the major exporters, and each origin. Demand sits underneath as tables only: export sales, and processing where one is published (soybean crush, soybean oil and meal, corn for ethanol). Canola demand switches among CGC weekly producer deliveries, domestic disappearance, Canada exports, visible stocks, and ABS monthly Australian canola exports. Canola can switch the Canada sheet between USDA and CGC. Canola crush stays on the CGC sheet. Vegoils shows the MPOB month-over-month table, one metric at a time.
- CFTC
- Spreads shows ICE canola, CBOT corn, CBOT soybeans, Chicago SRW wheat, KC HRW wheat, Minneapolis spring wheat, soybean meal, soybean oil, oats, ICE Sugar #11, ICE cotton, ICE coffee, ICE cocoa, NYMEX WTI crude, NYMEX natural gas, NYMEX RBOB gasoline, NYMEX ULSD, CME live cattle, CME lean hogs and CME feeder cattle. Grain and oilseed markets list consecutive calendar spreads with full carry. Softs, energy and livestock list consecutive calendar spreads as nearby minus deferred. Prices come from the ADM delayed snapshot: SETTLE when it is populated, otherwise LAST. Interest is Bank of Canada prime for canola and SOFR for the US grain and oilseed markets, refreshed on the daily run. Storage rates sit in `config/spreads_assumptions.json`. Spread and curve history is built only from daily snapshots saved in `data/spreads/`. Nothing is backfilled.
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

GitHub cron is UTC. Where a source uses daylight saving, the first run is listed twice and `scripts/release_gate.py` skips the UTC slot that is still before the local first-run minute. Later retry runs are unchanged.

| Workflow | When it runs (UTC) | Files |
| --- | --- | --- |
| Fetch PSD and WASDE | First run 16:01 and 17:01 on the 8th–14th (12:01 p.m. Eastern). Retries 19:20 and 21:20. Noon Eastern WASDE. Later passes cover the PSD file and a delayed or skipped GitHub cron slot. | `data/psd_data.json`, `data/wheat_class.json` |
| Fetch CFTC | First run 19:31 and 20:31 Wednesday and Friday (3:31 p.m. Eastern). Retries 21:15 and 22:30 Wednesday and Friday; 19:31 and 20:31 Thursday and Monday; 15:30 Saturday and Tuesday. Wednesday and Friday 3:30 p.m. Eastern release. | `data/cftc_data.json` |
| Fetch export sales | First run 12:31 and 13:31 Thursday and Friday (8:31 a.m. Eastern). Retries 16:15 and 19:30 Thursday; 16:15 Friday; 13:45 Monday. Thursday 8:30 a.m. Eastern release. | `data/export_sales.json`, `data/export_sales_history.json` |
| Fetch weather | 11:15, 16:15, and 21:15 daily. Open-Meteo has no single official release clock. | `data/weather_data.json`, `data/weather_normals.json` |
| Fetch EIA energy | First petroleum run 14:31 and 15:31 Wednesday (10:31 a.m. Eastern). Retries 17:20 and 20:45 Wednesday. Thursday first gas run 14:31 and 15:31 (10:31 a.m. Eastern); holiday petroleum first run 16:01 and 17:01 (12:01 p.m. Eastern); retry 15:50 Thursday; 16:30 Monday; 18:30 Saturday. | `data/energy.json` |
| Fetch CGC canola | 21:20 Thursday, 14:30 Friday, 16:30 Saturday, 15:30 Monday; 17:20 and 21:20 on the 15th–25th for AAFC. CGC and AAFC do not publish a fixed clock time on the official pages. | `data/cgc.json`, `data/sd.json`, `data/aafc/` |
| Fetch cattle | First weekday run 19:01 and 20:01 (3:01 p.m. Eastern). Retries 21:20 weekdays, 16:20 Friday, 18:20 Saturday, 16:30 Monday and Tuesday. Cattle on Feed is 3:00 p.m. Eastern. | `data/cattle.json` |
| Fetch hogs | First run 19:01 and 20:01 on the 20th–28th of March, June, September, and December (3:01 p.m. Eastern). Retry 16:20 Monday. Hogs and Pigs is 3:00 p.m. Eastern; the calendar day moves. | `data/hogs.json` |
| Fetch crush and ethanol | Ethanol first run 14:31 and 15:31 Wednesday (10:31 a.m. Eastern). Retries 15:50 Thursday and Friday; 18:30 Wednesday to Friday. NASS first run 19:01 and 20:01 on the 1st–5th (3:01 p.m. Eastern); retry 22:20. | `data/processing.json` |
| Fetch production shares | January first run 16:01 and 17:01 on the 8th–14th (12:01 p.m. Eastern) for the NASS annual summary. Retry 16:40 on the 15th–20th. StatCan and Eurostat dates are not a fixed monthly clock. | `data/region_shares.json` |
| Fetch MPOB palm | 04:31, 10:20, and 16:20 on the 10th–14th; 16:20 on the 15th. 12:30 Malaysia time is 04:30 UTC. Malaysia does not use daylight saving. | `data/palm.json` |
| Fetch ABS canola exports | 18:40 on the 8th–16th. The detailed catalogue file this workflow reads is updated after the ABS 11:30 a.m. Canberra publication, and that catalogue time is not fixed. | `data/abs_canola.json` |
| Fetch spreads | First run 18:21 and 19:21 weekdays (2:21 p.m. Eastern). Retries 20:21, 21:21 and 22:21 weekdays; 14:30 Saturday. Settlement is 2:15 p.m. Eastern; the cash session closes at 2:20 p.m. Eastern. | `data/spreads.json`, `data/spreads/` |
| Check spreads storage | 15:40 UTC on the first Monday of the month (days 1–7). Commits only when the assumptions file changed. A failed source keeps the last saved rate. | `config/spreads_assumptions.json` |
