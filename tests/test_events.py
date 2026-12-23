import numpy as np
import pandas as pd

from fms import events

DAYS = pd.bdate_range("2025-01-06", periods=10)  # Mon Jan 6 to Fri Jan 17


def test_before_close_counts_same_day():
    # 11:30 UTC in January is 6:30 AM New York
    assert events.event_day("2025-01-07T11:30:00.000Z", DAYS) == pd.Timestamp("2025-01-07")
    # 20:59 UTC in January is 3:59 PM New York
    assert events.event_day("2025-01-07T20:59:59.000Z", DAYS) == pd.Timestamp("2025-01-07")


def test_after_close_rolls_to_next_session():
    # 21:05 UTC in January is 4:05 PM New York
    assert events.event_day("2025-01-07T21:05:00.000Z", DAYS) == pd.Timestamp("2025-01-08")
    # Friday after the close lands on Monday
    assert events.event_day("2025-01-10T22:30:00.000Z", DAYS) == pd.Timestamp("2025-01-13")


def test_daylight_saving_close():
    days = pd.bdate_range("2025-07-07", periods=5)
    # 20:05 UTC in July is 4:05 PM New York, so it is after the close
    assert events.event_day("2025-07-08T20:05:00.000Z", days) == pd.Timestamp("2025-07-09")
    # 19:55 UTC in July is 3:55 PM New York
    assert events.event_day("2025-07-08T19:55:00.000Z", days) == pd.Timestamp("2025-07-08")


def test_late_utc_rolls_date():
    # 01:00 UTC on the 8th is 8 PM New York on the 7th, which counts toward the 8th
    assert events.event_day("2025-01-08T01:00:00.000Z", DAYS) == pd.Timestamp("2025-01-08")


def test_past_last_day_is_none():
    assert events.event_day("2025-01-17T21:30:00.000Z", DAYS) is None


def test_parse_items():
    assert events.parse_items("2.02,9.01") == ["2.02", "9.01"]
    assert events.parse_items("") == []


def test_wilson_contains_point_estimate():
    lo, hi = events.wilson(10, 100)
    assert lo < 0.10 < hi
    assert 0 < lo and hi < 1


def test_scaled_moves_flags_a_jump():
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2024-01-01", periods=120)
    spy = 100 * np.cumprod(1 + rng.normal(0, 0.01, 120))
    stock = 50 * np.cumprod(1 + rng.normal(0, 0.01, 120))
    stock[100:] *= 1.10  # a 10% jump on day 100
    px = pd.DataFrame({"AAA": stock, "SPY": spy}, index=idx)
    z = events.scaled_moves(px)
    assert z["AAA"].iloc[100] > 5
    assert z["AAA"].iloc[:41].isna().all()  # not enough history yet


def test_non_earnings_items_skip_earnings_days():
    ev = pd.DataFrame({
        "ticker": ["A"] * 30 + ["A"],
        "event_day": [f"2025-02-{d:02d}" for d in range(1, 31)] + ["2025-03-01"],
        "items": ["8.01"] * 30 + ["2.02,8.01"],
        "z": [0.5] * 30 + [5.0],
    })
    ev["earnings_day"] = [False] * 30 + [True]
    tab = events.item_table(ev, min_n=1).set_index("item")
    assert tab.loc["8.01", "n"] == 30          # the earnings-day 8.01 is left out
    assert tab.loc["8.01", "pct_over_2sd"] == 0.0
    assert tab.loc["2.02", "n"] == 1


def test_session_after_earnings_is_flagged():
    z = pd.DataFrame({"A": [1.0] * 10}, index=DAYS)
    filings = pd.DataFrame({
        "ticker": ["A", "A", "A"],
        "accessionNumber": ["x1", "x2", "x3"],
        # earnings after the close on the 7th (counts for the 8th), 7.01 on the 9th, 8.01 on the 13th
        "acceptanceDateTime": ["2025-01-07T21:05:00.000Z", "2025-01-09T12:00:00.000Z", "2025-01-13T12:00:00.000Z"],
        "items": ["2.02,9.01", "7.01", "8.01"],
    })
    ev = events.build_events(filings, z).set_index("accession")
    assert ev.loc["x1", "event_day"] == "2025-01-08"
    assert bool(ev.loc["x2", "earnings_day"]) is True
    assert bool(ev.loc["x3", "earnings_day"]) is False
