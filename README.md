# NIFTY 5-Factor Trading Decision System
**Live app:** https://lucent-concha-fb46e4.netlify.app

Decides **BUY / SELL / STAY OUT** on NIFTY 50 after each day's close, explains why,
and backtests the rules with costs and risk limits. Simulation only, no real money.

## Setup (Python 3.10 or newer)

    pip install -r requirements.txt
    python run.py all

Then open `outputs/report.html` (results) and `outputs/dashboard.html` (web app). On Mac or Linux use `python3` and `pip3`.

## Commands

| Command | What it does |
|---|---|
| `python run.py all` | Full backtest, factor tests and report (about a minute) |
| `python run.py today` | Decision for the latest day in the data, with reasons |
| `python run.py explain 2024-06-04` | Decision and reasons for any date |
| `python -m pytest -q` | Tests, including a no-look-ahead check |

## Layout

    tds/config.py     every rule and number
    tds/data.py       loads the CSV files
    tds/factors.py    the five factors
    tds/engine.py     votes -> decision -> reason
    tds/backtest.py   orders, stops, sizing, targets, limits, costs
    tds/metrics.py    profit by period, win rate, drawdown
    tds/analysis.py   factor ablation, sensitivity, random-timing check
    tds/report.py     builds outputs/report.html
    tds/reasons.py    why each factor was chosen
    tds/robustness.py stress tests (continuous run, gaps, uncertainty)
    tds/dashboard.py  builds outputs/dashboard.html from tds/page.html
    data/             daily prices (included, so no downloading is needed)
    docs/             one-page summary, demo video, freeze record

## Data

Daily NIFTY 50, India VIX and large-cap stock prices originally from Yahoo Finance,
copied from the public repository github.com/tosif28mohammed-maker/market-data
(last day: 24 December 2026). For academic use.

## Method

* Develop 2010-2018, validate 2019-2022, test 2023-2026.
* Decision at the close, trade at the next open.
* `docs/FREEZE.txt` records file hashes and the time before the test was first run.

## Optional: rebuild the documents

    pip install reportlab
    python scripts/make_onepager.py
    python scripts/make_demo.py      # also needs ffmpeg

## Deploy the web app

`outputs/dashboard.html` is a complete website in one file. To get a public link, copy it into an
empty folder, rename it `index.html`, and drag the folder onto https://app.netlify.com/drop.
