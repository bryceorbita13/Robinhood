# Stock Screener

A simple momentum/trend stock screener for building a daily watchlist. It pulls
free market data from Yahoo Finance, scores each ticker on recent price
behavior, and prints a ranked table.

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

# Try it without internet (synthetic data)
python screener.py --demo
```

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
