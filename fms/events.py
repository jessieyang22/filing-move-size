"""Turn 8-K filings into event days and size the move on each one.

Move size is direction-free on purpose. For each event the score is
|stock return minus SPY return| on the event day, divided by the stock's own
standard deviation of that market-adjusted return over the prior 60 trading
days. A score of 2 means a move twice the stock's normal daily size.
"""
from __future__ import annotations

import math
from datetime import time

import numpy as np
import pandas as pd

ITEM_NAMES = {
    "1.01": "Material agreement entered",
    "1.02": "Material agreement ended",
    "2.01": "Acquisition or disposition completed",
    "2.02": "Earnings release",
    "2.03": "New debt obligation",
    "2.05": "Exit or restructuring costs",
    "2.06": "Impairment",
    "3.03": "Change to shareholder rights",
    "5.02": "Officer or director change",
    "5.03": "Charter or bylaw amendment",
    "5.07": "Shareholder vote results",
    "7.01": "Reg FD disclosure",
    "8.01": "Other events",
}
LOOKBACK = 60
NY = "America/New_York"
MIN_HISTORY = 40


def parse_items(s: str) -> list[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def event_day(accepted: str, trading_days: pd.DatetimeIndex) -> pd.Timestamp | None:
    """First session whose close comes after the filing went public.

    EDGAR's acceptanceDateTime is UTC (earnings 8-Ks cluster at 20:05 UTC in
    summer and 21:05 UTC in winter, both 4:05 PM New York time). It is converted
    to New York time, and anything filed at or after 16:00 there counts toward
    the next session.
    """
    ts = pd.Timestamp(accepted.split(".")[0], tz="UTC").tz_convert(NY)
    d = pd.Timestamp(ts.date())
    if ts.time() >= time(16, 0):
        d = d + pd.Timedelta(days=1)
    i = trading_days.searchsorted(d)
    if i >= len(trading_days):
        return None
    return trading_days[i]


def scaled_moves(px: pd.DataFrame, market: str = "SPY") -> pd.DataFrame:
    """Score every (day, ticker) as |abnormal return| / trailing sd of abnormal returns."""
    rets = px.pct_change()
    ab = rets.sub(rets[market], axis=0).drop(columns=[market])
    sd = ab.rolling(LOOKBACK, min_periods=MIN_HISTORY).std().shift(1)
    return ab.abs() / sd


def build_events(filings: pd.DataFrame, z: pd.DataFrame) -> pd.DataFrame:
    days = z.index
    rows = []
    for r in filings.itertuples():
        if r.ticker not in z.columns:
            continue
        d = event_day(r.acceptanceDateTime, days)
        if d is None:
            continue
        score = z.at[d, r.ticker]
        if score is None or (isinstance(score, float) and math.isnan(score)):
            continue
        rows.append({"ticker": r.ticker, "accession": r.accessionNumber, "accepted": r.acceptanceDateTime,
                     "event_day": d.date().isoformat(), "items": r.items, "z": float(score)})
    ev = pd.DataFrame(rows)
    # Days when the same company also put out earnings. Other items on those days
    # would borrow the earnings move, so they are scored separately.
    # The session after earnings is often still noisy, so it is covered too.
    nxt = {a.date().isoformat(): b.date().isoformat() for a, b in zip(days[:-1], days[1:])}
    earn = set()
    for t, d, it in zip(ev.ticker, ev.event_day, ev["items"]):
        if "2.02" in parse_items(it):
            earn.add((t, d))
            if d in nxt:
                earn.add((t, nxt[d]))
    ev["earnings_day"] = [(t, d) in earn for t, d in zip(ev.ticker, ev.event_day)]
    return ev


def wilson(k: int, n: int, zc: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + zc * zc / n
    c = (p + zc * zc / (2 * n)) / den
    h = zc * math.sqrt(p * (1 - p) / n + zc * zc / (4 * n * n)) / den
    return (c - h, c + h)


def item_table(ev: pd.DataFrame, min_n: int = 25) -> pd.DataFrame:
    """Per item, the share of filings with a 2-sigma move and the median score.

    Earnings (2.02) is scored on all its filings. Every other item is scored only
    on filings that did not land on an earnings day for that company.
    """
    out = []
    for item, name in ITEM_NAMES.items():
        has = ev["items"].map(lambda s: item in parse_items(s))
        sub = ev[has] if item == "2.02" else ev[has & ~ev.earnings_day]
        # one score per company-day, so a cluster of same-day filings counts once
        sub = sub.drop_duplicates(["ticker", "event_day"])
        n = len(sub)
        if n < min_n:
            continue
        k = int((sub.z > 2).sum())
        lo, hi = wilson(k, n)
        out.append({"item": item, "name": name, "n": n, "pct_over_2sd": round(100 * k / n, 1),
                    "ci_low": round(100 * lo, 1), "ci_high": round(100 * hi, 1),
                    "median_z": round(float(sub.z.median()), 2)})
    return pd.DataFrame(out).sort_values("pct_over_2sd", ascending=False).reset_index(drop=True)


def baseline(z: pd.DataFrame, ev: pd.DataFrame, start: str) -> dict:
    """Same stocks, days with no 8-K at all. Shows what 'normal' looks like."""
    zz = z.loc[start:]
    stacked = zz.stack().rename("z").reset_index()
    stacked.columns = ["day", "ticker", "z"]
    stacked["day"] = stacked.day.dt.date.astype(str)
    hit = set(zip(ev.ticker, ev.event_day))
    mask = np.array([(t, d) not in hit for t, d in zip(stacked.ticker, stacked.day)])
    base = stacked[mask]
    return {"n": int(len(base)), "pct_over_2sd": round(100 * float((base.z > 2).mean()), 1),
            "median_z": round(float(base.z.median()), 2)}
