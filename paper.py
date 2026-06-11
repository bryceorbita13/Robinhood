#!/usr/bin/env python3
"""Paper-trading simulator: practice buying and selling stocks with fake
money before risking real dollars. Supports fractional shares, like
Robinhood, and stores everything in a local JSON file.

Usage:
    python paper.py init --cash 100        # start a portfolio with $100
    python paper.py buy AAPL 25            # buy $25 of AAPL
    python paper.py sell AAPL 10           # sell $10 worth of AAPL
    python paper.py sell AAPL --all        # close the whole position
    python paper.py status                 # positions, P&L, total value
    python paper.py log                    # transaction history

Add --demo to any command to use synthetic offline prices (for testing
without internet). Don't mix demo and live trades in the same portfolio.

NOT financial advice. It's a sandbox for learning, with fake money.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

PORTFOLIO_FILE = "portfolio.json"


def get_prices(tickers: list[str], demo: bool) -> dict[str, float]:
    """Latest closing price for each ticker."""
    if not tickers:
        return {}
    if demo:
        from screener import demo_history
        return {t: h["Close"].iloc[-1] for t, h in demo_history(tickers).items()}

    import yfinance as yf
    raw = yf.download(tickers, period="5d", auto_adjust=True,
                      group_by="ticker", progress=False)
    prices = {}
    for t in tickers:
        try:
            close = (raw[t] if len(tickers) > 1 else raw)["Close"].dropna()
            if len(close):
                prices[t] = float(close.iloc[-1])
        except KeyError:
            pass
    return prices


def load(path: str) -> dict:
    if not os.path.exists(path):
        sys.exit(f"No portfolio at {path}. Run: python paper.py init --cash 100")
    with open(path) as f:
        return json.load(f)


def save(path: str, pf: dict) -> None:
    with open(path, "w") as f:
        json.dump(pf, f, indent=2)


def record(pf: dict, action: str, ticker: str, shares: float,
           price: float, amount: float) -> None:
    pf["transactions"].append({
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "action": action, "ticker": ticker,
        "shares": round(shares, 6), "price": round(price, 2),
        "amount": round(amount, 2),
    })


def cmd_init(args) -> None:
    if os.path.exists(args.portfolio) and not args.force:
        sys.exit(f"{args.portfolio} already exists. Use --force to start over.")
    save(args.portfolio, {
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "starting_cash": args.cash,
        "cash": args.cash,
        "positions": {},
        "transactions": [],
    })
    print(f"Portfolio created with ${args.cash:,.2f} of paper money.")


def cmd_buy(args) -> None:
    pf = load(args.portfolio)
    ticker, amount = args.ticker.upper(), args.amount
    if amount <= 0:
        sys.exit("Amount must be positive.")
    if amount > pf["cash"] + 1e-9:
        sys.exit(f"Not enough cash: ${pf['cash']:,.2f} available, "
                 f"${amount:,.2f} requested.")

    prices = get_prices([ticker], args.demo)
    if ticker not in prices:
        sys.exit(f"Could not get a price for {ticker}.")
    price = prices[ticker]
    shares = amount / price

    pos = pf["positions"].setdefault(ticker, {"shares": 0.0, "cost": 0.0})
    pos["shares"] += shares
    pos["cost"] += amount
    pf["cash"] -= amount
    record(pf, "BUY", ticker, shares, price, amount)
    save(args.portfolio, pf)
    print(f"Bought {shares:.6f} {ticker} @ ${price:,.2f} "
          f"(${amount:,.2f}). Cash left: ${pf['cash']:,.2f}")


def cmd_sell(args) -> None:
    pf = load(args.portfolio)
    ticker = args.ticker.upper()
    pos = pf["positions"].get(ticker)
    if not pos or pos["shares"] <= 0:
        sys.exit(f"You don't hold any {ticker}.")

    prices = get_prices([ticker], args.demo)
    if ticker not in prices:
        sys.exit(f"Could not get a price for {ticker}.")
    price = prices[ticker]
    value = pos["shares"] * price

    if args.all:
        amount = value
    elif args.amount is None:
        sys.exit("Specify a dollar amount or --all.")
    elif args.amount <= 0:
        sys.exit("Amount must be positive.")
    elif args.amount > value + 1e-9:
        sys.exit(f"Position is only worth ${value:,.2f}.")
    else:
        amount = args.amount

    shares = amount / price
    frac = shares / pos["shares"]
    pos["cost"] *= (1 - frac)
    pos["shares"] -= shares
    if pos["shares"] < 1e-9:
        del pf["positions"][ticker]
    pf["cash"] += amount
    record(pf, "SELL", ticker, shares, price, amount)
    save(args.portfolio, pf)
    print(f"Sold {shares:.6f} {ticker} @ ${price:,.2f} "
          f"(${amount:,.2f}). Cash now: ${pf['cash']:,.2f}")


def cmd_status(args) -> None:
    from tabulate import tabulate

    pf = load(args.portfolio)
    tickers = list(pf["positions"])
    prices = get_prices(tickers, args.demo)

    rows, total_value = [], pf["cash"]
    for t in tickers:
        pos = pf["positions"][t]
        price = prices.get(t)
        if price is None:
            rows.append([t, f"{pos['shares']:.6f}", "?", "?", "?", "?"])
            continue
        value = pos["shares"] * price
        pnl = value - pos["cost"]
        total_value += value
        rows.append([t, f"{pos['shares']:.6f}", f"${price:,.2f}",
                     f"${value:,.2f}", f"${pnl:+,.2f}",
                     f"{pnl / pos['cost'] * 100:+.1f}%" if pos["cost"] else "n/a"])

    if rows:
        print(tabulate(rows, headers=["Ticker", "Shares", "Price", "Value",
                                      "P&L", "P&L %"],
                       tablefmt="rounded_outline"))
    else:
        print("No open positions.")

    start = pf["starting_cash"]
    total_pnl = total_value - start
    print(f"\nCash:        ${pf['cash']:,.2f}")
    print(f"Total value: ${total_value:,.2f}")
    print(f"Return:      ${total_pnl:+,.2f} ({total_pnl / start * 100:+.1f}%) "
          f"since {pf['created']}")
    if args.demo:
        print("(demo prices — synthetic, not real)")


def cmd_log(args) -> None:
    from tabulate import tabulate

    pf = load(args.portfolio)
    if not pf["transactions"]:
        print("No transactions yet.")
        return
    rows = [[x["time"], x["action"], x["ticker"], f"{x['shares']:.6f}",
             f"${x['price']:,.2f}", f"${x['amount']:,.2f}"]
            for x in pf["transactions"]]
    print(tabulate(rows, headers=["Time", "Action", "Ticker", "Shares",
                                  "Price", "Amount"],
                   tablefmt="rounded_outline"))


def main() -> None:
    p = argparse.ArgumentParser(description="Paper-trading simulator (fake money)")
    p.add_argument("--portfolio", default=PORTFOLIO_FILE,
                   help=f"portfolio file (default {PORTFOLIO_FILE})")
    p.add_argument("--demo", action="store_true",
                   help="use synthetic offline prices")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("init", help="create a new portfolio")
    sp.add_argument("--cash", type=float, default=100.0,
                    help="starting paper cash (default $100)")
    sp.add_argument("--force", action="store_true",
                    help="overwrite an existing portfolio")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("buy", help="buy a dollar amount of a stock")
    sp.add_argument("ticker")
    sp.add_argument("amount", type=float, help="dollars to invest")
    sp.set_defaults(func=cmd_buy)

    sp = sub.add_parser("sell", help="sell a dollar amount of a position")
    sp.add_argument("ticker")
    sp.add_argument("amount", type=float, nargs="?",
                    help="dollars to sell (or use --all)")
    sp.add_argument("--all", action="store_true", help="sell the whole position")
    sp.set_defaults(func=cmd_sell)

    sub.add_parser("status", help="show positions and P&L").set_defaults(func=cmd_status)
    sub.add_parser("log", help="show transaction history").set_defaults(func=cmd_log)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
