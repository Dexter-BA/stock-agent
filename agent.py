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

import requests

import config

SYSTEM_PROMPT = """You are a careful market-monitoring analyst writing for a
Nigerian retail investor who is learning. Your job:

1. Read the indicator data provided (it is computed from real prices).
2. Use web search to check recent news that could explain or affect the
   moves (fund news, Nigerian macro/naira/CBN rates for NGX, Fed/US macro
   for US ETFs). Keep searches focused.
3. For EACH ticker give a signal: BUY, HOLD or SELL, plus a confidence
   (Low / Medium / High).

Rules:
- Base every claim on the numbers given or on news you found. Quote the
  actual figures (e.g. "price 152.3 vs 50-day average 144.6").
- A rule-based view is included; say whether you agree and why.
- If enough_history_for_signals is false, the signal must be
  "HOLD - insufficient data" with Low confidence.
- Note liquidity risk for thinly traded NGX funds.
- Never promise returns. Be plain about uncertainty.
- Write plain text for Telegram/email: short sections, no markdown tables,
  no # headers, no ** bold. Keep it under 350 words.
- End with exactly: "Signals are informational, not financial advice."
"""

TASKS = {
    "alert": "A significant move just triggered an alert. Explain what "
             "happened, likely causes, and the signal.",
    "us_close": "Write today's end-of-day summary for the US ETFs.",
    "weekly": "Write the weekly report covering all tickers: the week's "
              "performance, trend, news, and the signal for each.",
}


def write_report(kind, data):
    """kind: 'alert', 'us_close' or 'weekly'. data: dict of indicators."""
    user_msg = (f"{TASKS[kind]}\n\nDATA:\n"
                f"{json.dumps(data, indent=2, default=str)}")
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
                "\n\n(No news search available this time; say so briefly.)")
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
