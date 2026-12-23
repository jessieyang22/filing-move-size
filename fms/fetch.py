"""Pull 8-K filings from SEC EDGAR and daily prices from Yahoo, with a local cache.

Nothing here needs an API key. SEC asks every client to send a User-Agent, so
requests carry a generic one and are paced well under 10 per second.
Raw pulls land in data/raw/ (gitignored). Yahoo prices are not redistributable,
so only derived event rows are committed.
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
UA = "filing-move-size research admin@example.com"  # SEC asks for a contact-style UA, generic on purpose


def _get_json(url: str, cache: Path) -> dict:
    if cache.exists():
        return json.loads(cache.read_text())
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode())
            break
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(data))
    time.sleep(0.15)
    return data


def cik_map() -> dict[str, int]:
    d = _get_json("https://www.sec.gov/files/company_tickers.json", RAW / "company_tickers.json")
    return {v["ticker"].upper(): int(v["cik_str"]) for v in d.values()}


def _rows(block: dict) -> list[dict]:
    keys = ["form", "acceptanceDateTime", "filingDate", "items", "accessionNumber"]
    n = len(block["form"])
    return [{k: block[k][i] for k in keys} for i in range(n)]


def eight_ks(ticker: str, cik: int, start: str) -> list[dict]:
    """All 8-K filings (not 8-K/A) accepted on or after start, with their item lists."""
    sub = _get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", RAW / "subs" / f"{cik}.json")
    rows = _rows(sub["filings"]["recent"])
    oldest = min(r["filingDate"] for r in rows) if rows else "9999"
    for f in sub["filings"].get("files", []):
        if oldest < start:
            break
        extra = _get_json(f"https://data.sec.gov/submissions/{f['name']}", RAW / "subs" / f["name"])
        more = _rows(extra)
        rows += more
        oldest = min([oldest] + [r["filingDate"] for r in more])
    out = []
    for r in rows:
        if r["form"] != "8-K" or r["filingDate"] < start:
            continue
        out.append({"ticker": ticker, "cik": cik, **r})
    return out


def prices(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Adjusted daily closes, one column per ticker. Cached as a parquet-free CSV."""
    cache = RAW / f"prices_{start}_{end}.csv"
    if cache.exists():
        return pd.read_csv(cache, index_col=0, parse_dates=True)
    import yfinance as yf

    df = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False, threads=True)["Close"]
    cache.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(cache)
    return df
