"""Build docs/One_Page_Summary.pdf from outputs/results.json."""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "outputs" / "results.json").read_text())

body = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=11.6, spaceAfter=2)
head = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=11, leading=13, spaceBefore=5,
                      spaceAfter=2, textColor=colors.HexColor("#1d4ed8"))
title = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=15, leading=18)


def P(text, style=body):
    return Paragraph(text, style)


rows = [["", "Develop 2010-18", "Validate 2019-22", "Unseen 2023-26"]]
for label, who, key, fmt in [
        ("Return per year", "ours", "cagr", "{:+.1%}"),
        ("Largest drawdown", "ours", "max_drawdown", "{:.1%}"),
        ("Win rate / trades", "ours", None, ""),
        ("Months that hit +4% target", "ours", None, "t"),
        ("Version 1 return per year", "v1", "cagr", "{:+.1%}"),
        ("Buy-and-hold return per year", "buy_hold", "cagr", "{:+.1%}"),
        ("Buy-and-hold drawdown", "buy_hold", "max_drawdown", "{:.1%}")]:
    row = [label]
    for period in ("develop", "validate", "test"):
        d = R[period][who]
        if key:
            row.append(fmt.format(d[key]))
        elif fmt == "t":
            row.append(f"{d['months_hit_target']} of {d['months']}")
        else:
            row.append(f"{d['win_rate']:.0%} / {d['trades']}")
    rows.append(row)
table = Table(rows, colWidths=[55 * mm, 40 * mm, 40 * mm, 40 * mm])
table.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 9),
                           ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
                           ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#d1d5db")),
                           ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                           ("TOPPADDING", (0, 0), (-1, -1), 1),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))

story = [
    P("NIFTY 5-Factor Trading Decision System", title),
    P("Problem 1 (Finance). NIFTY 50 futures, India, daily data 2007-2026. Simulation only."),
    P('Live app: <link href="https://lucent-concha-fb46e4.netlify.app" color="#1d4ed8">lucent-concha-fb46e4.netlify.app</link>'
      ' &nbsp; Code: <link href="https://github.com/ArokiaNisha/nifty-trading-decision-system" color="#1d4ed8">github.com/ArokiaNisha/nifty-trading-decision-system</link>'),
    P("Design", head),
    P("Each factor votes +1, 0 or -1 after the close. <b>Total +2 or more: BUY. -2 or less: SELL "
      "(exit, hold cash). Otherwise STAY OUT.</b> Trades fill at the next open with the reason recorded."),
    P("<b>Trend</b> (price, 50 and 200-day averages): follow the long move. <b>Momentum</b> (3-month "
      "return): recent strength. <b>Fear</b> (India VIX percentile): calm markets are safer. <b>Breadth</b> "
      "(share of large NIFTY stocks above their 50-day average): is the rise widely shared? "
      "<b>Tug-of-war (our own)</b>: intraday move minus overnight move, 20-day average, compared with its "
      "past year. The overnight/intraday split and the name follow Lou, Polk and Skouras (2019); the vote is "
      "our construction. Idea: overnight gaps carry global news and emotion, while open-to-close shows where "
      "money actually traded during the day."),
    P("Risk: 1.5% of equity planned loss per trade (stop distance plus fees and slippage), stop 2.5 ATR with 3 ATR trailing, leverage at most 2x. "
      "At +4% or -4% in a month we close the position and stop until next month; a 15% drawdown stops the system (applied "
      "per test period). Costs: brokerage, 0.05% STT, fees, GST, 0.02% slippage, monthly roll, 5.5% carry."),
    P("Results", head), table,
    P(f"<b>Honest reading:</b> no convincing edge. On unseen data it beat {R['test']['beats_random']:.0%} "
      "of randomly timed copies (95% would be convincing) and earned far less than buy-and-hold. It did "
      "have a smaller drawdown, but it was also much less invested, so that is not proof of skill."),
    P("Did each factor help? (remove one, compare Sharpe)", head),
    P("Momentum, trend and breadth helped in validation and test but not in development. Tug-of-war "
      "helped in development and test but not in validation. <b>VIX hurt in all three.</b> We did not "
      "remove it after seeing the test, because that would make the test meaningless. Trend, momentum, "
      "VIX and breadth move together (vote correlation on 2010-22: 0.4-0.7), so they are not four independent opinions."),
    P("Run as one account for 2010-2026: largest drawdown -12.1%, kill switch never triggered. Every "
      "period's 90% Sharpe range includes zero. Our own factor was the only one where +1 votes were "
      "followed by higher 10-day returns than -1 votes in all three periods (small gaps, not proof). "
      "An overnight 10% fall at the largest test position would cost about 9%. Costs and carry took "
      "about 10% of capital in the test period, against a 2.4% net gain."),
    P("Limits, and what we left out", head),
    P("Spot index used in place of futures prices; 2026 lot size and taxes applied to all years; breadth "
      "uses today's large companies (survivorship bias); data is Yahoo Finance via a public GitHub mirror; "
      "gaps still pushed 6 of 157 trades (continuous run) past 1.5%; about a third of 2009-10 "
      "opening prices repeat the previous close, which weakens tug-of-war and fills in 2010; idle cash earns nothing. <b>Left out:</b> options and intraday data "
      "(history not available to us), news and FII flows (hard to test honestly), machine learning and "
      "weight fitting (too few trades, high overfitting risk)."),
    P("AI log", head),
    P("<b>Team:</b> directed the work, asked for a strict review and an improvement list (data checks, risk "
      "audit, costs in sizing), ran the code and published it. <b>AI used for:</b> Claude (Anthropic) found the data, proposed the factors and rules, and wrote the "
      "code, tests, report and this page. <b>What it got wrong:</b> version 1 shorted on bearish scores; "
      "in this market those days were often followed by bounces, and it lost 15% in 2010-18 (kill switch). "
      "It also treats correlated factors as separate votes (not fixed). A second AI review then found two "
      "cost bugs (a roll fee on closing trades, carry on nights not held), now fixed. Later, after the test "
      "had been seen, costs were added to position sizing as a risk fix: trades over 1.5% fell from 11 to 6 "
      "and unseen total return fell from +3.3% to +2.4%. <b>Changed:</b> no "
      "shorting, to stop the losses above (judged on 2010-22, with no scoring rule set in advance; "
      "validation was better with shorts). <b>Rejected:</b> wider stops, slower "
      "exits and a higher entry score (5 alternatives to the chosen rules, listed in the report; before choosing we had also seen "
      "tables of other stop, target, entry and cost settings on 2010-22). <b>Caveat:</b> the AI "
      "has general knowledge of 2023-26 markets, so the test is unseen by the code, not by its author. Membership history was not obtained."),
]
SimpleDocTemplate(str(ROOT / "docs" / "One_Page_Summary.pdf"), pagesize=A4, leftMargin=16 * mm,
                  rightMargin=16 * mm, topMargin=11 * mm, bottomMargin=10 * mm).build(story)
