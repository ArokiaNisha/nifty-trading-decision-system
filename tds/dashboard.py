"""The web app: one self-contained HTML file built from the backtest results."""
import json
from pathlib import Path

import pandas as pd

from . import engine, metrics
from .reasons import REASONS

NAMES = {"develop": "Develop 2010-18", "validate": "Validate 2019-22", "test": "Unseen test 2023-26"}
TEMPLATE = Path(__file__).with_name("page.html")


def _daily_rows(nifty, votes, raw, cfg, ev):
    table = engine.decide(votes, cfg)
    position = pd.concat([b["result"].position for b in ev.values()])
    rows = []
    for day in nifty.index[nifty.index >= cfg["periods"]["develop"][0]]:
        if pd.isna(table.at[day, "score"]):
            continue
        rows.append([
            f"{day:%Y-%m-%d}", round(float(nifty.at[day, "close"]), 1),
            int(table.at[day, "score"]), table.at[day, "decision"],
            [int(votes.at[day, f]) for f in cfg["factors"]],
            [engine.FORMAT[f].format(raw.at[day, f]) for f in cfg["factors"]],
            int(position.get(day, 0)),
        ])
    return rows


def _period(key, block, cfg):
    s, bench = block["summary"], block["bench"]
    curve = pd.DataFrame({"ours": block["result"].equity, "hold": block["bench_eq"]})
    curve = curve.dropna().groupby(lambda d: d.to_period("W")).tail(1) / cfg["capital"] * 100
    over = s["trades_over_risk_limit"]
    return {
        "key": key, "name": NAMES[key],
        "curve": [[f"{d:%Y-%m-%d}", round(r.ours, 2), round(r.hold, 2)] for d, r in curve.iterrows()],
        "stats": [
            ["Return per year", f"{s['cagr']:+.1%}", f"{bench['cagr']:+.1%}"],
            ["Total return", f"{s['total_return']:+.1%}", f"{bench['total_return']:+.1%}"],
            ["Largest drawdown", f"{s['max_drawdown']:.1%}", f"{bench['max_drawdown']:.1%}"],
            ["Sharpe ratio", f"{s['sharpe']:.2f}", f"{bench['sharpe']:.2f}"],
        ],
        "facts": [
            ["Trades", str(s["trades"])], ["Win rate", f"{s['win_rate']:.0%}"],
            ["Time in market", f"{s['time_in_market']:.0%}"],
            ["Months at +4% target", f"{s['months_hit_target']} of {s['months']}"],
            ["Trades losing over 1.5%", str(over)],
            ["Beats random timing", f"{block['luck']['beats_share']:.0%}"],
        ],
        "without": [[engine.LABEL[f], round(float(block["ablation"].at[f"without {f}", "sharpe"]), 2)]
                    for f in cfg["factors"]],
        "all": round(float(block["ablation"].at["all five", "sharpe"]), 2),
        "trades": [[f"{t.entry_date:%Y-%m-%d}", f"{t.exit_date:%Y-%m-%d}", int(t.lots),
                    round(float(t.pnl)), t.exit_reason]
                   for t in block["result"].trades.itertuples()],
    }


def write(nifty, votes, raw, cfg, ev, path):
    data = {
        "names": [engine.LABEL[f] for f in cfg["factors"]],
        "rows": _daily_rows(nifty, votes, raw, cfg, ev),
        "periods": [_period(k, b, cfg) for k, b in ev.items()],
        "reasons": [list(r) for r in REASONS],
    }
    text = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    path.write_text(TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", text), encoding="utf-8")
