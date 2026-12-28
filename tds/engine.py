"""Decision engine: add up the votes and explain the answer."""
import pandas as pd

LABEL = {
    "trend": "Trend",
    "momentum": "Momentum",
    "volatility": "Fear (VIX)",
    "breadth": "Breadth",
    "tug_of_war": "Tug-of-war",
}
FORMAT = {
    "trend": "price {:+.1%} vs 200-day average",
    "momentum": "{:+.1%} over 3 months",
    "volatility": "VIX percentile {:.0%}",
    "breadth": "{:.0%} of stocks above 50-day average",
    "tug_of_war": "intraday-vs-overnight z = {:+.2f}",
}


def decide(votes, cfg):
    """Total score and decision per day, using only the factors in cfg['factors']."""
    used = votes[cfg["factors"]]
    score = used.sum(axis=1).where(used.notna().all(axis=1))
    decision = pd.Series("STAY OUT", index=votes.index)
    decision[score >= cfg["enter_score"]] = "BUY"
    decision[score <= -cfg["enter_score"]] = "SELL"
    return pd.DataFrame({"score": score, "decision": decision})


def explain(date, votes, raw, cfg):
    """Plain-English reason for the decision made at the close of `date`."""
    parts = []
    for name in cfg["factors"]:
        vote, value = votes.at[date, name], raw.at[date, name]
        if pd.isna(vote):
            parts.append(f"{LABEL[name]}: not enough history")
        else:
            parts.append(f"{LABEL[name]} {int(vote):+d} ({FORMAT[name].format(value)})")
    return "; ".join(parts)
