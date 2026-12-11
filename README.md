# Stock Agent — MERGROWTH (NGX) + SPYM / VOO (US)

Watches your ETFs, alerts you on sudden moves, and sends a weekly report
to Telegram and email. It runs free on GitHub Actions, so your phone can be off.

## What it does

| When (Lagos time) | What |
|---|---|
| Every 30 min, 9:00 am–4:00 pm, Mon–Fri | Checks MERGROWTH, alerts on big or sudden moves |
| Hourly while the US market is open | Checks SPYM and VOO, alerts on big moves |
| About 10:30 pm, Mon–Fri | US end-of-day summary |
| Saturday, 8:00 am | Weekly report on everything, with Buy/Hold/Sell signals |

Note: GitHub sometimes starts scheduled jobs 5–20 minutes late. That's normal.

## Setup from a phone (about 30 minutes)

Do these in a phone **browser** (Chrome). Where a site offers a "Desktop site"
option in the browser menu, turn it on, because some GitHub settings are hidden on mobile.

### 1. Telegram bot
1. In Telegram, search for **@BotFather** and send `/newbot`.
2. Pick a name and a username ending in `bot`.
3. Copy the **token** it gives you. This is `TELEGRAM_BOT_TOKEN`.
4. Open your new bot and send it `hi` (needed for step 7).

### 2. Gmail app password
1. Sign in to the Gmail account the agent will use and go to myaccount.google.com, then **Security**.
2. Turn on **2-Step Verification** if it's off.
3. Search the settings for **App passwords** and create one called "stock agent".
4. Copy the 16-letter password. This is `GMAIL_APP_PASSWORD`.

### 3. API keys
- **Gemini (free):** go to aistudio.google.com, sign in with Gmail, tap **Get API key**, then **Create API key**. This is `GEMINI_API_KEY`.
- **NGX data:** sign up at ngnmarket.com and create a key in the developer dashboard (free tier). This is `NGX_API_KEY`.

### 4. GitHub repository
1. Sign up at github.com.
2. Tap **+**, then **New repository**, name it `stock-agent`, and choose **Private**.
3. Put these files in it (Claude can push them for you, or upload them yourself).

### 5. Add your secrets
Go to the repo, then **Settings → Secrets and variables → Actions → New repository secret**.
Add each of these:

| Name | Value |
|---|---|
| `GEMINI_API_KEY` | from step 3 |
| `NGX_API_KEY` | from step 3 |
| `TELEGRAM_BOT_TOKEN` | from step 1 |
| `TELEGRAM_CHAT_ID` | from step 7 (add it last) |
| `GMAIL_ADDRESS` | the Gmail address that sends and receives reports |
| `GMAIL_APP_PASSWORD` | from step 2 |

### 6. Allow the agent to save data
Go to **Settings → Actions → General → Workflow permissions**, choose **Read and write**, and tap Save.

### 7. Get your Telegram chat ID
Go to the **Actions** tab, then **Stock agent → Run workflow**, choose `telegram-id`, and run it.
Open the finished run and expand **Run agent**. Copy the number shown and save it
as the `TELEGRAM_CHAT_ID` secret.

### 8. Test
Run the workflow again and choose `test`. You should get a Telegram message and an email.
Then choose `us-close` to see a real AI report.

## Important to know

- **Warm-up period:** the free NGX feed gives only today's price, so the
  agent builds MERGROWTH's history itself. Trend signals for it start after
  about 20 trading days (around 4 weeks). Until then the signal shows
  "insufficient data". US signals work from day one.
- **Cost:** everything is free. GitHub Actions, the NGN Market free plan and the
  Gemini free tier cover this usage. To switch to Claude later, set
  `AI_PROVIDER = "claude"` in `config.py` and add an `ANTHROPIC_API_KEY` secret.
- **To change thresholds or add tickers:** edit `config.py`.
- **If GitHub pauses the schedule** after 60 days without activity, go to
  Actions and turn it back on.
- Signals are informational, not financial advice. MERGROWTH is thinly
  traded, so its price can jump on a few trades.
