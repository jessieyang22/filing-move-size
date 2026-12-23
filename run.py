"""End to end. Pull 8-Ks and prices, score each filing, write results/.

    .venv/bin/python run.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from fms import events, fetch

ROOT = Path(__file__).resolve().parent
START, END = "2024-01-01", "2026-12-01"   # filings window
PX_START = "2023-08-01"                    # room for the 60-day lookback


def main() -> None:
    tickers = [t.strip() for t in (ROOT / "tickers.txt").read_text().split() if t.strip()]
    ciks = fetch.cik_map()
    filings, missing = [], []
    for t in tickers:
        cik = ciks.get(t.replace(".", "-")) or ciks.get(t)
        if cik is None:
            missing.append(t)
            continue
        filings += fetch.eight_ks(t, cik, START)
    fdf = pd.DataFrame(filings)
    fdf = fdf[fdf.filingDate < END]
    px = fetch.prices(sorted(set(tickers) - set(missing)) + ["SPY"], PX_START, END)
    z = events.scaled_moves(px)
    ev = events.build_events(fdf, z)
    tab = events.item_table(ev)
    base = events.baseline(z, ev, START)

    (ROOT / "results").mkdir(exist_ok=True)
    tab.to_csv(ROOT / "results" / "by_item.csv", index=False)
    # Event rows hold only derived scores, no raw prices.
    ev.round({"z": 3}).to_csv(ROOT / "data" / "events.csv", index=False)

    rows = {r.item: r for r in tab.itertuples()}
    n_earn_day_drop = int((~ev["items"].map(lambda s: "2.02" in events.parse_items(s)) & ev.earnings_day).sum())
    non_earn = ev[~ev.earnings_day].drop_duplicates(["ticker", "event_day"])
    summary = {
        "window_start": START,
        "window_end": END,
        "tickers_attempted": len(tickers),
        "tickers_scored": int(ev.ticker.nunique()),
        "tickers_missing": missing,
        "filings_8k": int(len(fdf)),
        "filings_scored": int(len(ev)),
        "filings_on_earnings_days_not_202": n_earn_day_drop,
        "baseline_days": base["n"],
        "baseline_pct_over_2sd": base["pct_over_2sd"],
        "baseline_median_z": base["median_z"],
        "non_earnings_event_days": int(len(non_earn)),
        "non_earnings_pct_over_2sd": round(100 * float((non_earn.z > 2).mean()), 1),
        "items_reported": int(len(tab)),
        "items_ci_above_baseline": int((tab.ci_low > base["pct_over_2sd"]).sum()),
    }
    for it, r in rows.items():
        summary[f"{it}:n"] = int(r.n)
        summary[f"{it}:pct_over_2sd"] = float(r.pct_over_2sd)
        summary[f"{it}:ci_low"] = float(r.ci_low)
        summary[f"{it}:ci_high"] = float(r.ci_high)
        summary[f"{it}:median_z"] = float(r.median_z)
    (ROOT / "results" / "summary.json").write_text(json.dumps(summary, indent=2))
    print(tab.to_string(index=False))
    print(json.dumps({k: v for k, v in summary.items() if ":" not in k}, indent=2))


if __name__ == "__main__":
    main()
