"""Day-by-day simulation of NIFTY futures.

Timing (no look-ahead): the decision is made at the close of day t and traded at
the open of day t+1. Stops are checked against the day's high and low; if the
market opens beyond a stop, the fill is the (worse) open.

Each trading day charges overnight carry, then runs five steps (see Simulator.step):
    1. exit at the open    2. enter at the open    3. check the stop
    4. mark to market      5. apply limits and plan tomorrow
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd

from . import engine

TRADE_COLUMNS = ["entry_date", "exit_date", "side", "lots", "entry", "exit", "initial_stop",
                 "pnl", "return_on_equity", "planned_risk", "entry_reason", "exit_reason"]


def cost_parts(value, side, cfg):
    """Rupee charges for one order (side is +1 buy, -1 sell), excluding slippage."""
    brokerage = cfg["brokerage_per_order"]
    exchange = value * cfg["exchange_fee"]
    sebi = value * cfg["sebi_fee"]
    return {
        "brokerage": brokerage,
        "exchange and SEBI fees": exchange + sebi,
        "GST": cfg["gst"] * (brokerage + exchange + sebi),
        "STT and stamp duty": value * (cfg["stt_sell"] if side < 0 else cfg["stamp_buy"]),
    }


def order_cost(value, side, cfg):
    return sum(cost_parts(value, side, cfg).values())


def round_trip_cost(price, cfg):
    """Estimated fees and slippage per index unit for getting in and out.
    Flat brokerage, carry and monthly rolls are not included."""
    rate = (cfg["stt_sell"] + cfg["stamp_buy"] + 2 * cfg["slippage"]
            + 2 * (cfg["exchange_fee"] + cfg["sebi_fee"]) * (1 + cfg["gst"]))
    return price * rate


def risk_per_unit(price, stop_distance, cfg):
    extra = round_trip_cost(price, cfg) if cfg["size_includes_costs"] else 0.0
    return stop_distance + extra


def position_size(equity, price, stop_distance, cfg):
    """Whole lots so that a stop filled at its price loses at most risk_per_trade.
    Returns 0 if even one lot is too risky for this account. Gaps can lose more."""
    lot = cfg["lot_size"]
    by_risk = equity * cfg["risk_per_trade"] / (risk_per_unit(price, stop_distance, cfg) * lot)
    by_leverage = equity * cfg["max_leverage"] / (price * lot)
    return int(min(by_risk, by_leverage))


def atr(nifty, days):
    """Average true range: the typical daily price movement."""
    prev = nifty["close"].shift()
    tr = pd.concat([nifty["high"] - nifty["low"], (nifty["high"] - prev).abs(),
                    (nifty["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(days).mean()


@dataclass
class Position:
    direction: int          # +1 long, -1 short
    lots: int
    entry: float
    entry_date: pd.Timestamp
    stop: float
    initial_stop: float
    equity_at_entry: float
    charges: float          # fees, carry and roll cost paid so far
    reason: str
    planned_risk: float = 0.0   # share of equity lost if the stop fills at its price
    last: float = 0.0       # last price used for mark-to-market
    best: float = 0.0       # best close since entry, for the trailing stop


@dataclass
class Result:
    equity: pd.Series
    trades: pd.DataFrame
    position: pd.Series     # +1 long, -1 short, 0 flat at each close
    leverage: pd.Series     # position value / equity at each close
    costs: float
    events: list
    breakdown: dict         # rupees paid, by type of cost


class Simulator:
    """Holds the account and the open position while stepping through the days."""

    def __init__(self, nifty, votes, raw, cfg, signals):
        self.cfg, self.votes, self.raw = cfg, votes, raw
        self.dates = nifty.index
        self.open, self.high, self.low, self.close = (
            nifty[k].to_numpy() for k in ("open", "high", "low", "close"))
        self.score = signals["score"].to_numpy()
        self.decision = signals["decision"].to_numpy()
        self.atr = atr(nifty, cfg["atr_days"]).to_numpy()

        self.cash = self.peak = self.month_start = float(cfg["capital"])
        self.month = None
        self.month_locked = self.killed = False
        self.position = None
        self.pending_exit = None
        self.total_cost = 0.0
        self.trades, self.events = [], []
        self.breakdown = dict.fromkeys(
            ["brokerage", "exchange and SEBI fees", "GST", "STT and stamp duty",
             "slippage", "monthly roll", "futures carry"], 0.0)
        self.equity_curve, self.held, self.leverage = [], [], []

    # ---- orders ----------------------------------------------------------
    def _fill(self, price, side, lots):
        """Pay costs for one order; return (price after slippage, fee)."""
        px = price * (1 + side * self.cfg["slippage"])
        qty = lots * self.cfg["lot_size"]
        parts = cost_parts(px * qty, side, self.cfg)
        for name, amount in parts.items():
            self.breakdown[name] += amount
        self.breakdown["slippage"] += abs(px - price) * qty
        fee = sum(parts.values())
        self.cash -= fee
        self.total_cost += fee + abs(px - price) * qty
        return px, fee

    def _open_position(self, i, direction):
        """Enter at today's open, using only information known yesterday."""
        cfg, prev = self.cfg, i - 1
        distance = cfg["stop_atr"] * self.atr[prev]
        equity = self.cash
        lots = position_size(equity, self.open[i], distance, cfg)
        if lots <= 0:
            self.events.append((self.dates[i], "no trade: one lot exceeds the risk budget"))
            return
        planned = (lots * cfg["lot_size"]
                   * risk_per_unit(self.open[i], distance, cfg)) / equity
        px, fee = self._fill(self.open[i], direction, lots)
        stop = px - direction * distance
        reason = (f"score {int(self.score[prev]):+d} | "
                  + engine.explain(self.dates[prev], self.votes, self.raw, cfg))
        self.position = Position(direction, lots, px, self.dates[i], stop, stop,
                                 equity, fee, reason,
                                 planned_risk=planned, last=px, best=px)

    def _close_position(self, i, price, why):
        p = self.position
        px, fee = self._fill(price, -p.direction, p.lots)
        qty = p.lots * self.cfg["lot_size"]
        self.cash += p.direction * (px - p.last) * qty
        net = p.direction * (px - p.entry) * qty - p.charges - fee
        self.trades.append({
            "entry_date": p.entry_date, "exit_date": self.dates[i],
            "side": "LONG" if p.direction > 0 else "SHORT",
            "lots": p.lots, "entry": round(p.entry, 2), "exit": round(px, 2),
            "initial_stop": round(p.initial_stop, 2),
            "pnl": round(net, 2), "return_on_equity": net / p.equity_at_entry,
            "planned_risk": p.planned_risk,
            "entry_reason": p.reason, "exit_reason": why,
        })
        self.position = None

    # ---- the five daily steps --------------------------------------------
    def _new_month(self, i):
        day = self.dates[i]
        if (day.year, day.month) == self.month:
            return
        first = self.month is None
        self.month, self.month_locked = (day.year, day.month), False
        self.month_start = self.equity_curve[-1] if self.equity_curve else self.cash
        if self.position and not first:      # monthly futures roll: one extra round trip
            value = self.close[i - 1] * self.position.lots * self.cfg["lot_size"]
            fee = (order_cost(value, 1, self.cfg) + order_cost(value, -1, self.cfg)
                   + 2 * value * self.cfg["slippage"])
            self.cash -= fee
            self.total_cost += fee
            self.breakdown["monthly roll"] += fee
            self.position.charges += fee

    def _charge_carry(self, i, nights):
        """Futures premium paid by longs for the nights since yesterday's close."""
        p = self.position
        if p and p.direction > 0:
            carry = self.close[i - 1] * p.lots * self.cfg["lot_size"] * self.cfg["long_carry"] * nights / 365
            self.cash -= carry
            self.total_cost += carry
            self.breakdown["futures carry"] += carry
            p.charges += carry

    def _exit_at_open(self, i):
        if self.position and self.pending_exit:
            self._close_position(i, self.open[i], self.pending_exit)
        self.pending_exit = None

    def _enter_at_open(self, i):
        prev = i - 1
        if self.position or self.month_locked or self.killed or prev < 0:
            return
        direction = {"BUY": 1, "SELL": -1}.get(self.decision[prev], 0)
        if direction < 0 and not self.cfg["allow_short"]:
            direction = 0
        if direction and np.isfinite(self.atr[prev]):
            self._open_position(i, direction)

    def _check_stop(self, i):
        p = self.position
        if not p:
            return
        worst = self.low[i] if p.direction > 0 else self.high[i]
        if p.direction * (worst - p.stop) > 0:
            return
        gapped = p.direction * (self.open[i] - p.stop) <= 0
        self._close_position(i, self.open[i] if gapped else p.stop,
                             "stop-loss (gap)" if gapped else "stop-loss")

    def _mark_to_market(self, i):
        p = self.position
        if not p:
            return
        qty, close = p.lots * self.cfg["lot_size"], self.close[i]
        self.cash += p.direction * (close - p.last) * qty
        p.last = close
        better = max if p.direction > 0 else min
        p.best = better(p.best, close)
        trail = p.best - p.direction * self.cfg["trail_atr"] * self.atr[i]
        p.stop = better(p.stop, trail)

    def _apply_limits(self, i):
        """Kill switch, monthly target / loss limit, then signal-based exit."""
        cfg, day = self.cfg, self.dates[i]
        self.peak = max(self.peak, self.cash)
        month_return = self.cash / self.month_start - 1
        breach = None
        if not self.killed and self.cash / self.peak - 1 <= -cfg["max_drawdown"]:
            self.killed = True
            self.events.append((day, "KILL SWITCH: max drawdown hit"))
            breach = "max drawdown limit"
        elif not self.month_locked and month_return >= cfg["monthly_target"]:
            self.month_locked = True
            self.events.append((day, "monthly target reached"))
            breach = "monthly profit target"
        elif not self.month_locked and month_return <= -cfg["monthly_loss_limit"]:
            self.month_locked = True
            self.events.append((day, "monthly loss limit hit"))
            breach = "monthly loss limit"

        p = self.position
        if not p:
            return
        if breach:
            self.pending_exit = breach
        elif np.isfinite(self.score[i]) and p.direction * self.score[i] <= cfg["exit_score"]:
            self.pending_exit = f"signal faded (score {int(self.score[i]):+d})"

    def step(self, i, nights):
        self._charge_carry(i, nights)
        self._exit_at_open(i)
        self._new_month(i)          # after exits, so closed trades are not rolled
        self._enter_at_open(i)
        self._check_stop(i)
        self._mark_to_market(i)
        self._apply_limits(i)
        p = self.position
        self.equity_curve.append(self.cash)
        self.held.append(p.direction if p else 0)
        self.leverage.append(p.lots * self.cfg["lot_size"] * p.last / self.cash if p else 0.0)


def run(nifty, votes, raw, cfg, start, end, signals=None):
    """Simulate from `start` to `end` with fresh capital. `signals` overrides the
    decision engine (used by the random-timing check)."""
    signals = engine.decide(votes, cfg) if signals is None else signals
    sim = Simulator(nifty, votes, raw, cfg, signals)
    indices = np.flatnonzero((nifty.index >= start) & (nifty.index <= end))
    previous = None
    for i in indices:
        day = nifty.index[i]
        sim.step(i, (day - previous).days if previous is not None else 1)
        previous = day

    days = nifty.index[indices]
    if sim.position:    # close what is left so trades add up to the final equity
        sim._close_position(indices[-1], sim.close[indices[-1]], "end of test")
        sim.equity_curve[-1] = sim.cash
    return Result(pd.Series(sim.equity_curve, index=days),
                  pd.DataFrame(sim.trades, columns=TRADE_COLUMNS),
                  pd.Series(sim.held, index=days), pd.Series(sim.leverage, index=days),
                  sim.total_cost, sim.events, sim.breakdown)
