"""Run every experiment and write outputs/report.html plus CSV files."""
import base64
import io
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from . import analysis, backtest, engine, metrics, robustness
from . import dashboard, data, quality
from .reasons import REASONS

OUT = Path(__file__).resolve().parent.parent / "outputs"
NAMES = {"develop": "Develop 2010-18", "validate": "Validate 2019-22",
         "test": "UNSEEN TEST 2023-26"}
BLUE, GREY, RED = "#2563eb", "#9ca3af", "#dc2626"
PCT = {"total_return", "cagr", "max_drawdown", "win_rate", "worst_trade",
       "time_in_market", "costs_pct_capital"}


def evaluate(nifty, votes, raw, cfg):
    """All numbers used by the report."""
    out = {}
    for key, (a, b) in cfg["periods"].items():
        res = backtest.run(nifty, votes, raw, cfg, a, b)
        v1cfg = analysis.variant(cfg, allow_short=True)
        v1 = backtest.run(nifty, votes, raw, v1cfg, a, b)
        bench_eq, bench = metrics.buy_and_hold(nifty, cfg, a, b)
        out[key] = {
            "result": res, "summary": metrics.summary(res, cfg),
            "v1": v1, "v1_summary": metrics.summary(v1, v1cfg),
            "bench_eq": bench_eq, "bench": bench,
            "ablation": analysis.ablation(nifty, votes, raw, cfg, a, b),
            "sensitivity": analysis.sensitivity(nifty, votes, raw, cfg, a, b),
            "variants": analysis.variants(nifty, votes, raw, cfg, a, b),
            "luck": analysis.random_timing(nifty, votes, raw, cfg, a, b),
        }
    return out


def _png(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    return f'<img src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'


def equity_chart(block, cfg):
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 5.5), sharex=True,
                                 gridspec_kw={"height_ratios": [2, 1]})
    cap = cfg["capital"]
    for eq, label, color in [(block["result"].equity, "Our system", BLUE),
                             (block["v1"].equity, "Version 1 (with shorts)", RED),
                             (block["bench_eq"], "Buy and hold NIFTY", GREY)]:
        a1.plot(eq.index, eq / cap * 100, label=label, color=color, lw=1.4)
        peak = eq.cummax().clip(lower=cap)
        a2.plot(eq.index, (eq / peak - 1) * 100, color=color, lw=1)
    a1.set_ylabel("Value (start = 100)")
    a2.set_ylabel("Drawdown %")
    a1.legend(frameon=False)
    for ax in (a1, a2):
        ax.grid(alpha=.25)
    return _png(fig)


def luck_chart(luck):
    fig, ax = plt.subplots(figsize=(10, 2.6))
    ax.hist(luck["fakes"], bins=30, color=GREY)
    ax.axvline(luck["real_sharpe"], color=BLUE, lw=2.5)
    ax.set_xlabel("Sharpe ratio: grey = 300 randomly timed copies, blue = the real system")
    return _png(fig)


def _fmt(key, value):
    if isinstance(value, (bool,)):
        return "YES" if value else "no"
    if key in PCT:
        return f"{value:.1%}"
    if key in {"avg_win", "avg_loss"}:
        return f"Rs {value:,.0f}"
    if key in {"sharpe", "profit_factor"}:
        return f"{value:.2f}"
    return f"{int(value)}"


def _table(df):
    shown = df.copy().astype(object)
    for col in shown:
        shown[col] = [_fmt(col, v) for v in df[col]]
    return shown.to_html(border=0)


def _heat(equity, cfg):
    """Year x month table of profit, green or red."""
    m = metrics.by_period(equity, cfg["capital"], "ME")
    years = metrics.by_period(equity, cfg["capital"], "YE")
    head = "".join(f"<th>{pd.Timestamp(2000, i, 1):%b}</th>" for i in range(1, 13))
    rows = []
    for y in sorted(set(m.index.year)):
        cells = []
        for i in range(1, 13):
            v = m[(m.index.year == y) & (m.index.month == i)]
            if v.empty:
                cells.append("<td></td>")
                continue
            x = v.iloc[0]
            rgb = "22,163,74" if x >= 0 else "220,38,38"
            cells.append(f'<td style="background:rgba({rgb},{min(abs(x) * 14, .6):.2f})">{x:.1%}</td>')
        total = years[years.index.year == y].iloc[0]
        rows.append(f"<tr><th>{y}</th>{''.join(cells)}<th>{total:.1%}</th></tr>")
    return f"<table><tr><th></th>{head}<th>Year</th></tr>{''.join(rows)}</table>"


