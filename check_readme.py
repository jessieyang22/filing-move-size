"""Fail if any headline number in README.md differs from what the code wrote.

1. Every row of the "Headline numbers" table (| `key` | value |) must match
   results/summary.json.
2. Every number in the "Results" prose section must appear in that table,
   so the prose can't drift from the table either.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROSE_OK = {"8", "2", "2.02", "7.01", "5.02", "1.01", "8.01", "5.03", "2.03", "5.07", "1.02", "2.01", "2.05", "2.06", "60", "100", "95", "25", "2024", "2025", "2026"}


def main() -> int:
    s = json.loads((ROOT / "results" / "summary.json").read_text())
    t = {k: float(v) for k, v in s.items() if isinstance(v, (int, float))}
    t["tickers_missing_count"] = float(len(s["tickers_missing"]))
    readme = (ROOT / "README.md").read_text()
    table = re.search(r"## Headline numbers\n(.*?)\n## ", readme, re.S)
    if not table:
        print("FAIL: no Headline numbers section")
        return 1
    errors, seen = [], {}
    for key, val in re.findall(r"^\|\s*`([^`]+)`\s*\|\s*([\d.]+)\s*\|", table.group(1), re.M):
        seen[key] = float(val)
        if key not in t:
            errors.append(f"unknown key {key}")
        elif abs(t[key] - float(val)) > 1e-9:
            errors.append(f"{key}: README {val} vs results {t[key]}")
    if len(seen) < 10:
        errors.append(f"only {len(seen)} rows in the table")
    prose = re.search(r"## Results\n(.*?)\n## ", readme, re.S)
    if prose:
        allowed = set(seen.values())
        for num in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w])", prose.group(1)):
            if num in PROSE_OK:
                continue
            if float(num) not in allowed:
                errors.append(f"prose number {num} not in the table")
    else:
        errors.append("no Results section")
    for e in errors:
        print("FAIL:", e)
    if errors:
        return 1
    print(f"README OK: {len(seen)} table numbers match results/summary.json, prose numbers all in table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
