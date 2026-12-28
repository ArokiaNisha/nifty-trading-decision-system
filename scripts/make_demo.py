"""Render docs/demo.mp4, a silent captioned demo, from real outputs. Needs ffmpeg."""
import base64
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "outputs" / "results.json").read_text())
charts = re.findall(r"base64,([^\"]+)", (ROOT / "outputs" / "report.html").read_text(encoding="utf-8"))


def run(*args):
    return subprocess.run([sys.executable, "run.py", *args], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()


def slide(path, heading, text="", image=None, mono=False):
    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor="white")
    fig.text(.05, .91, heading, fontsize=26, weight="bold", color="#1d4ed8", va="center")
    if image is not None:
        ax = fig.add_axes([.04, .03, .92, .68])
        ax.imshow(plt.imread(io.BytesIO(base64.b64decode(image)), format="png"))
        ax.axis("off")
        fig.text(.05, .80, text, fontsize=16, va="center")
    elif mono:
        lines = []
        for line in text.splitlines():
            lines += textwrap.wrap(line, 92, subsequent_indent="      ") or [""]
        fig.text(.05, .81, "\n".join(lines), fontsize=15, family="DejaVu Sans Mono", va="top",
                 linespacing=1.6, parse_math=False)
    else:
        fig.text(.05, .78, text, fontsize=19, va="top", linespacing=1.9, parse_math=False)
    fig.savefig(path)
    plt.close(fig)


rows = "Return per year / largest drawdown\n\n" + "period            our system          buy and hold\n" + "\n".join(
    f"{name:<18}" + "".join(f"{R[k][w]['cagr']:+.1%} / {R[k][w]['max_drawdown']:.1%}".ljust(20)
                            for w in ("ours", "buy_hold"))
    for k, name in [("develop", "2010-18"), ("validate", "2019-22"), ("test", "2023-26 (unseen)")])

SLIDES = [
    (7, dict(heading="NIFTY 5-Factor Decision System",
             text="Each evening: BUY, SELL or STAY OUT, with the reason.\n\nDaily data 2007-2026. Simulation only.")),
    (12, dict(heading="Five factors, one vote each",
              text="1. Trend: price against 50 and 200-day averages\n2. Momentum: 3-month return\n"
                   "3. Fear: India VIX percentile\n4. Breadth: share of large stocks above 50-day average\n"
                   "5. Tug-of-war (our own): intraday move minus overnight move\n\n"
                   "Total +2 or more = BUY.  -2 or less = SELL.  Else STAY OUT.")),
    (10, dict(heading="python run.py today", text=run("today"), mono=True)),
    (10, dict(heading="python run.py explain 2024-06-04", text=run("explain", "2024-06-04"), mono=True)),
    (9, dict(heading="Risk rules",
             text="1.5% of equity planned loss per trade\nStop 2.5 ATR, trailing 3 ATR, leverage at most 2x\n"
                  "+4% month: stop for the month.  -4% month: stop for the month.\n15% drawdown: kill switch\n"
                  "Costs, slippage, monthly roll and carry included")),
    (12, dict(heading="Unseen test, 2023-2026", image=charts[4],
              text="Blue: our system.  Red: version 1 with shorts.  Grey: buy and hold.")),
    (12, dict(heading="All periods", text=rows, mono=True)),
    (12, dict(heading="What we learned",
              text=f"No convincing edge: beat {R['test']['beats_random']:.0%} of randomly timed copies on unseen data.\n"
                   "Version 1 lost money shorting, so SELL now means exit to cash.\n"
                   "VIX hurt results in every period.\nThe factors overlap, so five votes are not five opinions.\n"
                   "We report this openly instead of tuning until it looks good.")),
]

if not shutil.which("ffmpeg"):
    sys.exit("ffmpeg is not installed.")
with tempfile.TemporaryDirectory() as tmp:
    listing = []
    for i, (seconds, kwargs) in enumerate(SLIDES):
        slide(f"{tmp}/{i}.png", **kwargs)
        listing.append(f"file '{i}.png'\nduration {seconds}")
    listing.append(f"file '{len(SLIDES) - 1}.png'")
    Path(tmp, "list.txt").write_text("\n".join(listing))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", f"{tmp}/list.txt",
                    "-vf", "fps=10,format=yuv420p", "-c:v", "libx264",
                    str(ROOT / "docs" / "demo.mp4")], check=True)
