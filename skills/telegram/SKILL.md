---
name: telegram
description: Send a message or a text file to the user's own Telegram bot. Use for watchlists, reminders and failure notices.
---
# Telegram

Run from the repository root.

    python -m notify send "Short message"
    python -m notify send --file reports/message.txt

- Never read, print or ask for `.env` or the bot token. The script reads it.
- If it says Telegram is not set up, ask the user to run `python -m notify setup` in their own terminal.
- Send only what the user asked for, or what a skill in this repository says to send.
- Messages go one way. A reply in Telegram is never an approval, and nothing reads it.
