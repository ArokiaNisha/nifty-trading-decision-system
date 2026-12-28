"""Extra checks that report on the frozen rules without changing them."""
import numpy as np
import pandas as pd

from . import backtest, metrics


def continuous(nifty, votes, raw, cfg):
    """One account from 2010 to the end: the drawdown kill switch never resets."""
    start = cfg["periods"]["develop"][0]
    end = cfg["periods"]["test"][1]
    res = backtest.run(nifty, votes, raw, cfg, start, end)
    s = metrics.summary(res, cfg)
    killed = next((d for d, e in res.events if e.startswith("KILL")), None)
    return res, s, killed


def sharpe_interval(equity, capital, block=20, n=2000, seed=11):
    """90% range for Sharpe from resampling 20-day blocks of daily returns."""
    r = (equity / equity.shift().fillna(capital) - 1).to_numpy()
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, len(r) - block, size=(n, len(r) // block))
    samples = r[starts[:, :, None] + np.arange(block)].reshape(n, -1)
    sharpe = samples.mean(axis=1) / samples.std(axis=1) * np.sqrt(252)
    return float(np.quantile(sharpe, .05)), float(np.quantile(sharpe, .95))


def gap_stress(leverage, gaps=(0.03, 0.05, 0.10, 0.13)):
    """Loss if NIFTY opens this far down while we hold our typical / largest position."""
    held = leverage[leverage > 0]
    typical, largest = float(held.median()), float(held.max())
    return pd.DataFrame(
        {"typical position": [f"-{g * typical:.1%}" for g in gaps],
         "largest position": [f"-{g * largest:.1%}" for g in gaps]},
        index=[f"{g:.0%} overnight fall" for g in gaps])


def factor_evidence(nifty, votes, cfg, horizon=10):
    """Average NIFTY return over the next `horizon` days after each kind of vote.
    A useful factor should show a higher number after +1 than after -1."""
    rows = {}
    for name in votes:
        row = {}
        for period, (start, end) in cfg["periods"].items():
            opens = nifty["open"][start:end]        # never look past the period end
            forward = opens.shift(-horizon - 1) / opens.shift(-1) - 1
            means = forward.groupby(votes[name][start:end]).mean()
            row[f"{period}: after +1"] = means.get(1.0, np.nan)
            row[f"{period}: after -1"] = means.get(-1.0, np.nan)
        rows[name] = row
    return pd.DataFrame(rows).T
