"""
MARKET DATA + ANALYSIS

1. fetch_ngx_quotes()  -> today's prices for NGX tickers (NGN Market API)
2. fetch_us_history()  -> about 1 year of daily prices for US tickers (Yahoo)
3. History for NGX is saved to data/ngx_history.csv on every check,
   because the free NGX API gives only today's price, not the past.
4. indicators()        -> moving averages, RSI, % changes, volume ratio
"""

import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import requests

import config

LAGOS = ZoneInfo("Africa/Lagos")
NEW_YORK = ZoneInfo("America/New_York")
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
NGX_HISTORY_FILE = os.path.join(DATA_DIR, "ngx_history.csv")

NGX_API = "https://api.ngnmarket.com/v1/etfs"


# ---------------------------------------------------------------- helpers
def _first(d, *keys):
    """Return the first key that exists in dict d. APIs name fields
    differently ('current_price' vs 'price'), so we try several."""
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def _to_float(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- NGX
SYMBOL_KEYS = ("symbol", "ticker", "code", "security", "name")


def _find_rows(obj):
    """APIs wrap their data in different ways ({"data": [...]},
    {"data": {"etfs": [...]}}, {"MERGROWTH": {...}}). Walk through the
    whole response and collect every item that looks like a security."""
    rows = []
    if isinstance(obj, list):
        for item in obj:
            rows += _find_rows(item)
    elif isinstance(obj, dict):
        if any(k in obj for k in SYMBOL_KEYS[:4]):
            return [obj]
        for key, value in obj.items():
            if isinstance(value, dict) and not any(k in value for k in SYMBOL_KEYS[:4]) \
                    and any(k in value for k in ("price", "current_price", "close")):
                rows.append({**value, "symbol": key})   # keyed by symbol
            else:
                rows += _find_rows(value)
    return rows


def _shape(obj, depth=0):
    """Short outline of a JSON response, for debugging."""
    if depth > 3:
        return "..."
    if isinstance(obj, dict):
        return {k: _shape(v, depth + 1) for k, v in list(obj.items())[:8]}
    if isinstance(obj, list):
        return [f"{len(obj)} items", _shape(obj[0], depth + 1)] if obj else []
    return type(obj).__name__


def fetch_ngx_quotes(symbols):
    """Ask the NGN Market API for all NGX ETFs, keep the ones we watch."""
    key = os.environ["NGX_API_KEY"]
    r = requests.get(NGX_API, headers={"Authorization": f"Bearer {key}"},
                     timeout=30)
    r.raise_for_status()
    payload = r.json()

    rows = _find_rows(payload)
    print(f"NGX feed: {len(rows)} securities found")

    quotes = {}
    for row in rows:
        raw = str(_first(row, *SYMBOL_KEYS) or "").upper().replace(" ", "")
        sym = next((t for t in symbols if raw == t or raw.startswith(t)), None)
        if sym is None:
            continue
        price = _to_float(_first(row, "current_price", "price", "last_price",
                                 "close", "last"))
        prev = _to_float(_first(row, "previous_close", "prev_close",
                                "previousClose", "open"))
        change_pct = _to_float(_first(row, "price_change_percent",
                                      "change_percent", "percent_change"))
        if change_pct is None and price and prev:
            change_pct = (price - prev) / prev * 100
        quotes[sym] = {
            "price": price,
            "prev_close": prev,
            "change_pct": change_pct,
            "volume": _to_float(_first(row, "volume", "total_volume")) or 0,
            "nav": _to_float(_first(row, "nav", "nav_per_unit")),
        }

    missing = set(symbols) - set(quotes)
    if missing:
        print(f"WARNING: not found in NGX feed: {missing}")
        # Show the shape of the data so the field names can be fixed.
        print("Response shape:", _shape(payload))
        print("Sample rows:", json.dumps(rows[:2], default=str)[:800])
        print("Symbols seen:", sorted({str(_first(r, *SYMBOL_KEYS))
                                       for r in rows})[:60])
    return quotes


def load_ngx_history():
    if os.path.exists(NGX_HISTORY_FILE):
        return pd.read_csv(NGX_HISTORY_FILE, parse_dates=["date"])
    return pd.DataFrame(columns=["date", "symbol", "close", "volume"])


def save_ngx_quote(history, symbol, quote, today):
    """Store today's latest price. Re-running in the same day overwrites
    the row, so by 4pm it holds the closing price."""
    mask = (history["symbol"] == symbol) & (history["date"] == today)
    history = history[~mask]
    new = pd.DataFrame([{"date": today, "symbol": symbol,
                         "close": quote["price"], "volume": quote["volume"]}])
    history = pd.concat([history, new], ignore_index=True)
    history["date"] = pd.to_datetime(history["date"])
    os.makedirs(DATA_DIR, exist_ok=True)
    history.sort_values(["symbol", "date"]).to_csv(NGX_HISTORY_FILE,
                                                   index=False)
    return history


def ngx_series(history, symbol):
    df = history[history["symbol"] == symbol].sort_values("date")
    return df.set_index("date")[["close", "volume"]].astype(float)


# ---------------------------------------------------------------- US
def fetch_us_history(symbol, period="1y"):
    import yfinance as yf
    df = yf.Ticker(symbol).history(period=period, interval="1d")
    df = df.rename(columns={"Close": "close", "Volume": "volume"})
    return df[["close", "volume"]].dropna()


def us_market_open_now():
    """True during regular US hours (9:30-16:00 New York, Mon-Fri).
    Using New York time handles daylight-saving changes automatically."""
    now = datetime.now(NEW_YORK)
    if now.weekday() >= 5:
        return False
    minutes = now.hour * 60 + now.minute
    return 9 * 60 + 30 <= minutes <= 16 * 60


def ngx_market_open_now():
    """NGX trades 9:00-16:00 WAT, Mon-Fri."""
    now = datetime.now(LAGOS)
    if now.weekday() >= 5:
        return False
    minutes = now.hour * 60 + now.minute
    return 9 * 60 <= minutes <= 16 * 60 + 20   # small buffer for late runs


# ---------------------------------------------------------------- analysis
def rsi(closes, period=14):
    """Relative Strength Index: above 70 = possibly overbought,
    below 30 = possibly oversold."""
    delta = closes.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    return 100 - 100 / (1 + rs)


def indicators(df):
    """Turn a price table into the numbers the agent reasons about."""
    closes = df["close"]
    n = len(closes)
    out = {"days_of_history": n, "last_close": round(closes.iloc[-1], 4)}
    if n >= 2:
        out["change_1d_pct"] = round((closes.iloc[-1] / closes.iloc[-2] - 1)
                                     * 100, 2)
    if n >= 6:
        out["change_1w_pct"] = round((closes.iloc[-1] / closes.iloc[-6] - 1)
                                     * 100, 2)
    if n >= 22:
        out["change_1m_pct"] = round((closes.iloc[-1] / closes.iloc[-22] - 1)
                                     * 100, 2)
    for w in (20, 50, 200):
        if n >= w:
            out[f"sma{w}"] = round(closes.rolling(w).mean().iloc[-1], 4)
    if n >= 15:
        out["rsi14"] = round(rsi(closes).iloc[-1], 1)
    if n >= 21 and df["volume"].iloc[-21:-1].mean() > 0:
        out["volume_vs_20d_avg"] = round(
            df["volume"].iloc[-1] / df["volume"].iloc[-21:-1].mean(), 2)
    out["enough_history_for_signals"] = n >= config.MIN_DAYS_FOR_SIGNALS
    out["rule_based_view"] = rule_based_view(out)
    return out


def rule_based_view(ind):
    """A simple, transparent baseline the AI must take into account.
    Score > 0 leans Buy, < 0 leans Sell."""
    if not ind.get("enough_history_for_signals"):
        return "Insufficient history"
    score, reasons = 0, []
    p = ind["last_close"]
    if "sma50" in ind:
        if p > ind["sma50"]:
            score += 1; reasons.append("price above 50-day average")
        else:
            score -= 1; reasons.append("price below 50-day average")
    if "sma20" in ind and "sma50" in ind:
        if ind["sma20"] > ind["sma50"]:
            score += 1; reasons.append("20-day avg above 50-day (uptrend)")
        else:
            score -= 1; reasons.append("20-day avg below 50-day (downtrend)")
    if "rsi14" in ind:
        if ind["rsi14"] > 70:
            score -= 1; reasons.append(f"RSI {ind['rsi14']} overbought")
        elif ind["rsi14"] < 30:
            score += 1; reasons.append(f"RSI {ind['rsi14']} oversold")
    lean = "Buy" if score >= 2 else "Sell" if score <= -2 else "Hold"
    return f"{lean} (score {score}: {'; '.join(reasons) or 'no clear signal'})"