def _factor_section(nifty, votes, cfg):
    rows = "".join(f"<tr><th>{n}</th><td style='text-align:left'>{why}</td>"
                   f"<td style='text-align:left'>{found}</td></tr>" for n, why, found in REASONS)
    evidence = robustness.factor_evidence(nifty, votes, cfg)
    return ("<h2>Why these five factors</h2><table><tr><th>Factor</th><th>Why we chose it</th>"
            f"<th>What the data said</th></tr>{rows}</table>"
            "<h3>Average NIFTY return over the next 10 days after each vote</h3>"
            "<p>Days overlap and differences are small, so treat this as a description, not proof. "
            "It was added after the rules were frozen and changed nothing.</p>"
            f"<div class=wide>{evidence.to_html(float_format=lambda x: f'{x:.2%}', border=0)}</div>")


def _risk_section(nifty, votes, raw, cfg, ev):
    res, s, killed = robustness.continuous(nifty, votes, raw, cfg)
    low_high = {NAMES[k]: robustness.sharpe_interval(b["result"].equity, cfg["capital"])
                for k, b in ev.items()}
    ranges = "".join(f"<tr><th>{k}</th><td>{a:.2f} to {b:.2f}</td></tr>" for k, (a, b) in low_high.items())
    lev = pd.concat([b["result"].leverage for b in ev.values()])
    corr = votes[cfg["periods"]["develop"][0]:cfg["periods"]["validate"][1]].corr()
    status = f"triggered on {killed:%d %b %Y}" if killed is not None else "never triggered"
    return (f"<h2>Stress tests</h2><h3>One continuous account, 2010-2026</h3>"
            f"<p>Total return {s['total_return']:+.1%} ({s['cagr']:+.2%} a year), largest drawdown "
            f"{s['max_drawdown']:.1%}, {s['trades']} trades, 15% kill switch {status}. "
            f"{s['trades_over_risk_limit']} trades lost slightly more than 1.5% (worst {s['worst_trade']:.2%}).</p>"
            f"<h3>How uncertain is the Sharpe ratio? (90% range, block bootstrap)</h3>"
            f"<table><tr><th>Period</th><th>Range</th></tr>{ranges}</table>"
            "<p>Every range includes zero, so we cannot claim an edge.</p>"
            "<h3>Overnight crash while holding (test period; stops cannot protect against gaps)</h3>"
            f"{robustness.gap_stress(ev['test']['result'].leverage).to_html(border=0)}"
            f"<p>Largest position value seen: {lev.max():.2f}x equity. At an assumed futures margin of "
            f"about 12%, that uses about {lev.max() * .12:.0%} of the account.</p>"
            "<h3>How much the factor votes move together (2010-2022)</h3>"
            f"{corr.to_html(float_format=lambda x: f'{x:.2f}', border=0)}")


