"""
THE AGENT — the AI reads the numbers, searches the news itself,
and writes a report with an evidence-based Buy / Hold / Sell signal.

This is the "agentic" part: we give the AI a goal and a tool
(web search) and it decides what to look up before answering.

Two interchangeable brains: Gemini (free) or Claude (paid).
Pick one with AI_PROVIDER in config.py.
"""

import json
import os
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.parse import quote_plus

import requests

import config
import market

SYSTEM_PROMPT = """You are a careful market-monitoring analyst writing for a
Nigerian retail investor who is learning. Your job:

1. Read the indicator data provided (it is computed from real prices).
2. Use the RECENT HEADLINES provided (and web search, if you have it) to
   explain what may be driving the moves: fund news, Nigerian macro
   (naira, CBN rates) for NGX, Fed/US macro for US ETFs. Mention the
   1-2 most relevant headlines by name. Don't invent news.
3. For EACH ticker give:
   - Short-term signal (weeks): BUY, HOLD or SELL + confidence
     (Low / Medium / High), from the trend indicators.
   - Long-term note (years): one sentence. For broad index funds like
     S&P 500 ETFs, a short-term downtrend is not on its own a reason for
     a long-term investor to sell; say how the dip looks to a regular
     monthly buyer.

Rules:
- Base every claim on the numbers given or on news you found. Quote the
  actual figures (e.g. "price 152.3 vs 50-day average 144.6").
- A rule-based view is included; say whether you agree and why.
- If enough_history_for_signals is false, the signal must be
  "HOLD - insufficient data" with Low confidence.
- Note liquidity risk for thinly traded NGX funds.
- Confidence: use High only when trend, momentum and news all point the
  same way AND nothing argues against it. RSI below 40 or above 60 near
  the edges, a fresh price bounce, or mixed news means Medium at most.
- SPYM and VOO track the same index: give one shared analysis for both,
  then a one-line note on how they differ (share price, fee).
- Treat headlines as context, not proof: say "may reflect", not "due to".
- If session_in_progress is true, prices are mid-day and today's volume
  is incomplete: don't treat low volume as weak interest.
- Never promise returns. Be plain about uncertainty.
- Write plain text for Telegram/email: short sections, no markdown tables,
  no # headers, no ** bold. Keep it under 400 words.
- End with exactly: "Signals are informational, not financial advice."
"""

TASKS = {
    "alert": "A significant move just triggered an alert. Explain what "
             "happened, likely causes, and the signal.",
    "us_close": "Write today's end-of-day summary for the US ETFs.",
    "weekly": "Write the weekly report covering all tickers: the week's "
              "performance, trend, news, and the signal for each.",
}


# Free news: Google News RSS feed, no key needed.
NEWS_QUERIES = {
    "MERGROWTH": "Nigerian stock market NGX",
    "SPYM": "S&P 500 stock market",
    "VOO": "S&P 500 stock market",
}


def fetch_headlines(symbols, per_query=5):
    queries = []
    for s in symbols:
        q = NEWS_QUERIES.get(s, f"{s} ETF")
        if q not in queries:
            queries.append(q)
    found = {}
    for q in queries:
        url = ("https://news.google.com/rss/search?q="
               f"{quote_plus(q + ' when:7d')}&hl=en-NG&gl=NG&ceid=NG:en")
        try:
            r = requests.get(url, timeout=20,
                             headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            items = ET.fromstring(r.content).findall(".//item")[:per_query]
            found[q] = [f"{i.findtext('title')} ({i.findtext('pubDate', '')[:16]})"
                        for i in items]
        except Exception as e:
            print(f"News fetch failed for '{q}': {e}")
    return found


def _symbols_in(data):
    syms = []
    for k, v in data.items():
        if k in ("US", "NGX") and isinstance(v, dict):
            syms += list(v)
        elif k not in ("alert_reasons", "session_in_progress"):
            syms.append(k)
    return syms


def write_report(kind, data):
    """kind: 'alert', 'us_close' or 'weekly'. data: dict of indicators."""
    data = dict(data)
    data["session_in_progress"] = {
        "US": market.us_market_open_now(),
        "NGX": market.ngx_market_open_now(),
    }
    headlines = fetch_headlines(_symbols_in(data))
    user_msg = (f"{TASKS[kind]}\n\nDATA:\n"
                f"{json.dumps(data, indent=2, default=str)}\n\n"
                "RECENT HEADLINES (Google News, last 7 days):\n"
                f"{json.dumps(headlines, indent=2) if headlines else 'none'}")
    if config.AI_PROVIDER == "claude":
        return _ask_claude(user_msg)
    return _ask_gemini(user_msg)


# ------------------------------------------------------------ Gemini (free)
GEMINI_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
              "{model}:generateContent")


def _ask_gemini(user_msg):
    key = os.environ["GEMINI_API_KEY"]
    last_error = None
    for model in config.GEMINI_MODELS:
        body = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": user_msg}]}],
        }
        if model in config.GEMINI_MODELS_WITH_FREE_SEARCH:
            body["tools"] = [{"google_search": {}}]   # free news lookup
        else:
            body["contents"][0]["parts"][0]["text"] += (
                "\n\n(No live web search this time; rely on the headlines given.)")
        try:
            r = requests.post(GEMINI_URL.format(model=model), json=body,
                              headers={"x-goog-api-key": key}, timeout=120)
            r.raise_for_status()
            parts = r.json()["candidates"][0]["content"]["parts"]
            text = "\n".join(p.get("text", "") for p in parts).strip()
            if text:
                print(f"Report written by {model}")
                return text.replace("**", "")
        except Exception as e:
            last_error = e
            detail = getattr(getattr(e, "response", None), "text", "")[:300]
            print(f"{model} failed ({e}) {detail} — trying next model")
    raise RuntimeError(f"All Gemini models failed: {last_error}")


# ------------------------------------------------------------ Claude (paid)
def _ask_claude(user_msg):
    import anthropic
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    tools = [{"type": "web_search_20250305", "name": "web_search",
              "max_uses": config.AI_MAX_WEB_SEARCHES}]
    try:
        resp = client.messages.create(
            model=config.CLAUDE_MODEL, max_tokens=2000, system=SYSTEM_PROMPT,
            tools=tools, messages=[{"role": "user", "content": user_msg}])
    except anthropic.BadRequestError as e:
        print("Web search unavailable, continuing without it:", e)
        resp = client.messages.create(
            model=config.CLAUDE_MODEL, max_tokens=2000, system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg +
                       "\n\n(No news search available; say so.)"}])
    return "\n".join(b.text for b in resp.content
                     if getattr(b, "type", "") == "text").strip()
