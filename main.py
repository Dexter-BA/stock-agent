"""
MAIN — the entry point GitHub runs on a schedule.

    python main.py ngx-check     every 30 min during NGX hours
    python main.py us-check      hourly during US hours (alerts only)
    python main.py us-close      after the US close (daily summary)
    python main.py weekly        Saturday morning (full report)
    python main.py telegram-id   one-time setup helper
    python main.py test          sends a test message to both channels
"""

import json
import os
import sys
from datetime import datetime

import agent
import config
import market
import notify

STATE_FILE = os.path.join(market.DATA_DIR, "alert_state.json")


# --------------------------------------------------------- alert memory
def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {}


def save_state(state):
    os.makedirs(market.DATA_DIR, exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def check_alerts(symbol, price, day_change_pct, volume_ratio, state, today):
    """Return a list of reasons to alert (empty list = stay quiet)."""
    reasons = []
    s = state.setdefault(symbol, {})
    if s.get("date") != today:                     # new day, reset memory
        s.update({"date": today, "alerted_level": 0.0, "volume_alerted": False})

    limit = config.DAILY_MOVE_ALERT_PCT.get(
        symbol, config.DEFAULT_DAILY_MOVE_ALERT_PCT)
    if day_change_pct is not None and abs(day_change_pct) >= limit:
        last = s["alerted_level"]
        if last == 0 or abs(day_change_pct) >= last + config.REALERT_STEP_PCT:
            reasons.append(f"{symbol} is {day_change_pct:+.2f}% today "
                           f"(alert level {limit}%)")
            s["alerted_level"] = abs(day_change_pct)

    last_price = s.get("last_price")
    if last_price and price:
        jump = (price / last_price - 1) * 100
        if abs(jump) >= config.SUDDEN_MOVE_ALERT_PCT:
            reasons.append(f"{symbol} moved {jump:+.2f}% since the last "
                           f"check ({last_price} -> {price})")
    s["last_price"] = price

    if (volume_ratio and volume_ratio >= config.VOLUME_SPIKE_MULTIPLE
            and not s["volume_alerted"]):
        reasons.append(f"{symbol} volume is {volume_ratio}x its 20-day average")
        s["volume_alerted"] = True
    return reasons


# --------------------------------------------------------- jobs
def ngx_check():
    if not market.ngx_market_open_now():
        print("NGX closed, skipping."); return
    today = datetime.now(market.LAGOS).strftime("%Y-%m-%d")
    quotes = market.fetch_ngx_quotes(config.NGX_WATCHLIST)
    history = market.load_ngx_history()
    state, triggered, data = load_state(), [], {}

    for sym, q in quotes.items():
        if q["price"] is None:
            continue
        history = market.save_ngx_quote(history, sym, q, today)
        ind = market.indicators(market.ngx_series(history, sym))
        ind["today_change_pct_from_exchange"] = q["change_pct"]
        ind["nav"] = q["nav"]
        data[sym] = ind
        triggered += check_alerts(sym, q["price"], q["change_pct"],
                                  ind.get("volume_vs_20d_avg"), state, today)
    save_state(state)
    print(json.dumps(data, indent=2, default=str))

    if triggered:
        data["alert_reasons"] = triggered
        report = agent.write_report("alert", data)
        notify.broadcast("NGX ALERT: " + triggered[0], report)


def us_data():
    return {sym: market.indicators(market.fetch_us_history(sym))
            for sym in config.US_WATCHLIST}


def us_check():
    if not market.us_market_open_now():
        print("US market closed, skipping."); return
    today = datetime.now(market.NEW_YORK).strftime("%Y-%m-%d")
    state, triggered = load_state(), []
    data = us_data()
    for sym, ind in data.items():
        triggered += check_alerts(sym, ind["last_close"],
                                  ind.get("change_1d_pct"),
                                  ind.get("volume_vs_20d_avg"), state, today)
    save_state(state)
    if triggered:
        data["alert_reasons"] = triggered
        notify.broadcast("US ALERT: " + triggered[0],
                         agent.write_report("alert", data))


def us_close():
    if datetime.now(market.NEW_YORK).weekday() >= 5:
        return
    data = us_data()
    notify.broadcast("US ETF daily summary", agent.write_report("us_close", data))


def weekly():
    data = {"US": us_data(), "NGX": {}}
    history = market.load_ngx_history()
    for sym in config.NGX_WATCHLIST:
        series = market.ngx_series(history, sym)
        if len(series):
            data["NGX"][sym] = market.indicators(series)
        else:
            data["NGX"][sym] = "No NGX data collected yet"
    notify.broadcast("Weekly market report", agent.write_report("weekly", data))


def test():
    notify.broadcast("Test from your stock agent",
                     "If you can read this, Telegram/email are set up "
                     "correctly.")


JOBS = {"ngx-check": ngx_check, "us-check": us_check, "us-close": us_close,
        "weekly": weekly, "test": test,
        "telegram-id": notify.print_telegram_chat_ids}

if __name__ == "__main__":
    job = sys.argv[1] if len(sys.argv) > 1 else ""
    if job not in JOBS:
        sys.exit(f"Usage: python main.py [{'|'.join(JOBS)}]")
    JOBS[job]()
