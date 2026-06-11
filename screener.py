#!/usr/bin/env python3
"""Stock screener: ranks a list of tickers by momentum, trend, volatility
and liquidity using free Yahoo Finance data (via yfinance).

Usage:
    python screener.py                       # screen the default universe
    python screener.py AAPL MSFT NVDA AMD    # screen specific tickers
    python screener.py --file watchlist.txt  # tickers from a file (one per line)
    python screener.py --top 10              # show only the top 10
    python screener.py --demo                # offline demo with synthetic data

NOT financial advice. A high score means "strong recent price behavior",
not "guaranteed to go up". Always do your own research.
"""

import argparse
import sys
import zlib

import numpy as np
import pandas as pd

# A reasonable starter universe: liquid large caps across sectors + broad ETFs.
DEFAULT_UNIVERSE = [
    # Broad market / sector ETFs
    "SPY", "QQQ", "VTI", "IWM", "XLE", "XLF", "XLK", "XLV",
    # Mega-cap tech
    "AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA", "AVGO",
    # Semis / hardware
    "AMD", "INTC", "MU", "QCOM", "TSM",
    # Software / internet
    "CRM", "ORCL", "ADBE", "NFLX", "UBER", "SHOP", "PLTR",
    # Financials
    "JPM", "BAC", "GS", "V", "MA", "AXP",
    # Healthcare
    "UNH", "JNJ", "LLY", "PFE", "ABBV",
    # Consumer
    "WMT", "COST", "HD", "MCD", "NKE", "SBUX", "DIS",
    # Industrials / energy
    "CAT", "BA", "GE", "XOM", "CVX",
]

LOOKBACK_PERIOD = "1y"
TRADING_DAYS = {"1m": 21, "3m": 63, "6m": 126}


def fetch_history(tickers: list[str]) -> dict[str, pd.DataFrame]:
    """Download ~1 year of daily OHLCV for each ticker from Yahoo Finance."""
    import yfinance as yf

    print(f"Fetching {LOOKBACK_PERIOD} of data for {len(tickers)} tickers...",
          file=sys.stderr)
    raw = yf.download(tickers, period=LOOKBACK_PERIOD, auto_adjust=True,
                      group_by="ticker", progress=False, threads=True)
    out = {}
    for t in tickers:
        try:
            df = raw[t].dropna() if len(tickers) > 1 else raw.dropna()
        except KeyError:
            continue
        if len(df) >= 60:  # need a few months of data to score
            out[t] = df
    return out


def demo_history(tickers: list[str]) -> dict[str, pd.DataFrame]:
    """Generate deterministic synthetic price data so the screener can be
    demoed without network access."""
    out = {}
    dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=252)
    for t in tickers:
        rng = np.random.default_rng(zlib.crc32(t.encode()))
        drift = rng.normal(0.0004, 0.0008)
        vol = rng.uniform(0.01, 0.03)
        returns = rng.normal(drift, vol, len(dates))
        close = 100 * np.exp(np.cumsum(returns))
        volume = rng.integers(1_000_000, 50_000_000, len(dates)).astype(float)
        out[t] = pd.DataFrame({"Close": close, "Volume": volume}, index=dates)
    return out


def compute_metrics(ticker: str, df: pd.DataFrame) -> dict:
    close, volume = df["Close"], df["Volume"]
    price = close.iloc[-1]

    def ret(days: int) -> float:
        if len(close) <= days:
            return np.nan
        return (price / close.iloc[-days - 1] - 1) * 100

    ma50 = close.rolling(50).mean().iloc[-1]
    ma200 = close.rolling(200).mean().iloc[-1] if len(close) >= 200 else np.nan
    high_52w = close.max()
    daily_ret = close.pct_change().dropna()

    return {
        "ticker": ticker,
        "price": price,
        "ret_1m": ret(TRADING_DAYS["1m"]),
        "ret_3m": ret(TRADING_DAYS["3m"]),
        "ret_6m": ret(TRADING_DAYS["6m"]),
        "off_high": (price / high_52w - 1) * 100,   # % below 52-week high
        "above_ma50": price > ma50,
        "uptrend": bool(ma50 > ma200) if not np.isnan(ma200) else price > ma50,
        "volatility": daily_ret.std() * np.sqrt(252) * 100,  # annualized %
        "dollar_vol": (close * volume).tail(21).mean(),      # avg daily $ volume
    }


