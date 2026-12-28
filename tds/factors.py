"""The five factors. Row t of every output uses data up to the close of day t only."""
import numpy as np
import pandas as pd


def _vote(bull, bear, valid):
    """+1 / 0 / -1, or NaN while there is not enough history."""
    out = pd.Series(0.0, index=valid.index)
    out[bull] = 1.0
    out[bear] = -1.0
    return out.where(valid)


def trend(nifty, cfg):
    c = nifty["close"]
    fast = c.rolling(cfg["trend_fast"]).mean()
    slow = c.rolling(cfg["trend_slow"]).mean()
    vote = _vote((c > fast) & (fast > slow), (c < fast) & (fast < slow), slow.notna())
    return vote, c / slow - 1          # raw value shown in trade reasons


def momentum(nifty, cfg):
    r = nifty["close"].pct_change(cfg["mom_days"])
    return _vote(r > cfg["mom_band"], r < -cfg["mom_band"], r.notna()), r


def volatility(vix, cfg):
    pct = vix.rolling(cfg["vix_window"], min_periods=cfg["vix_window"] - 10).rank(pct=True)
    return _vote(pct < cfg["vix_calm"], pct > cfg["vix_fear"], pct.notna()), pct


def breadth(stocks, cfg):
    """Share of large NIFTY stocks trading above their own 50-day average."""
    ma = stocks.rolling(cfg["breadth_ma"], min_periods=cfg["breadth_ma"] - 5).mean()
    usable = ma.notna() & stocks.notna()
    count = usable.sum(axis=1)
    share = ((stocks > ma) & usable).sum(axis=1) / count.replace(0, np.nan)
    valid = count >= cfg["breadth_min_stocks"]
    return _vote(share > cfg["breadth_bull"], share < cfg["breadth_bear"], valid), share


def tug_of_war(nifty, cfg):
    """OUR OWN FACTOR.

    Split each day into the overnight move (yesterday's close -> today's open),
    driven by global news and the pre-open reaction, and the intraday move
    (open -> close), where the day's real money trades. If intraday buying is
    unusually strong compared with overnight, compared with its own past year,
    vote bullish; if unusually weak, bearish.
    """
    overnight = nifty["open"] / nifty["close"].shift() - 1
    intraday = nifty["close"] / nifty["open"] - 1
    spread = (intraday - overnight).rolling(cfg["tow_days"]).mean()
    hist = spread.rolling(cfg["tow_window"])
    z = (spread - hist.mean()) / hist.std()
    return _vote(z > cfg["tow_z"], z < -cfg["tow_z"], z.notna()), z


def compute(nifty, vix, stocks, cfg):
    """Return (votes, raw values), one column per factor."""
    results = {
        "trend": trend(nifty, cfg),
        "momentum": momentum(nifty, cfg),
        "volatility": volatility(vix, cfg),
        "breadth": breadth(stocks, cfg),
        "tug_of_war": tug_of_war(nifty, cfg),
    }
    votes = pd.DataFrame({k: v[0] for k, v in results.items()})
    raw = pd.DataFrame({k: v[1] for k, v in results.items()})
    return votes, raw
