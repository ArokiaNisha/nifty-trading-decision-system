"""Performance numbers."""
import numpy as np
import pandas as pd


def _returns(equity, capital):
    return equity / equity.shift().fillna(capital) - 1


def by_period(equity, capital, freq):
    """Profit per month ('ME'), quarter ('QE') or year ('YE') as a fraction."""
    ends = equity.resample(freq).last().dropna()
    return ends / ends.shift().fillna(capital) - 1


def summary(result, cfg):
    eq, t, cap = result.equity, result.trades, cfg["capital"]
    r = _returns(eq, cap)
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    total = eq.iloc[-1] / cap - 1
    cagr = (1 + total) ** (1 / years) - 1
    peak = eq.cummax().clip(lower=cap)
    mdd = float((eq / peak - 1).min())
    monthly = by_period(eq, cap, "ME")
    wins, losses = t.pnl[t.pnl > 0], t.pnl[t.pnl <= 0]
    return {
        "total_return": total,
        "cagr": cagr,
        "max_drawdown": mdd,
        "sharpe": float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else 0.0,
        "trades": len(t),
        "win_rate": float((t.pnl > 0).mean()) if len(t) else 0.0,
        "profit_factor": float(wins.sum() / -losses.sum()) if losses.sum() < 0 else float("nan"),
        "worst_trade": float(t.return_on_equity.min()) if len(t) else 0.0,
        "avg_win": float(wins.mean()) if len(wins) else 0.0,
        "avg_loss": float(losses.mean()) if len(losses) else 0.0,
        "time_in_market": float((result.position != 0).mean()),
        "costs_pct_capital": result.costs / cap,
        "months": len(monthly),
        "months_positive": int((monthly > 0).sum()),
        "months_hit_target": sum(e[1] == "monthly target reached" for e in result.events),
        "months_hit_loss_limit": sum(e[1] == "monthly loss limit hit" for e in result.events),
        "kill_switch": any(e[1].startswith("KILL") for e in result.events),
        "trades_over_risk_limit": int((t.return_on_equity < -cfg["risk_per_trade"]).sum()),
    }


def buy_and_hold(nifty, cfg, start, end):
    """Benchmark: NIFTY price index, 1x, no costs or dividends."""
    c = nifty.close[start:end]
    prior = nifty.close[:start]
    prior = prior[prior.index < c.index[0]]
    eq = cfg["capital"] * c / prior.iloc[-1]
    r = _returns(eq, cfg["capital"])
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    total = eq.iloc[-1] / cfg["capital"] - 1
    return eq, {
        "total_return": total,
        "cagr": (1 + total) ** (1 / years) - 1,
        "max_drawdown": float((eq / eq.cummax().clip(lower=cfg["capital"]) - 1).min()),
        "sharpe": float(r.mean() / r.std() * np.sqrt(252)),
    }
