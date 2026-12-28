"""Record docs/demo.mp4: a captioned walk through the real web app.

Needs: pip install playwright, playwright install chromium, and ffmpeg.
Run `python run.py all` first.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "outputs" / "results.json").read_text())["test"]

OVERLAY = """([text, terminal]) => {
  const make = (id, css) => { let e = document.getElementById(id);
    if (!e) { e = document.createElement('div'); e.id = id; document.body.append(e); }
    e.style.cssText = css; return e; };
  make('cap', 'position:fixed;left:0;right:0;bottom:0;padding:16px 28px;background:#0b1b33;color:#fff;font:600 21px/1.4 system-ui;z-index:9;min-height:92px').textContent = text;
  make('term', terminal ? 'position:fixed;left:60px;right:60px;top:70px;padding:22px;background:#111;color:#d7ffd9;font:15px/1.5 monospace;white-space:pre-wrap;border-radius:10px;z-index:8' : 'display:none').textContent = terminal || '';
  document.body.style.paddingBottom = '120px';
}"""


def command(*args):
    done = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def main():
    tests = command("-m", "pytest", "-q", "-p", "no:cacheprovider")
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 720},
                                      record_video_dir=tmp,
                                      record_video_size={"width": 1280, "height": 720})
        page = context.new_page()
        page.goto((ROOT / "outputs" / "dashboard.html").as_uri())

        def say(text, seconds, terminal=None):
            page.evaluate(OVERLAY, [text, terminal])
            page.wait_for_timeout(seconds * 1000)

        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        def scroll(y):
            page.evaluate("y => window.scrollTo({top: y, behavior: 'smooth'})", y)

        say("Our system says BUY, SELL or STAY OUT on NIFTY 50 after each day's close, and says why.", 7)
        say("Five factors each vote +1, 0 or -1. A total of +2 or more means BUY. -2 or less means SELL.", 5)
        scroll(280)
        say("Trend, momentum, fear (VIX), market breadth and our own tug-of-war vote.", 8)
        scroll(0)
        click("2024 election result")
        verdict = page.locator("#verdict").inner_text()
        say(f"4 June 2024, election result day: the system says {verdict}. SELL means exit and hold cash.", 6)
        scroll(280)
        say("Every vote comes with the number behind it.", 6)
        scroll(0)
        click("March 2020 crash")
        verdict = page.locator("#verdict").inner_text()
        say(f"12 March 2020, during the crash: {verdict}.", 5)
        for _ in range(3):
            click("Next day")
            page.wait_for_timeout(1200)
        click("Backtest results")
        say("Tested on 2023-2026, data not used to choose the rules. Costs and slippage are included.", 7)
        say(f"Honest result: {R['ours']['total_return']:+.1%} in total, against {R['buy_hold']['total_return']:+.1%} "
            "for just holding NIFTY.", 7)
        scroll(430)
        say(f"Largest drawdown {R['ours']['max_drawdown']:.1%} against {R['buy_hold']['max_drawdown']:.1%}, "
            "but we were also invested much less.", 7)
        say(f"It beats {R['beats_random']:.0%} of randomly timed copies. That is not convincing evidence of an edge.", 7)
        scroll(900)
        say("Every trade is listed with its profit and exit reason.", 5)
        scroll(0)
        click("Factors")
        say("Why each factor was chosen, and what the data actually said.", 7)
        scroll(520)
        say("Fear (VIX) hurt in all three periods. We report it instead of removing it after the test.", 7)
        scroll(0)
        click("Risk rules")
        say("1.5% planned risk per trade, stop-loss, monthly limits, 15% kill switch. Gaps can still lose more.", 8)
        say("Tests check look-ahead, costs, gaps and limits.", 6, "> python -m pytest -q\n\n" + tests)
        say("We could not prove an edge. We built a system that explains every decision and tests itself openly.", 7)

        context.close()
        video = page.video.path()
        browser.close()
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "23", "-movflags", "+faststart",
                        str(ROOT / "docs" / "demo.mp4")], check=True)


if __name__ == "__main__":
    main()
