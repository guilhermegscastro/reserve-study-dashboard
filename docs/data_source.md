# Data source: `data/components.csv`

**Sample Waterfront Condominium**: a 48-row component inventory adapted from a
published *sample* reserve study report. The sample report says its unit costs are
illustrative and not for use in a real study. No real association is described,
and the source document is not in this repository.

## How it was transcribed

1. The inventory pages were read visually (they are images in the source).
2. Each yearly amount in the report's 30-year expenditure schedule equals
   `cost x 1.033^n` (the report uses 3.3% inflation), so the year of every event was
   computed from its amount.
3. Those events were summed by year and compared with the report's printed yearly
   totals: **all 31 years (0 to 30) match within $1 of rounding.**
4. `quantity x unit_cost` equals the printed phase cost on every row except
   line 3.040 (see notes in the CSV).
5. Running this model's replacement rule on the final CSV reproduces the report's
   spending in every year from 1 to 30.

## Decisions made during transcription (approved 2026-12-21)

| Issue | Decision |
|---|---|
| Lives printed as ranges ("8 to 12", "to 20", "varies") | Use the replacement interval shown in the report's own schedule (marked in `notes`) |
| 13 components with at most one event in 30 years (no interval visible) | Use the printed upper limit; wood floors (5.420) and masonry pavers (8.950) use 20 years so they agree with the schedule |
| Phased components (3.040, 3.820, 6.600) | Split into one row per phase, timing from the schedule |
| Reserve study update: printed life 2, but the schedule has one event | Life set to 30 so the model matches the schedule |
| Starting point | Year 0 = end of FY2025; year 1 = 2026; `years_left` = printed remaining life |

Columns `useful_life_printed` and `remaining_life_printed` keep the original
printed text so every change can be traced.

## Report-level values used as app defaults

| Value | Source value |
|---|---|
| Starting balance | $1,004,709 (projected reserve balance at end of FY2025) |
| Inflation | 3.3% |
| Interest | 2.7% |
| Contribution increase | 3.3% (the report's own plan uses about 3.3% from 2032 onward) |
