"""Every tunable number lives here.

Version 1 was fixed before any backtest. After it lost money on 2010-2018, ONE rule
was changed (allow_short: True -> False) using 2010-2022 only. The 2023-2026 test
period was run after that change and has not been used to tune anything.

To change a rule, edit this file only, then run:  python run.py all
"""

CONFIG = {
    # ---- data splits (inclusive) ----
    "periods": {
        "develop":  ("2010-01-01", "2018-12-31"),
        "validate": ("2019-01-01", "2022-12-31"),
        "test":     ("2023-01-01", "2026-12-31"),   # unseen until the final run
    },

    # ---- factors: each one votes +1 (bullish), 0 (no view) or -1 (bearish) ----
    "factors": ["trend", "momentum", "volatility", "breadth", "tug_of_war"],
    "trend_fast": 50,
    "trend_slow": 200,
    "mom_days": 63,            # about 3 months
    "mom_band": 0.03,          # +/- 3%
    "vix_window": 252,
    "vix_calm": 0.40,          # VIX percentile below this = bullish
    "vix_fear": 0.80,          # VIX percentile above this = bearish
    "breadth_ma": 50,
    "breadth_bull": 0.60,
    "breadth_bear": 0.40,
    "breadth_min_stocks": 30,
    "tow_days": 20,
    "tow_window": 252,
    "tow_z": 0.5,

    # ---- decision engine ----
    "enter_score": 2,          # BUY if total >= +2, SELL if total <= -2
    "exit_score": 0,           # close a long if total <= 0 (short if >= 0)
    "allow_short": False,      # False: SELL means "exit and hold cash" (version 1: True)

    # ---- position size, stops, targets, limits ----
    "capital": 10_000_000,     # Rs 1 crore, simulated
    "lot_size": 65,            # NIFTY futures lot (Jan 2026 onwards)
    "risk_per_trade": 0.015,   # max planned loss per trade: 1.5% of equity
    "max_leverage": 2.0,       # position value / equity
    "size_includes_costs": True,  # count round-trip fees and slippage inside the 1.5% risk
    "atr_days": 14,
    "stop_atr": 2.5,           # initial stop distance
    "trail_atr": 3.0,          # trailing stop from best close
    "monthly_target": 0.04,    # +4% in a month: book it, stop until next month
    "monthly_loss_limit": 0.04,# -4% in a month: stop until next month
    "max_drawdown": 0.15,      # -15% from the peak: kill switch, stop trading

    # ---- trading costs (NSE index futures, 2026 rates applied to all years) ----
    "brokerage_per_order": 20.0,
    "stt_sell": 0.0005,        # 0.05% from 1 April 2026
    "exchange_fee": 0.0000183,
    "sebi_fee": 0.000001,
    "stamp_buy": 0.00002,
    "gst": 0.18,
    "slippage": 0.0002,        # 0.02% per side, about 5 index points
    "long_carry": 0.055,       # yearly futures premium paid by longs; shorts get 0
}
