"""
NOTIFICATIONS — sends the same message to Telegram and Gmail.
If one channel fails, the other still goes out.
"""

import os
import smtplib
from email.mime.text import MIMEText

import requests

import config


def send_telegram(text):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    # Telegram caps one message at 4096 characters, so split long reports.
    for i in range(0, len(text), 4000):
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          data={"chat_id": chat_id, "text": text[i:i + 4000]},
                          timeout=30)
        r.raise_for_status()


def send_email(subject, text):
    sender = os.environ["GMAIL_ADDRESS"]
    app_password = os.environ["GMAIL_APP_PASSWORD"]
    msg = MIMEText(text, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = config.REPORT_EMAIL_TO
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(sender, app_password)
        s.send_message(msg)


def broadcast(subject, text):
    errors = []
    for name, fn in (("Telegram", lambda: send_telegram(f"{subject}\n\n{text}")),
                     ("Email", lambda: send_email(subject, text))):
        try:
            fn()
            print(f"{name}: sent")
        except Exception as e:  # keep going if one channel fails
            errors.append(f"{name}: {e}")
            print(f"{name} FAILED: {e}")
    if len(errors) == 2:
        raise RuntimeError("Both channels failed: " + " | ".join(errors))


def print_telegram_chat_ids():
    """Setup helper: after you message your bot once, this prints your
    chat ID in the GitHub Actions log."""
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates",
                     timeout=30).json()
    ids = {u["message"]["chat"]["id"] for u in r.get("result", [])
           if "message" in u}
    if ids:
        print("YOUR TELEGRAM CHAT ID(S):", ", ".join(map(str, ids)))
    else:
        print("No messages found. Open your bot in Telegram, send it 'hi', "
              "then run this again.")