def _audit_section(nifty, votes, cfg, ev):
    """Write the data-quality, factor and risk-audit files and return their HTML."""
    q = quality.data_quality()
    q.to_csv(OUT / "data_quality.csv")
    _, vix, stocks = data.load()
    bad, changed = quality.flagged_stock_check(nifty, vix, stocks, cfg, q)
    opens = quality.repeated_opens(nifty)
    cover = quality.breadth_coverage(stocks)
    years = pd.DataFrame({"stock files with prices": cover, "open repeats previous close": opens.map("{:.1%}".format)})
    totals = q.drop(columns=["first", "last", "rows"]).sum().to_frame("total over all files")
    counts = quality.vote_counts(votes, cfg)
    counts.to_csv(OUT / "factor_vote_counts.csv")

    audit = pd.concat([quality.risk_audit(b["result"].trades, cfg).assign(period=k) for k, b in ev.items()])
    audit.to_csv(OUT / "risk_audit.csv", index=False)
    rows = {NAMES[k]: {"trades": len(a), "within 1.5%": int(a.within_budget.sum()),
                       "over 1.5%": int((~a.within_budget).sum()),
                       "largest planned risk": f"{a.planned_risk.max():.2%}",
                       "largest actual loss": f"{a.actual_loss.max():.2%}"}
            for k, a in audit.groupby("period", sort=False)}
    over = audit[~audit.within_budget].copy()
    for c in ("planned_risk", "actual_loss"):
        over[c] = over[c].map("{:.2%}".format)

    costs = pd.DataFrame({NAMES[k]: b["result"].breakdown for k, b in ev.items()})
    costs.loc["TOTAL"] = costs.sum()
    percent = (costs / cfg["capital"]).map("{:.2%}".format)

    return ("<h2>Data quality</h2><p>Source: Yahoo Finance via a public GitHub copy; not checked against "
            "exchange records. Breadth uses today's large companies, not the historical index members, "
            "so it has survivorship bias.</p>"
            f"{totals.to_html(border=0)}<p>Per-file details: data_quality.csv. Historical NIFTY membership was not obtained.</p>"
            f"<p>Removing the {len(bad)} flagged stock files ({', '.join(bad)}) changes these decisions:</p>"
            f"{changed.to_html(border=0)}{years.loc[2009:].to_html(border=0)}"
            "<h2>How often each factor votes</h2>"
            f"<div class=wide>{counts.to_html(float_format=lambda x: f'{x:.0%}', border=0)}</div>"
            "<h2>Risk audit: planned risk against actual loss</h2>"
            f"{pd.DataFrame(rows).T.to_html(border=0)}<h3>Trades over budget</h3>{over.to_html(index=False, border=0)}"
            "<p>Every trade: risk_audit.csv. Planned risk covers the stop distance, fees and slippage, "
            "not gaps, carry or rolls.</p>"
            f"<h2>Cost breakdown (share of starting capital)</h2>{percent.to_html(border=0)}"
            "<p>Estimates using 2026 rates for all years, not historical exchange charges. Prices are the "
            "NIFTY spot index standing in for futures. Each month held adds one assumed roll round trip.</p>")


