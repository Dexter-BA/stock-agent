"""
SETTINGS — the only file you should need to edit.

Change thresholds, add tickers, or switch the AI model here.
"""

# ---- What to watch -------------------------------------------------------
NGX_WATCHLIST = ["MERGROWTH"]          # Nigerian Exchange ETFs/stocks
US_WATCHLIST = ["SPYM", "VOO"]         # US ETFs (SPYM = formerly SPLG)

# ---- When to raise an instant alert --------------------------------------
# Percent move in one day (vs previous close) that counts as "significant".
# MERGROWTH is thinly traded and swings more, so it gets a wider band.
DAILY_MOVE_ALERT_PCT = {
    "MERGROWTH": 5.0,
    "SPYM": 2.0,
    "VOO": 2.0,
}
DEFAULT_DAILY_MOVE_ALERT_PCT = 3.0

# Sudden move between two consecutive checks (about 30-60 minutes apart).
SUDDEN_MOVE_ALERT_PCT = 3.0

# Volume this many times above the 20-day average = unusual activity.
VOLUME_SPIKE_MULTIPLE = 3.0

# After an alert, only alert again the same day if the move grows by
# at least this many more percentage points (stops alert spam).
REALERT_STEP_PCT = 2.0

# ---- AI brain -------------------------------------------------------------
# "gemini" = free tier (needs GEMINI_API_KEY)
# "claude" = paid credits (needs ANTHROPIC_API_KEY)
AI_PROVIDER = "gemini"

# Gemini models tried in order. 2.5 Flash includes free Google Search
# (news lookup). If Google retires it, the agent falls back to the next
# model, without news search.
GEMINI_MODELS = ["gemini-2.5-flash", "gemini-3.5-flash"]
GEMINI_MODELS_WITH_FREE_SEARCH = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]

CLAUDE_MODEL = "claude-sonnet-5-5"
AI_MAX_WEB_SEARCHES = 3    # Claude only: news lookups per report

# ---- Where to send reports ------------------------------------------------
import os
# Kept in a GitHub Secret so it isn't visible in the code.
# If REPORT_EMAIL_TO isn't set, reports go to GMAIL_ADDRESS.
REPORT_EMAIL_TO = os.environ.get("REPORT_EMAIL_TO") or os.environ.get("GMAIL_ADDRESS", "")

# ---- Data needs -----------------------------------------------------------
# Trading days of history needed before trend signals are trusted.
MIN_DAYS_FOR_SIGNALS = 20
