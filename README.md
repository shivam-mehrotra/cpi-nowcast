# CPI nowcast

Forecasts next month's US headline CPI before it is released, using only the data that was public on each forecast date.

Over 172 releases (June 2012 to November 2026), the forecast made 7 days ahead missed by **0.10 percentage points** on average. A naive forecast, the average of the last 12 monthly changes, missed by **0.21**.

![Nowcast against actual CPI](figures/nowcast_vs_actual.png)

## Why point-in-time data matters

CPI history gets revised. A backtest on today's numbers quietly uses information nobody had at the time. This one reads [ALFRED](https://alfred.stlouisfed.org/), FRED's archive of past data versions, and rebuilds what was known on each forecast date. The target is the first-release figure, not the revised one.

`tests/test_nowcast.py` checks this directly: it corrupts all future data and confirms the nowcast doesn't move.

## Method

The approach follows the published Cleveland Fed model (Knotek and Zaman):

1. **Core and food:** the average of their last 12 monthly changes.
2. **Gasoline:** a 60-month regression of gasoline CPI on weekly pump prices, with month-of-year effects.
3. **Headline:** a 24-month regression that combines the three.

## Results

Error is actual minus nowcast, in percentage points of monthly CPI.

| Days before release | Releases | Mean abs. error | Naive | Std. dev. of error |
|---:|---:|---:|---:|---:|
| 28 | 157 | 0.115 | 0.216 | 0.170 |
| 14 | 172 | 0.101 | 0.213 | 0.146 |
| 7 | 172 | 0.100 | 0.213 | 0.145 |
| 1 | 172 | 0.101 | 0.213 | 0.145 |

| Period (7 days before) | Releases | Mean abs. error | Std. dev. of error |
|---|---:|---:|---:|
| 2012–19 | 91 | 0.073 | 0.095 |
| 2020–22 | 36 | 0.179 | 0.231 |
| 2023–26 | 45 | 0.092 | 0.124 |

## Where it fails

- **Turning points in core.** Core is a trailing average, so the model can't see a break coming. It missed April 2021 by 0.65 points.
- **Errors aren't normal.** Excess kurtosis is about 3.5, so a normal distribution understates big misses.
- **The last two weeks add nothing.** Accuracy is the same 14 days out as 1 day out, because by then nearly all of the month's gasoline prices are known.
- **It isn't the Cleveland Fed's exact model.** It leaves out their use of Brent for days without pump prices and the autoregressive term on the gasoline residual. I haven't compared it with their published nowcasts.

October and November 2025 are missing because the backtest needs two consecutive monthly CPI figures, and October 2025's is absent from the data.

## Run it

```bash
pip install -r requirements.txt
export FRED_API_KEY=your_key     # free from FRED
python fetch.py                  # download data versions
python nowcast.py                # run the backtest
python make_figures.py
pytest
```

*This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis. Research only, not investment advice.*