def score(table: pd.DataFrame) -> pd.DataFrame:
    """Composite 0-100 score from percentile ranks across the screened set."""
    def pct(col, ascending=True):
        return table[col].rank(pct=True, ascending=ascending) * 100

    momentum = (pct("ret_1m") * 0.4 + pct("ret_3m") * 0.35
                + pct("ret_6m") * 0.25)
    trend = (pct("off_high") * 0.5                    # closer to 52w high = better
             + table["above_ma50"].astype(float) * 25
             + table["uptrend"].astype(float) * 25)
    stability = pct("volatility", ascending=False)    # lower vol = better
    liquidity = pct("dollar_vol")

    table["score"] = (momentum * 0.40 + trend * 0.30
                      + stability * 0.15 + liquidity * 0.15).round(1)
    return table.sort_values("score", ascending=False).reset_index(drop=True)


def fmt_table(table: pd.DataFrame, top: int) -> str:
    from tabulate import tabulate

    view = table.head(top).copy()
    view.index = view.index + 1
    rows = []
    for rank, r in view.iterrows():
        rows.append([
            rank, r.ticker, f"${r.price:,.2f}",
            f"{r.ret_1m:+.1f}%", f"{r.ret_3m:+.1f}%",
            f"{r.ret_6m:+.1f}%" if not np.isnan(r.ret_6m) else "n/a",
            f"{r.off_high:.1f}%",
            "UP" if r.uptrend else "down",
            f"{r.volatility:.0f}%",
            f"${r.dollar_vol / 1e6:,.0f}M",
            r.score,
        ])
    headers = ["#", "Ticker", "Price", "1M", "3M", "6M",
               "vs 52wH", "Trend", "Vol(ann)", "Avg $Vol", "Score"]
    return tabulate(rows, headers=headers, tablefmt="rounded_outline")


def main() -> int:
    p = argparse.ArgumentParser(description="Momentum/trend stock screener")
    p.add_argument("tickers", nargs="*", help="tickers to screen (default: built-in universe)")
    p.add_argument("--file", help="file with one ticker per line")
    p.add_argument("--top", type=int, default=20, help="rows to display (default 20)")
    p.add_argument("--demo", action="store_true",
                   help="use synthetic offline data (no network needed)")
    p.add_argument("--save", metavar="CSV",
                   help="append today's results to a CSV file to track over time")
    args = p.parse_args()

    tickers = [t.upper() for t in args.tickers]
    if args.file:
        with open(args.file) as f:
            tickers += [line.strip().upper() for line in f
                        if line.strip() and not line.startswith("#")]
    if not tickers:
        tickers = DEFAULT_UNIVERSE

    history = demo_history(tickers) if args.demo else fetch_history(tickers)
    if not history:
        print("No data returned — check tickers and network connection.",
              file=sys.stderr)
        return 1

    table = pd.DataFrame([compute_metrics(t, df) for t, df in history.items()])
    table = score(table)

    if args.save:
        import os
        snapshot = table.copy()
        snapshot.insert(0, "rank", snapshot.index + 1)
        snapshot.insert(0, "date", pd.Timestamp.today().strftime("%Y-%m-%d"))
        snapshot.to_csv(args.save, mode="a", index=False,
                        header=not os.path.exists(args.save),
                        float_format="%.2f")
        print(f"Saved snapshot to {args.save}", file=sys.stderr)

    if args.demo:
        print("\n*** DEMO MODE: synthetic data, not real prices ***")
    print(fmt_table(table, args.top))
    print("\nScore = 40% momentum + 30% trend + 15% low volatility + 15% liquidity")
    print("This is a research tool, not financial advice.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
