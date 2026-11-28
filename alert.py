"""
alert.py - sends a phone notification with trend signals. It NEVER trades.
You decide whether to trade, and how much.
Run once per call (schedule it daily after the market closes).
"""
import os
import requests
import yfinance as yf

WATCHLIST = [s.strip().upper() for s in
             os.environ.get("WATCHLIST", "SPY,QQQ,AAPL").split(",") if s.strip()]
TOPIC = os.environ.get("NTFY_TOPIC", "")


def trend_score(sym):
    hist = yf.Ticker(sym).history(period="1y")
    if hist.empty or len(hist) < 200:
        raise ValueError("not enough price history")
    close = hist["Close"].astype(float)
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
        return "BULLISH (buy signal)"
    if score <= -2:
        return "BEARISH (avoid or exit signal)"
    return "MIXED (no signal)"


def main():
    lines = []
    for sym in WATCHLIST:
        try:
            a = trend_score(sym)
            lines.append(f"{sym} ${a['price']:,.2f}: {label(a['score'])} | score {a['score']:+d} | "
                         f"RSI {a['rsi']:.0f} | 1m {a['mom']:+.1%} | vs 200-day {a['vs200']:+.1%}")
        except Exception as e:
            lines.append(f"{sym}: skipped ({e})")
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
