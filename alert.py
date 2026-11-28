"""
alert.py - scans ~100 big US stocks, sends a phone notification with the
strongest trends plus your own watchlist. It NEVER trades.
You decide whether to trade, and how much.
Schedule it daily after the market closes.
"""
import os
import requests
import yfinance as yf

TOPIC = os.environ.get("NTFY_TOPIC", "")
TOP_N = int(os.environ.get("TOP_N", "5"))
WATCHLIST = [s.strip().upper() for s in
             os.environ.get("WATCHLIST", "").split(",") if s.strip()]

UNIVERSE = """
AAPL MSFT NVDA AMZN GOOGL META TSLA AVGO BRK-B JPM LLY V XOM UNH MA COST HD PG
JNJ ABBV WMT NFLX BAC CRM ORCL CVX MRK KO AMD PEP TMO ADBE LIN CSCO ACN MCD ABT
WFC DIS GE IBM QCOM CAT INTU TXN AMGN VZ PM ISRG NOW UBER BKNG GS SPGI RTX HON
LOW NEE AXP PFE T BLK UNP DE ELV MU LRCX AMAT ADI PANW KLAC ANET SBUX GILD MDT
ADP CB MMC SCHW BA PLD C TJX VRTX REGN SNPS CDNS MELI CRWD PYPL INTC COP NKE
UPS MO
""".split()


def trend_score(close):
    if len(close) < 200:
        raise ValueError("not enough price history")
    price = float(close.iloc[-1])
    sma20 = float(close.rolling(20).mean().iloc[-1])
    sma50 = float(close.rolling(50).mean().iloc[-1])
    sma200 = float(close.rolling(200).mean().iloc[-1])
    mom = price / float(close.iloc[-23]) - 1
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean().iloc[-1]
    loss = (-delta.clip(upper=0)).rolling(14).mean().iloc[-1]
    r = 100.0 if loss == 0 and gain > 0 else 50.0 if loss == 0 else 100 - 100 / (1 + gain / loss)
    score = (1 if price > sma50 else -1) + (1 if sma20 > sma50 else -1)
    score += 1 if price > sma200 else -1
    score += 1 if mom > 0 else -1
    if r > 70:
        score -= 1
    elif r < 30:
        score += 1
    return dict(score=score, price=price, rsi=r, mom=mom, vs200=price / sma200 - 1)


def label(score):
    if score >= 3:
        return "BULLISH"
    if score <= -2:
        return "BEARISH"
    return "MIXED"


def fmt(sym, a):
    return (f"{sym} ${a['price']:,.2f}: {label(a['score'])} | score {a['score']:+d} | "
            f"RSI {a['rsi']:.0f} | 1m {a['mom']:+.1%} | vs 200-day {a['vs200']:+.1%}")


def main():
    tickers = list(dict.fromkeys(UNIVERSE + WATCHLIST))
    data = yf.download(tickers, period="1y", group_by="ticker",
                       auto_adjust=True, progress=False, threads=True)

    results = {}
    for sym in tickers:
        try:
            close = data[sym]["Close"].dropna().astype(float)
            results[sym] = trend_score(close)
        except Exception:
            pass  # skip tickers with missing data

    scanned = {s: a for s, a in results.items() if s in UNIVERSE}
    ranked = sorted(scanned.items(), key=lambda kv: (kv[1]["score"], kv[1]["mom"]), reverse=True)

    lines = [f"TOP {TOP_N} STRONGEST TRENDS (scanned {len(scanned)} stocks)"]
    for sym, a in ranked[:TOP_N]:
        lines.append(fmt(sym, a))

    if WATCHLIST:
        lines.append("")
        lines.append("YOUR WATCHLIST")
        for sym in WATCHLIST:
            if sym in results:
                lines.append(fmt(sym, results[sym]))
            else:
                lines.append(f"{sym}: skipped (no data)")

    lines.append("")
    lines.append("Signals describe past prices only. Not advice. You decide whether to trade and how much.")
    msg = "\n".join(lines)
    print(msg)

    if TOPIC:
        r = requests.post(f"https://ntfy.sh/{TOPIC}", data=msg.encode("utf-8"),
                          headers={"Title": "Market signals", "Tags": "chart_with_upwards_trend"},
                          timeout=15)
        r.raise_for_status()
        print("Notification sent.")
    else:
        print("(NTFY_TOPIC not set, so nothing was sent to your phone.)")


if __name__ == "__main__":
    main()
