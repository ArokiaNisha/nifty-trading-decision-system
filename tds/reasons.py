"""Why each factor was chosen, and what the backtest said. Used in the report."""

REASONS = [
    ("Trend", "Prices above a rising long average have tended to keep rising in many markets "
     "(time-series momentum, Moskowitz, Ooi and Pedersen 2012). It stops us buying into a long fall.",
     "Weak. Over the next 10 days, NIFTY did better after bearish trend votes: it bounced."),
    ("Momentum", "The last 3 months show whether buyers are in control now, faster than a 200-day "
     "average can (Jegadeesh and Titman 1993 found this effect in stocks).",
     "Mixed. Removing it hurt in validation and test, helped in development."),
    ("Fear (India VIX)", "VIX comes from option prices, so it is information the index price does "
     "not contain. High fear means larger moves and larger gap risk.",
     "Did not help returns. Removing it improved all three periods: fear was often followed by recovery."),
    ("Breadth", "If only a few heavy stocks lift the index, the rise is fragile. Counting stocks "
     "above their own average measures participation.",
     "Mixed. Removing it hurt in validation and test."),
    ("Tug-of-war (our own)", "Overnight gaps react to global news; open-to-close trading shows what "
     "buyers and sellers did with that news during the day. Unusual intraday strength suggests "
     "steady demand. Research on overnight versus intraday returns (Lou, Polk and Skouras 2019) "
     "studied this split and used the phrase tug of war. The split and name come from there; "
     "the 20-day, past-year z-score vote is our own construction.",
     "The only factor where +1 beat -1 in all three periods. The gaps are small and not proven."),
]
