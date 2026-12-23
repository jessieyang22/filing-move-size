# filing-move-size

How big is the stock move on the day a company files an 8-K, broken out by 8-K item type? I scored 3,758 8-K filings from 101 large US companies (2024 through November 2026) against each stock's own normal daily move, using free SEC EDGAR data and daily prices.

The point is ranking, not prediction. A news feed that turns filings into alerts has to decide which filings deserve a push and which are routine paperwork. This measures that from the market's reaction, with no view on direction.

## Why I built this

[Freeport Markets](https://www.freeportmarkets.com/) (YC Fall 2025, New York) is a trading app for crypto, stocks, commodities, rates, FX, and pre-IPO exposure. Its [YC page](https://www.ycombinator.com/companies/freeport-markets) says its AI analysts turn social and financial media into a real-time feed of market-moving news and trade ideas, and its site says the AI turns breaking news from trusted sources into actionable ideas.

SEC filings are one of the cleanest sources such a feed can pull, since every 8-K comes tagged with item codes the moment it is accepted. The question for a ranker is which of those codes the market cares about. This repo answers that for large caps with public data. It says nothing about Freeport's own feed, which I have not used.

## What it does

1. `fms/fetch.py` maps each ticker in `tickers.txt` (the S&P 100 names) to its CIK, then pulls every 8-K (not 8-K/A) with its item list and acceptance time from the SEC submissions API. It also pulls adjusted daily closes for the stocks and SPY from Yahoo. Raw pulls are cached in `data/raw/` and not committed.
2. `fms/events.py` converts each acceptance time from UTC to New York time. A filing at or after 4:00 PM counts toward the next session, and anything earlier counts toward that day.
3. Each stock-day gets a score, the absolute value of (stock return minus SPY return) divided by the standard deviation of that same market-adjusted return over the prior 60 sessions. A score above 2 is a move at least twice the stock's normal size. Direction is thrown away on purpose.
4. Earnings (Item 2.02) is scored on every earnings filing. Every other item is scored only on filings that did not land on an earnings day or the session after one for the same company, so a 7.01 investor deck filed with the earnings release does not borrow the earnings move. Same-day filings by one company count once.
5. The baseline is the same 101 stocks on every day in the window with no 8-K at all.
6. `run.py` writes `results/by_item.csv`, `results/summary.json`, and `data/events.csv` (one row per filing with its score, no prices). Items with under 25 filings are left out of the table.

## How to run

```
/opt/homebrew/bin/python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run.py
.venv/bin/python -m pytest -q && .venv/bin/python check_readme.py
```

No API key is needed. SEC requests carry a generic User-Agent and are paced well under SEC's 10 requests per second.

## Results

Across 101 companies, 3758 of 3759 8-K filings in the window got a score (BK was not in SEC's ticker map on the run date). On a normal day with no 8-K, 4.8 percent of stock-days move more than 2 standard deviations. That is the bar every item has to clear.

Earnings releases clear it by a mile. 57.8 percent of the 1243 earnings filings came with a 2-sigma move, and the median earnings score was 2.41 against 0.55 on a normal day.

Outside earnings, most 8-Ks look like ordinary days. Only 6.7 percent of the 2327 non-earnings filing days had a 2-sigma move. Reg FD disclosures (Item 7.01) are the one other clear signal at 12.1 percent, with a 95 percent interval of 9.5 to 15.2. These are often investor day decks, guidance updates, and deal press releases. Other events (Item 8.01) is barely above the bar at 6.3 percent, with an interval starting at 4.9.

Officer and director changes (Item 5.02) came in at 5.7 percent and new material agreements (Item 1.01) at 6.2 percent. Both intervals include the 4.8 percent baseline. Shareholder vote results (Item 5.07) sit at 4.1 percent, which is noise. 3 of the 9 items with enough filings had an interval fully above the baseline.

So for a feed ranker on large caps, the item code alone separates earnings and 7.01 from everything else. The rest of the 8-K stream needs the text, because the big non-earnings moves in the data (AMD's October 2025 OpenAI agreement, an NVDA officer and director filing in November 2026, UBER's February 2024 investor day) sit inside item codes that are routine on average.

## Headline numbers

These rows are checked against `results/summary.json` by `check_readme.py`.

| key | value |
|---|---|
| `tickers_attempted` | 102 |
| `tickers_scored` | 101 |
| `tickers_missing_count` | 1 |
| `filings_8k` | 3759 |
| `filings_scored` | 3758 |
| `baseline_pct_over_2sd` | 4.8 |
| `baseline_median_z` | 0.55 |
| `non_earnings_event_days` | 2327 |
| `non_earnings_pct_over_2sd` | 6.7 |
| `items_reported` | 9 |
| `items_ci_above_baseline` | 3 |
| `2.02:n` | 1243 |
| `2.02:pct_over_2sd` | 57.8 |
| `2.02:median_z` | 2.41 |
| `7.01:pct_over_2sd` | 12.1 |
| `7.01:ci_low` | 9.5 |
| `7.01:ci_high` | 15.2 |
| `8.01:pct_over_2sd` | 6.3 |
| `8.01:ci_low` | 4.9 |
| `5.02:pct_over_2sd` | 5.7 |
| `1.01:pct_over_2sd` | 6.2 |
| `5.07:pct_over_2sd` | 4.1 |

Full table with sample sizes and intervals for every item is in `results/by_item.csv`.

## Limits

- Daily closes only. A filing accepted during market hours is credited to that whole session, including the part before it went public.
- Large caps only. Smaller companies probably react to 8-Ks a lot more, so these shares are a floor for a broader universe.
- The 60-session window includes past earnings days, which raises each stock's normal size a little and makes every score slightly conservative.
- Item codes are what the filer chose. Some companies put deal news under 8.01, others under 7.01.
- Abnormal return here is stock minus SPY with no beta. High-beta names will show some market noise as abnormal.
- This sizes moves with no direction. It is a ranking aid for a news feed, not a trading signal.

## Data

SEC EDGAR filings are public. Yahoo prices are pulled at run time and not committed. Only filing metadata and derived scores are in the repo. Code is MIT licensed.
