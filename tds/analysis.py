"""Honesty checks: does each factor help, and is the result better than luck?"""
import copy
import numpy as np
import pandas as pd

from . import backtest, engine, metrics


def variant(cfg, **changes):
    out = copy.deepcopy(cfg)
    out.update(changes)
    return out


def _row(nifty, votes, raw, cfg, start, end):
    s = metrics.summary(backtest.run(nifty, votes, raw, cfg, start, end), cfg)
    return {k: s[k] for k in ("cagr", "sharpe", "max_drawdown", "trades", "win_rate")}


def ablation(nifty, votes, raw, cfg, start, end):
    """All five, then each factor removed, then each factor alone."""
    names = cfg["factors"]
    rows = {"all five": _row(nifty, votes, raw, cfg, start, end)}
    for n in names:
        sub = variant(cfg, factors=[x for x in names if x != n])
        rows[f"without {n}"] = _row(nifty, votes, raw, sub, start, end)
    for n in names:
        sub = variant(cfg, factors=[n], enter_score=1)
        rows[f"only {n}"] = _row(nifty, votes, raw, sub, start, end)
    return pd.DataFrame(rows).T


# Trade-rule variants compared on 2010-2022 after version 1 failed. The sensitivity
# settings below were also seen before the choice was made.
TRIED = {
    "v1: long and short (pre-registered)": {"allow_short": True},
    "v2: no shorts (CHOSEN)": {},
    "wider stops 4/5 ATR": {"allow_short": True, "stop_atr": 4, "trail_atr": 5},
    "exit only on opposite score": {"allow_short": True, "exit_score": -1},
    "opposite exit + wide stops": {"allow_short": True, "exit_score": -1, "stop_atr": 4, "trail_atr": 5},
    "enter 3, opposite exit, wide": {"allow_short": True, "enter_score": 3, "exit_score": -1,
                                     "stop_atr": 4, "trail_atr": 5},
}


def variants(nifty, votes, raw, cfg, start, end):
    return pd.DataFrame({k: _row(nifty, votes, raw, variant(cfg, **v), start, end)
                         for k, v in TRIED.items()}).T


def sensitivity(nifty, votes, raw, cfg, start, end):
    """Do results survive other reasonable settings and higher costs?"""
    cases = {
        "base": {},
        "enter score 1": {"enter_score": 1},
        "enter score 3": {"enter_score": 3},
        "stop 2.0 ATR": {"stop_atr": 2.0},
        "stop 3.5 ATR": {"stop_atr": 3.5},
        "no monthly target": {"monthly_target": 99},
        "target 2%": {"monthly_target": 0.02},
        "slippage x3": {"slippage": cfg["slippage"] * 3},
        "no costs at all": {"slippage": 0, "stt_sell": 0, "stamp_buy": 0, "exchange_fee": 0,
                            "sebi_fee": 0, "brokerage_per_order": 0, "long_carry": 0},
    }
    return pd.DataFrame({k: _row(nifty, votes, raw, variant(cfg, **v), start, end)
                         for k, v in cases.items()}).T


def random_timing(nifty, votes, raw, cfg, start, end, n=300, seed=7):
    """Slide the real signal series by random offsets (same number of BUY/SELL days,
    same streak lengths, wrong dates). Returns the share of fakes we beat on Sharpe."""
    sig = engine.decide(votes, cfg)[start:end]
    real = _row(nifty, votes, raw, cfg, start, end)["sharpe"]
    rng = np.random.default_rng(seed)
    fakes = []
    for shift in rng.integers(60, len(sig) - 60, size=n):
        rolled = pd.DataFrame({c: np.roll(sig[c].to_numpy(), shift) for c in sig}, index=sig.index)
        full = pd.DataFrame({"score": np.nan, "decision": "STAY OUT"}, index=nifty.index)
        full.loc[sig.index, "score"] = rolled["score"]
        full.loc[sig.index, "decision"] = rolled["decision"]
        res = backtest.run(nifty, votes, raw, cfg, start, end, signals=full)
        fakes.append(metrics.summary(res, cfg)["sharpe"])
    fakes = np.array(fakes)
    return {"real_sharpe": real, "median_random_sharpe": float(np.median(fakes)),
            "beats_share": float((real > fakes).mean()), "fakes": fakes}
