"""Command line entry point.

    python run.py all                  full backtest and report
    python run.py today                decision for the latest day in the data
    python run.py explain 2024-06-04   decision and reasons for any date
"""
import sys

import pandas as pd

from tds import data, engine, factors
from tds.config import CONFIG


def show(day, votes, raw):
    row = engine.decide(votes, CONFIG).loc[day]
    print(f"\nDate      : {day:%A %d %B %Y} (after the close)")
    score = "n/a" if pd.isna(row.score) else f"{int(row.score):+d} out of +/-5"
    print(f"Score     : {score}")
    print(f"DECISION  : {row.decision}")
    for part in engine.explain(day, votes, raw, CONFIG).split("; "):
        print("   -", part)
    if row.decision == "SELL" and not CONFIG["allow_short"]:
        print("Action    : close any long position and hold cash")
    elif row.decision == "BUY":
        print("Action    : buy NIFTY futures at the next trading day's open, unless a monthly or drawdown limit is active")
    else:
        print("Action    : open nothing new")


def main(argv):
    command = argv[0] if argv else "all"
    nifty, vix, stocks = data.load()
    votes, raw = factors.compute(nifty, vix, stocks, CONFIG)
    if command == "today":
        show(nifty.index[-1], votes, raw)
    elif command == "explain" and len(argv) > 1:
        earlier = nifty.index[nifty.index <= argv[1]]
        if earlier.empty:
            sys.exit("No data on or before that date.")
        show(earlier[-1], votes, raw)
    elif command == "all":
        from tds import metrics, report
        print("Running every experiment (about a minute)...")
        ev = report.write(nifty, votes, raw, CONFIG)
        for key, block in ev.items():
            s, b = block["summary"], block["bench"]
            print(f"\n{report.NAMES[key]}")
            print(f"  return {s['total_return']:+.1%}  per year {s['cagr']:+.1%}  "
                  f"max drawdown {s['max_drawdown']:.1%}  Sharpe {s['sharpe']:.2f}")
            print(f"  trades {s['trades']}  win rate {s['win_rate']:.0%}  "
                  f"months at target {s['months_hit_target']}/{s['months']}  "
                  f"beats {block['luck']['beats_share']:.0%} of random timings")
            print(f"  buy-and-hold: per year {b['cagr']:+.1%}, max drawdown {b['max_drawdown']:.1%}")
        print("\nOpen outputs/report.html in your browser.")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
