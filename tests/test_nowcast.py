"""Offline tests on made-up data: the point is that nothing from the future leaks in."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nowcast as nc

FAR = pd.Timestamp("2262-01-01")


def fake_inputs(seed=0):
    rng = np.random.default_rng(seed)
    months = pd.date_range("2005-01-01", "2020-12-01", freq="MS")
    weeks = pd.date_range("2004-12-06", "2021-02-01", freq="W-MON")
    gas = pd.Series(3 * np.exp(np.cumsum(rng.normal(0, .015, len(weeks)))), index=weeks)
    gm = gas.groupby(gas.index.to_period("M")).mean()
    dg = 100 * np.log(gm).diff().reindex(months.to_period("M")).fillna(0).to_numpy()
    core, food = rng.normal(.2, .05, len(months)), rng.normal(.2, .1, len(months))
    head = .8 * core + .15 * food + .04 * dg
    out = {}
    for sid, chg in (("CPIAUCSL", head), ("CPILFESL", core), ("CPIUFDSL", food), ("CUSR0000SETB01", dg)):
        out[sid] = pd.DataFrame(dict(date=months, value=100 * np.cumprod(1 + chg / 100),
                                     rs=months + pd.DateOffset(months=1, days=11), re=FAR))
    return out, gas


def test_asof_returns_the_version_current_that_day():
    d = pd.DataFrame(dict(date=pd.to_datetime(["2020-01-01"] * 2), value=[1.0, 2.0],
                          rs=pd.to_datetime(["2020-02-12", "2021-02-10"]),
                          re=[pd.Timestamp("2021-02-09"), FAR]))
    assert nc.asof(d, pd.Timestamp("2020-02-11")).empty
    assert nc.asof(d, pd.Timestamp("2020-06-01")).iloc[0] == 1.0
    assert nc.asof(d, pd.Timestamp("2021-02-10")).iloc[0] == 2.0


def test_target_is_the_next_unreleased_month():
    S, g = fake_inputs()
    assert nc.nowcast(S, g, pd.Timestamp("2019-06-01"))["target"] == pd.Timestamp("2019-05-01")
    assert nc.nowcast(S, g, pd.Timestamp("2019-06-12"))["target"] == pd.Timestamp("2019-06-01")


def test_future_data_cannot_change_a_nowcast():
    S, g = fake_inputs()
    t = pd.Timestamp("2019-06-05")
    before = nc.nowcast(S, g, t)["nowcast"]
    S2 = {k: v.assign(value=v.value.where(v.rs <= t, v.value * 5)) for k, v in S.items()}
    g2 = g.where(g.index <= t, g * 5)
    assert nc.nowcast(S2, g2, t)["nowcast"] == before


def test_past_data_does_change_it():
    S, g = fake_inputs()
    t = pd.Timestamp("2019-06-05")
    g2 = g.where(g.index != g[g.index <= t].index[-5], g * 1.3)
    assert nc.nowcast(S, g2, t)["nowcast"] != nc.nowcast(S, g, t)["nowcast"]


def test_beats_naive_when_gasoline_drives_headline():
    S, g = fake_inputs()
    ph = S["CPIAUCSL"].set_index("date").value.pct_change() * 100
    e, n = [], []
    for t in pd.date_range("2017-01-05", "2020-10-05", freq="MS") + pd.Timedelta(days=4):
        r = nc.nowcast(S, g, t)
        e.append(abs(ph[r["target"]] - r["nowcast"]))
        n.append(abs(ph[r["target"]] - r["naive"]))
    assert np.mean(e) < np.mean(n)
