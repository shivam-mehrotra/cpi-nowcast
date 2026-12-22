"""Download the nowcast inputs, AS KNOWN AT THE TIME.

    export FRED_API_KEY=...          # free: https://fred.stlouisfed.org/docs/api/api_key.html
    python fetch.py                  # writes data/alfred/*.csv

ALFRED (FRED's archive of past data versions) for the CPI series, so a backtest month only sees the numbers that
were published by then -- no later revisions:
    CPIAUCSL         CPI all items, SA            (headline; the target is its first-release MoM)
    CPILFESL         CPI less food and energy, SA (core)
    CPIUFDSL         CPI food, SA
    CUSR0000SETB01   CPI gasoline (all types), SA
Current values only (barely revised):
    GASREGW          weekly US regular retail gasoline, $/gal (EIA)
Each CSV: date (observation month/day), value, realtime_start, realtime_end (the period that version was current).
The key is read from the FRED_API_KEY environment variable and never printed.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd
import requests

OUT = Path(__file__).resolve().parent / "data" / "alfred"
URL = "https://api.stlouisfed.org/fred/series/observations"
VINTAGED = ["CPIAUCSL", "CPILFESL", "CPIUFDSL", "CUSR0000SETB01"]
CURRENT = ["GASREGW"]


def get(params):
    for k in range(6):
        try:
            r = requests.get(URL, params=params, timeout=60)
            if r.status_code == 429:
                time.sleep(5 * (k + 1))
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            err = type(e).__name__
            time.sleep(3 * (k + 1))
    raise SystemExit(f"FRED request failed ({err}) for {params.get('series_id')}")


def fetch(sid, key, vintages):
    rows, off = [], 0
    while True:
        p = dict(series_id=sid, api_key=key, file_type="json", observation_start="1995-01-01", limit=100000, offset=off)
        if vintages:
            p.update(realtime_start="1998-01-01", realtime_end="9999-12-31")
        j = get(p)
        obs = j.get("observations", [])
        rows += obs
        off += len(obs)
        if len(obs) < 100000:
            break
    d = pd.DataFrame(rows)[["date", "value", "realtime_start", "realtime_end"]]
    d["value"] = pd.to_numeric(d.value, errors="coerce")
    return d.dropna(subset=["value"])


def main():
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        raise SystemExit("set FRED_API_KEY first (free key from FRED)")
    OUT.mkdir(parents=True, exist_ok=True)
    for sid in VINTAGED + CURRENT:
        d = fetch(sid, key, sid in VINTAGED)
        d.to_csv(OUT / f"{sid}.csv", index=False)
        nv = d.realtime_start.nunique()
        print(f"  {sid:<15} {len(d):>8,} rows  obs {d.date.min()} -> {d.date.max()}  versions {nv:,}", flush=True)
    print(f"\nwritten to {OUT}")


if __name__ == "__main__":
    main()
