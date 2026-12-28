"""Load the daily price files that ship in data/."""
from pathlib import Path
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"


def _read(path):
    df = pd.read_csv(path, parse_dates=["date"]).set_index("date").sort_index()
    return df[~df.index.duplicated()]


def load(data_dir=DATA):
    """Return (nifty OHLC, India VIX close, stock closes) on NIFTY's trading days."""
    data_dir = Path(data_dir)
    nifty = _read(data_dir / "NIFTY.csv")[["open", "high", "low", "close"]].dropna()
    vix = _read(data_dir / "INDIAVIX.csv")["close"].reindex(nifty.index).ffill(limit=3)
    stocks = pd.DataFrame(
        {p.stem: _read(p)["adj"] for p in sorted((data_dir / "stocks").glob("*.csv"))}
    ).reindex(nifty.index)
    return nifty, vix, stocks
