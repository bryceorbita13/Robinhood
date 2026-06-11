# Stock Screener & Paper Trading

Two tools for learning to invest without losing real money:

- **`screener.py`** — pulls free market data from Yahoo Finance, scores each
  ticker on recent price behavior, and prints a ranked watchlist.
- **`paper.py`** — a paper-trading simulator: practice buying and selling
  with fake money and track your P&L, fractional shares included.

> **Not financial advice.** A high score means "strong recent price behavior,"
> not "guaranteed profit." Past performance does not predict future results.
> Only invest money you can afford to lose.

## Setup

```bash
pip install -r requirements.txt
```

## Usage

```bash
# Screen the built-in universe (~45 liquid large caps + broad ETFs)
python screener.py

# Screen specific tickers
python screener.py AAPL MSFT NVDA AMD PLTR

# Screen tickers from a file (one per line, # for comments)
python screener.py --file my_watchlist.txt

# Show only the top 10
python screener.py --top 10

# Append today's full results to a CSV to track rankings over time
python screener.py --save history.csv

# Try it without internet (synthetic data)
python screener.py --demo
```

## Paper trading

```bash
python paper.py init --cash 100     # start with $100 of fake money
python paper.py buy AAPL 25         # buy $25 of AAPL at the latest price
python paper.py buy SPY 50          # fractional shares, like Robinhood
python paper.py sell AAPL 10        # sell $10 worth
python paper.py sell AAPL --all     # close the position
python paper.py status              # positions, P&L, total return
python paper.py log                 # every trade you've made
```

The portfolio lives in `portfolio.json` (git-ignored). Use `--portfolio
other.json` to run multiple portfolios, and `--demo` to test offline with
synthetic prices (don't mix demo and live trades in one portfolio).

A good way to use the two together: run the screener, pick a couple of
names from the top of the table that you actually understand, "buy" them
with paper money, then check `status` over the following weeks to see how
your picks — and your reasoning — hold up.

## How the score works

Each ticker gets a 0–100 composite score relative to the other tickers
being screened:

| Component | Weight | What it measures |
|---|---|---|
| Momentum | 40% | 1-, 3-, and 6-month price returns |
| Trend | 30% | Distance from 52-week high, price vs 50-day MA, 50-day vs 200-day MA |
| Stability | 15% | Lower annualized volatility scores higher |
| Liquidity | 15% | Average daily dollar volume (easier to buy/sell) |

## Reading the output

- **1M / 3M / 6M** — price return over that window
- **vs 52wH** — how far below the 52-week high the price is (0% = at the high)
- **Trend** — `UP` when the 50-day moving average is above the 200-day
- **Vol(ann)** — annualized volatility; higher = bumpier ride
- **Avg $Vol** — average daily dollar volume over the last month
