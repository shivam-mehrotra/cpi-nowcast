"""Rebuild a Cleveland-Fed-style headline CPI MoM nowcast on as-of-then data, and measure its errors.

    python nowcast.py                    # reads data/alfred/*.csv (from fetch.py); writes results/backtest.csv
    python nowcast.py --since 2015-01

Method (Knotek & Zaman / Cleveland Fed, as published), run as of each forecast date d, using ONLY the data versions
current at d (ALFRED realtime ranges) -- the target is the next CPI month to be released after d:
  core    = average of the last 12 monthly % changes of core CPI known at d
  food    = average of the last 12 monthly % changes of food CPI known at d
  gasoline CPI MoM = regression (last 60 months known at d) of gasoline CPI % change on the % change of the monthly
            average retail gas price (EIA weekly) + month-of-year dummies (seasonal adjustment).  The target month's
            average uses the weeks published by d; missing weeks = the last published week (Cleveland uses Brent for
            the rest of the month -- not done here, so early-month forecasts are rougher than theirs).
  headline = regression (last 24 months known at d) of headline % change on core, food and gasoline % changes, applied
            to the three component nowcasts.
  Not replicated: the AR term on the gasoline residual, Brent for unobserved days.  Production code isn't public, so
  this is a close copy, not their exact number.

Actual = FIRST-RELEASE headline MoM (the vintage published on release day)
(BLS publishes it rounded to 0.1).  Horizons: 28, 14, 7, 1 days before release.  Benchmark: 'naive' = average of the last 12 headline
MoM changes (shows how much the gasoline/component work adds).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
A = ROOT / "data" / "alfred"
H = (28, 14, 7, 1)


def load(sid):
    d = pd.read_csv(A / f"{sid}.csv")
    d["date"] = pd.to_datetime(d.date)
    d["rs"] = pd.to_datetime(d.realtime_start)
    d["re"] = pd.to_datetime(d.realtime_end.replace("9999-12-31", "2262-01-01"))
    return d


def asof(d, t):
    v = d[(d.rs <= t) & (d.re >= t)]
    return v.set_index("date").value.sort_index()


def pct(s):
    return 100 * s.pct_change().dropna()


def ols(y, X):
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    return b


def gas_monthly(g, t):
    """monthly average retail price using weeks published by t (EIA weekly date = the Monday; out the same day)"""
    w = g[g.index <= t]
    return w.groupby(w.index.to_period("M")).mean()


def nowcast(series, g, t):
    hd, cr, fd, gs = (asof(series[k], t) for k in ("CPIAUCSL", "CPILFESL", "CPIUFDSL", "CUSR0000SETB01"))
    if min(len(hd), len(cr), len(fd), len(gs)) < 80:
        return None
    L = min(hd.index.max(), cr.index.max(), fd.index.max(), gs.index.max())
    m = L + pd.offsets.MonthBegin(1)
    ph, pc, pf, pg = (pct(s[s.index <= L]) for s in (hd, cr, fd, gs))
    core, food = pc.iloc[-12:].mean(), pf.iloc[-12:].mean()
    # gasoline CPI from retail prices
    gm = gas_monthly(g, t)
    mp, Lp = m.to_period("M"), L.to_period("M")
    if mp not in gm.index:                                   # no week of the target month yet: carry the last week
        gm.loc[mp] = g[g.index <= t].iloc[-1]
    gm = gm.sort_index()
    gx = 100 * np.log(gm).diff().dropna()
    yy = pg.copy()
    yy.index = yy.index.to_period("M")
    j = yy.index.intersection(gx.index)
    j = j[j <= Lp][-60:]
    dm = lambda idx: np.array([[1.0 if p.month == k else 0.0 for k in range(2, 13)] for p in idx])
    X = np.column_stack([np.ones(len(j)), gx.loc[j].to_numpy(), dm(j)])
    b = ols(yy.loc[j].to_numpy(), X)
    gas = float(np.r_[1.0, gx.loc[mp], dm([mp])[0]] @ b)
    # combine
    k = ph.index.intersection(pc.index).intersection(pf.index).intersection(pg.index)[-24:]
    Xc = np.column_stack([np.ones(len(k)), pc.loc[k], pf.loc[k], pg.loc[k]])
    bc = ols(ph.loc[k].to_numpy(), Xc)
    head = float(np.r_[1.0, core, food, gas] @ bc)
    return dict(target=m, last_known=L, core=core, food=food, gas=gas, gas_px_chg=float(gx.loc[mp]),
                nowcast=head, naive=float(ph.iloc[-12:].mean()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2012-06")
    o = ap.parse_args()
    S = {k: load(k) for k in ("CPIAUCSL", "CPILFESL", "CPIUFDSL", "CUSR0000SETB01")}
    g = pd.read_csv(A / "GASREGW.csv", parse_dates=["date"]).set_index("date").value.sort_index()
    hd = S["CPIAUCSL"]
    rel = hd.groupby("date").rs.min()                        # first publication of each month = its release date
    rel = rel[rel.index >= pd.Timestamp(o.since)]
    rel = rel[rel > pd.Timestamp("1998-01-02")]
    rows = []
    for mth, rd in rel.items():
        v = asof(hd, rd)                                     # release-day vintage
        prev = mth - pd.offsets.MonthBegin(1)
        if prev not in v.index or mth not in v.index:
            continue
        actual = 100 * (v[mth] / v[prev] - 1)
        for h in H:
            t = rd - pd.Timedelta(days=h)
            r = nowcast(S, g, t)
            if r is None or r["target"] != mth:
                continue                                     # forecast date before the previous month's release
            r.update(h=h, fdate=t.date(), release=rd.date(), actual=actual, actual_r=round(actual + 1e-9, 1))
            rows.append(r)
    B = pd.DataFrame(rows)
    B["err"] = B.actual - B.nowcast
    B["err_naive"] = B.actual - B.naive
    (ROOT / "results").mkdir(exist_ok=True)
    B.to_csv(ROOT / "results" / "backtest.csv", index=False, float_format="%.6f")
    print(f"targets {B.target.min():%Y-%m} -> {B.target.max():%Y-%m}  ({B.target.nunique()} months)\n")
    print("ERRORS (actual first-release MoM - nowcast), percentage points")
    print(" horizon   n    mean     sd    MAE   |err|<=0.05  |err|<=0.10  p05    p95    kurt   naive_sd  naive_MAE")
    for h in H:
        e = B[B.h == h]
        if e.empty:
            continue
        x = e.err
        print(f"  {h:>3}d  {len(e):>4}  {x.mean():+.3f}  {x.std():.3f}  {x.abs().mean():.3f}     {100 * (x.abs() <= .05).mean():4.0f}%"
              f"        {100 * (x.abs() <= .10).mean():4.0f}%     {x.quantile(.05):+.2f}  {x.quantile(.95):+.2f}  "
              f"{x.kurt():5.2f}   {e.err_naive.std():.3f}    {e.err_naive.abs().mean():.3f}")
    print("\nby era, 7 days before release (sd / MAE):")
    e7 = B[B.h == 7].copy()
    e7["era"] = pd.cut(e7.target.dt.year, [2011, 2019, 2022, 2030], labels=["2012-19", "2020-22", "2023-26"])
    print(e7.groupby("era", observed=True).err.agg(n="size", mean="mean", sd="std", mae=lambda x: x.abs().mean()).round(3).to_string())
    print("\nlast 12 months, 7 days before release:")
    print(e7.tail(12)[["target", "release", "core", "food", "gas", "nowcast", "actual", "actual_r", "err"]]
          .assign(target=lambda d: d.target.dt.strftime("%Y-%m")).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