def write(nifty, votes, raw, cfg):
    OUT.mkdir(exist_ok=True)
    ev = evaluate(nifty, votes, raw, cfg)

    summary = pd.DataFrame({NAMES[k]: b["summary"] for k, b in ev.items()})
    rows = []
    for key in summary.index:
        rows.append(f"<tr><th>{key.replace('_', ' ')}</th>" +
                    "".join(f"<td>{_fmt(key, v)}</td>" for v in summary.loc[key]) + "</tr>")
    head = "".join(f"<th>{c}</th>" for c in summary.columns)
    compare = pd.DataFrame(
        {(NAMES[k], who): {m: b[src][m] for m in ("cagr", "sharpe", "max_drawdown")}
         for k, b in ev.items()
         for who, src in [("ours", "summary"), ("v1", "v1_summary"), ("buy&hold", "bench")]}).T

    html = [f"""<!doctype html><meta charset="utf-8"><title>5-Factor Backtest Report</title>
<style>body{{font:14px system-ui,sans-serif;max-width:1000px;margin:24px auto;padding:0 16px;color:#111}}
table{{border-collapse:collapse;margin:8px 0 20px;font-size:12.5px}}td,th{{border:1px solid #e5e7eb;padding:4px 8px;text-align:right}}
th:first-child{{text-align:left}}img{{max-width:100%}}.wide{{overflow-x:auto}}</style>
<h1>NIFTY 5-Factor Decision System: Backtest Report</h1>
<p><b>A historical simulation on the spot index as a proxy for futures. Not proof of future profit.</b></p>
<p>Simulated only. Capital Rs {cfg['capital']:,.0f} per period. Data {nifty.index[0]:%d %b %Y} to {nifty.index[-1]:%d %b %Y}.
Costs, slippage, monthly roll and futures carry are included. Idle cash earns nothing.</p>
<h2>1. Results</h2><table><tr><th></th>{head}</tr>{''.join(rows)}</table>
<h3>Against buy-and-hold and version 1</h3>{_table(compare)}
<p>Buy-and-hold is 100% invested, with no costs or dividends; our system is usually far less exposed.</p>"""]

    html.append("<h2>2. Targets and limits</h2><table><tr><th>Period</th><th>Months</th><th>Hit +4% target</th>"
                "<th>Months positive</th><th>Hit -4% limit</th><th>Worst trade</th><th>Trades losing more than 1.5%</th>"
                "<th>15% kill switch</th></tr>")
    for k, b in ev.items():
        s = b["summary"]
        html.append(f"<tr><th>{NAMES[k]}</th><td>{s['months']}</td><td>{s['months_hit_target']}</td>"
                    f"<td>{s['months_positive']}</td><td>{s['months_hit_loss_limit']}</td><td>{s['worst_trade']:.2%}</td>"
                    f"<td>{s['trades_over_risk_limit']}</td><td>{'triggered' if s['kill_switch'] else 'not triggered'}</td></tr>")
    html.append("</table><p>A trade can lose slightly more than 1.5% because of gaps, slippage and costs.</p>")

    for n, (k, b) in enumerate(ev.items(), 3):
        luck = b["luck"]
        eq = b["result"].equity
        quarters = metrics.by_period(eq, cfg["capital"], "QE")
        weeks = metrics.by_period(eq, cfg["capital"], "W")
        html.append(f"<h2>{n}. {NAMES[k]}</h2>{equity_chart(b, cfg)}"
                    f"<h3>Profit by month and year</h3><div class=wide>{_heat(eq, cfg)}</div>"
                    f"<p>Positive quarters: {(quarters > 0).sum()} of {len(quarters)}. "
                    f"Positive weeks: {(weeks > 0).sum()}, negative: {(weeks < 0).sum()}, flat: {(weeks == 0).sum()}.</p>"
                    f"<h3>Did each factor help?</h3>{_table(b['ablation'])}"
                    f"<h3>Other settings and costs</h3>{_table(b['sensitivity'])}"
                    f"<h3>Skill or luck?</h3><p>The real timing beats {luck['beats_share']:.0%} of randomly shifted copies "
                    f"(real Sharpe {luck['real_sharpe']:.2f}, median random {luck['median_random_sharpe']:.2f}). "
                    f"Below 95% is not statistically convincing.</p>{luck_chart(luck)}"
                    f"<h3>Variants tried{' (shown after the fact; none was chosen using this period)' if k == 'test' else ''}</h3>"
                    f"{_table(b['variants'])}")

    html.append(_audit_section(nifty, votes, cfg, ev))
    html.append(_factor_section(nifty, votes, cfg))
    html.append(_risk_section(nifty, votes, raw, cfg, ev))
    t = ev["test"]["result"].trades
    cols = ["entry_date", "exit_date", "side", "lots", "entry", "exit", "pnl", "exit_reason", "entry_reason"]
    shown = t[cols].copy()
    for c in ("entry_date", "exit_date"):
        shown[c] = shown[c].dt.strftime("%Y-%m-%d")
    html.append(f"<h2>Every trade in the unseen test, with reasons</h2><div class=wide>{shown.to_html(index=False, border=0)}</div>")
    dashboard.write(nifty, votes, raw, cfg, ev, OUT / "dashboard.html")
    (OUT / "report.html").write_text("\n".join(html), encoding="utf-8")

    pd.concat([b["result"].trades.assign(period=k) for k, b in ev.items()]).to_csv(OUT / "trades.csv", index=False)
    decisions = engine.decide(votes, cfg).join(votes)
    decisions[cfg["periods"]["develop"][0]:].to_csv(OUT / "daily_decisions.csv")
    for freq, name in [("W", "weekly"), ("ME", "monthly"), ("YE", "yearly")]:
        pd.concat({k: metrics.by_period(b["result"].equity, cfg["capital"], freq)
                   for k, b in ev.items()}).rename("return").to_csv(OUT / f"profit_{name}.csv")
    numbers = {k: {"ours": b["summary"], "v1": b["v1_summary"], "buy_hold": b["bench"],
                   "beats_random": b["luck"]["beats_share"]} for k, b in ev.items()}
    (OUT / "results.json").write_text(json.dumps(numbers, indent=1, default=float))
    return ev
