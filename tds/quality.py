"""Data-quality checks, factor vote counts and the per-trade risk audit."""
import pandas as pd

from . import engine, factors
from .data import DATA, _read


def data_quality(data_dir=DATA):
    """One row per price file."""
    files = [data_dir / "NIFTY.csv", data_dir / "INDIAVIX.csv",
             *sorted((data_dir / "stocks").glob("*.csv"))]
    calendar = _read(data_dir / "NIFTY.csv").index
    rows = []
    for path in files:
        raw = pd.read_csv(path, parse_dates=["date"])
        d = raw.set_index("date").sort_index()[calendar[0]:]     # only the years we use
        span = calendar[(calendar >= d.index[0]) & (calendar <= d.index[-1])]
        bad = ((d.high < d[["open", "close"]].max(axis=1) - 1)
               | (d.low > d[["open", "close"]].min(axis=1) + 1) | (d.close <= 0))
        same = d.close.diff() == 0
        rows.append({
            "file": path.stem, "first": f"{d.index[0]:%Y-%m-%d}", "last": f"{d.index[-1]:%Y-%m-%d}",
            "rows": len(d), "duplicate dates": int(raw.date.duplicated().sum()),
            "missing NIFTY days": int((~span.isin(d.index)).sum()),
            "missing closes": int(d.close.isna().sum()), "invalid OHLC": int(bad.sum()),
            "stale closes (3+ same)": int((same & same.shift(fill_value=False)).sum()),
            "one-day moves over 20%": int((d.adj.pct_change(fill_method=None).abs() > .2).sum()),
        })
    return pd.DataFrame(rows).set_index("file")


def repeated_opens(nifty):
    """Share of days per year whose open equals the previous close (suspicious)."""
    same = (nifty.open / nifty.close.shift() - 1).abs() < 0.0001
    return same.groupby(nifty.index.year).mean()


def breadth_coverage(stocks):
    """How many stock files have a price, at the start of each year."""
    return stocks.notna().sum(axis=1).groupby(stocks.index.year).median().astype(int)


def flagged_stock_check(nifty, vix, stocks, cfg, quality_table):
    """Drop stock files with repeated-price or OHLC warnings and count the decisions that change."""
    warn = quality_table.drop(["NIFTY", "INDIAVIX"])
    # Large one-day moves are not used here: many are real (for example in 2008).
    bad = warn[(warn["invalid OHLC"] > 0) | (warn["stale closes (3+ same)"] > 100)].index
    before = engine.decide(factors.compute(nifty, vix, stocks, cfg)[0], cfg).decision
    after = engine.decide(factors.compute(nifty, vix, stocks.drop(columns=bad), cfg)[0], cfg).decision
    rows = {}
    for period, (start, end) in cfg["periods"].items():
        changed = before[start:end] != after[start:end]
        rows[period] = {"days": len(changed), "decisions changed": int(changed.sum())}
    return list(bad), pd.DataFrame(rows).T


def vote_counts(votes, cfg):
    """How often each factor votes +1, 0 and -1 in each period."""
    rows = {}
    for name in votes:
        row = {}
        for period, (start, end) in cfg["periods"].items():
            share = votes[name][start:end].value_counts(normalize=True)
            for v, label in [(1, "+1"), (0, "0"), (-1, "-1")]:
                row[f"{period} {label}"] = share.get(float(v), 0.0)
        rows[name] = row
    return pd.DataFrame(rows).T


def risk_audit(trades, cfg):
    """Planned risk against what actually happened, for every trade."""
    t = trades[["entry_date", "exit_date", "lots", "planned_risk", "return_on_equity",
                "exit_reason"]].copy()
    t["actual_loss"] = (-t.pop("return_on_equity")).clip(lower=0)
    t["within_budget"] = t.actual_loss <= cfg["risk_per_trade"] + 1e-9
    return t
