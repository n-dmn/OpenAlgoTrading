"""Telegram messages from your own bot.

    python -m notify setup              save the bot token and your chat id to .env
    python -m notify send "text"        send a short message
    python -m notify send --file PATH   send a text file
"""
import getpass
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

ENV = pathlib.Path(__file__).resolve().parent.parent / ".env"
LIMIT = 4000   # Telegram allows 4096 characters per message


def read_env(path=ENV):
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    return values


def write_env(new, path=ENV):
    """Set keys in .env and keep every other line."""
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    lines = [x for x in lines if x.partition("=")[0].strip() not in new]
    lines += [f"{k}={v}" for k, v in new.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def call(token, method, **params):
    """Errors never include the URL, because the URL holds the token."""
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params).encode()
    try:
        with urllib.request.urlopen(url, data, timeout=30) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:
        try:
            why = json.load(e).get("description", "")
        except ValueError:
            why = ""
        raise SystemExit(f"Telegram refused the request: {e.code} {why}") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"Could not reach Telegram: {e.reason}") from None


def chunks(text, limit=LIMIT):
    """Split on line breaks where possible."""
    out = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        cut = cut if cut > 0 else limit
        out.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return out + [text] if text.strip() else out


def private_chats(updates):
    chats = {}
    for u in updates:
        chat = u.get("message", {}).get("chat", {})
        if chat.get("type") == "private":
            chats[chat["id"]] = " ".join(
                filter(None, [chat.get("first_name"), chat.get("last_name")]))
    return chats


def send(text):
    env = {**read_env(), **os.environ}
    token, chat = env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        raise SystemExit("Telegram is not set up. Run: python -m notify setup")
    for part in chunks(text):
        call(token, "sendMessage", chat_id=chat, text=part)


def setup():
    token = getpass.getpass("Paste the bot token (nothing will show), then press Enter: ").strip()
    bot = call(token, "getMe")["username"]
    input(f"In Telegram, open @{bot}, send it any message, then press Enter here. ")
    chats = private_chats(call(token, "getUpdates"))
    if not chats:
        raise SystemExit("No message found. Send the bot a message and run setup again.")
    for chat, name in chats.items():
        if input(f"Send messages to {name} (chat id {chat})? [y/N] ").strip().lower() == "y":
            write_env({"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_CHAT_ID": chat})
            send("Setup worked. Scan results will arrive here.")
            print(f"Saved to {ENV}. Check Telegram for the test message.")
            return
    raise SystemExit("Nothing saved.")


def main(argv):
    if argv == ["setup"]:
        setup()
    elif len(argv) == 3 and argv[:2] == ["send", "--file"]:
        send(pathlib.Path(argv[2]).read_text(encoding="utf-8"))
    elif len(argv) == 2 and argv[0] == "send":
        send(argv[1])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
