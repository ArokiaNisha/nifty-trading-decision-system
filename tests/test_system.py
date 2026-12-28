import numpy as np
import pandas as pd
import pytest

from tds import backtest, data, engine, factors, metrics
from tds.config import CONFIG


@pytest.fixture(scope="module")
def market():
    return data.load()


@pytest.fixture(scope="module")
def signals(market):
    return factors.compute(*market, CONFIG)


def test_no_lookahead(market, signals):
    """Deleting the future must not change any past factor vote."""
    nifty, vix, stocks = market
    cut = "2018-06-29"
    votes, raw = factors.compute(nifty[:cut], vix[:cut], stocks[:cut], CONFIG)
    pd.testing.assert_frame_equal(votes, signals[0][:cut])
    pd.testing.assert_frame_equal(raw, signals[1][:cut])


def test_past_trades_do_not_depend_on_future(market, signals):
    nifty = market[0]
    a = backtest.run(nifty, *signals, CONFIG, "2015-01-01", "2017-12-31")
    b = backtest.run(nifty, *signals, CONFIG, "2015-01-01", "2019-12-31")
    cut = "2017-11-30"
    pd.testing.assert_series_equal(a.equity[:cut], b.equity[:cut])


def test_trades_add_up_to_equity(market, signals):
    r = backtest.run(market[0], *signals, CONFIG, "2015-01-01", "2018-12-31")
    assert CONFIG["capital"] + r.trades.pnl.sum() == pytest.approx(r.equity.iloc[-1], abs=5)


def test_position_size_respects_risk_and_leverage():
    lots = backtest.position_size(10_000_000, 25_000, 600, CONFIG)
    assert lots * 65 * 600 <= 0.015 * 10_000_000
    assert backtest.position_size(10_000_000, 25_000, 1, CONFIG) * 65 * 25_000 <= 20_000_000
    assert backtest.position_size(100_000, 25_000, 600, CONFIG) == 0


def test_selling_costs_more_than_buying():
    assert backtest.order_cost(1_000_000, -1, CONFIG) > backtest.order_cost(1_000_000, 1, CONFIG)


def test_decision_thresholds():
    idx = pd.date_range("2020-01-01", periods=4)
    votes = pd.DataFrame([[1, 1, 0, 0, 0], [-1, -1, -1, 0, 0], [1, 0, 0, 0, 0],
                          [1, 1, 1, 1, np.nan]], columns=CONFIG["factors"], index=idx)
    assert list(engine.decide(votes, CONFIG).decision) == ["BUY", "SELL", "STAY OUT", "STAY OUT"]


def test_no_short_trades_when_disabled(market, signals):
    r = backtest.run(market[0], *signals, CONFIG, "2010-01-01", "2018-12-31")
    assert set(r.trades.side) <= {"LONG"}


def test_gap_through_stop_fills_at_open():
    idx = pd.bdate_range("2020-01-01", periods=30)
    px = np.full(30, 10_000.0)
    nifty = pd.DataFrame({"open": px, "high": px + 50, "low": px - 50, "close": px}, index=idx)
    nifty.iloc[25] = [9_000, 9_050, 8_950, 9_000]          # crash overnight
    votes = pd.DataFrame(1.0, index=idx, columns=CONFIG["factors"])
    r = backtest.run(nifty, votes, votes * 0.1, CONFIG, idx[20], idx[-1])
    first = r.trades.iloc[0]
    assert first.exit_reason == "stop-loss (gap)" and first.exit < 9_000.0 + 1


def test_summary_keys(market, signals):
    r = backtest.run(market[0], *signals, CONFIG, "2016-01-01", "2016-12-31")
    s = metrics.summary(r, CONFIG)
    assert s["max_drawdown"] <= 0 <= s["win_rate"] <= 1


def _flat_market(n=45):
    idx = pd.bdate_range("2020-01-01", periods=n)
    px = np.full(n, 10_000.0)
    return pd.DataFrame({"open": px, "high": px + 50, "low": px - 50, "close": px}, index=idx)


def test_monthly_target_stops_new_trades():
    nifty = _flat_market()
    nifty.loc[nifty.index[24]:, ["open", "high", "low", "close"]] *= 1.10     # big rally
    votes = pd.DataFrame(1.0, index=nifty.index, columns=CONFIG["factors"])
    cfg = {**CONFIG, "max_leverage": 2.0, "risk_per_trade": 0.05}
    r = backtest.run(nifty, votes, votes * 0.1, cfg, nifty.index[20], nifty.index[-1])
    hit = next(day for day, event in r.events if event == "monthly target reached")
    same_month = (r.trades.entry_date > hit) & (r.trades.entry_date.dt.month == hit.month)
    assert not same_month.any()


def test_kill_switch_stops_trading_for_good():
    nifty = _flat_market()
    nifty.loc[nifty.index[24]:, ["open", "high", "low", "close"]] *= 0.70     # crash
    votes = pd.DataFrame(1.0, index=nifty.index, columns=CONFIG["factors"])
    cfg = {**CONFIG, "risk_per_trade": 0.20}
    r = backtest.run(nifty, votes, votes * 0.1, cfg, nifty.index[20], nifty.index[-1])
    assert any(event.startswith("KILL") for _, event in r.events)
    assert (r.position[nifty.index[26]:] == 0).all()


def test_monthly_loss_limit_closes_and_blocks():
    nifty = _flat_market()
    nifty.loc[nifty.index[24]:, ["open", "high", "low", "close"]] *= 0.90
    votes = pd.DataFrame(1.0, index=nifty.index, columns=CONFIG["factors"])
    cfg = {**CONFIG, "risk_per_trade": 0.05, "max_drawdown": 0.90}
    r = backtest.run(nifty, votes, votes * 0.1, cfg, nifty.index[20], nifty.index[-1])
    hit = next(day for day, event in r.events if event == "monthly loss limit hit")
    same_month = (r.trades.entry_date > hit) & (r.trades.entry_date.dt.month == hit.month)
    assert not same_month.any()


def test_no_carry_for_nights_before_entry():
    nifty = _flat_market()
    votes = pd.DataFrame(1.0, index=nifty.index, columns=CONFIG["factors"])
    free = {"slippage": 0, "stt_sell": 0, "stamp_buy": 0, "exchange_fee": 0, "sebi_fee": 0,
            "brokerage_per_order": 0}
    monday = next(d for d in nifty.index[20:] if d.day_of_week == 0)
    r = backtest.run(nifty, votes, votes * 0.1, {**CONFIG, **free}, monday, monday)
    assert r.costs == 0


def test_costs_fit_inside_risk_budget():
    lots = backtest.position_size(10_000_000, 25_000, 600, CONFIG)
    loss = lots * 65 * (600 + backtest.round_trip_cost(25_000, CONFIG))
    assert loss <= 0.015 * 10_000_000


def test_cost_breakdown_adds_up(market, signals):
    r = backtest.run(market[0], *signals, CONFIG, "2016-01-01", "2018-12-31")
    assert sum(r.breakdown.values()) == pytest.approx(r.costs, rel=1e-9)


def test_extreme_gap_can_exceed_budget_and_is_recorded():
    nifty = _flat_market()
    nifty.iloc[25:] *= 0.85                                   # 15% overnight crash
    votes = pd.DataFrame(1.0, index=nifty.index, columns=CONFIG["factors"])
    r = backtest.run(nifty, votes, votes * 0.1, CONFIG, nifty.index[20], nifty.index[24 + 3])
    first = r.trades.iloc[0]
    assert first.exit_reason == "stop-loss (gap)"
    assert -first.return_on_equity > first.planned_risk
