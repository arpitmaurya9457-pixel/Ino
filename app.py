import os
import secrets
import threading
import time
import urllib.parse
import urllib.request
from flask import Flask, jsonify, redirect

BOT_TOKEN = os.environ.get("9171224470:AAEUx5xjEumrFFcOC6XIRSjrf7c6RpkX2f0 ", "").strip()
OWNER_ID = int(os.environ.get("OWNER_ID", "6655006101"))
BASE_URL = os.environ.get("BASE_URL", "https://ino-7-bot-argo-wrapper-live.onrender.com").rstrip("/")

LINKS = {}  # code -> target_url (in-memory; restart par clear hoga)
BANNED_USERS = set()

flask_app = Flask(__name__)


@flask_app.get("/")
def health():
    return "ok", 200


@flask_app.get("/r/<code>")
def resolve_link(code):
    target = LINKS.get(code)
    if not target:
        return jsonify({"error": "Not found or expired"}), 404
    return redirect(target, code=302)


def tg_request(method, payload=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    data = urllib.parse.urlencode(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def send_message(chat_id, text):
    tg_request("sendMessage", {"chat_id": chat_id, "text": text})


def delete_webhook_once():
    try:
        tg_request("deleteWebhook", {"drop_pending_updates": "true"})
    except Exception as exc:
        print(f"[webhook] warning: {exc}", flush=True)


def handle_update(update):
    msg = update.get("message") or {}
    chat = msg.get("chat") or {}
    user = msg.get("from") or {}
    chat_id = chat.get("id")
    user_id = user.get("id")
    text = (msg.get("text") or "").strip()

    if not chat_id or not text:
        return
    if user_id in BANNED_USERS and user_id != OWNER_ID:
        return

    if text.startswith("/start"):
        send_message(
            chat_id,
            "Bot live hai (@ino_7_bot).\n"
            "Koi link bhejo to wrapped URL banega.\n"
            "Owner commands: /ban <user_id>, /unban <user_id>, /stats",
        )
        return

    if text.startswith("/stats") and user_id == OWNER_ID:
        send_message(chat_id, f"Active links: {len(LINKS)} | Banned: {len(BANNED_USERS)}")
        return

    if text.startswith("/ban ") and user_id == OWNER_ID:
        try:
            target_id = int(text.split()[1])
            BANNED_USERS.add(target_id)
            send_message(chat_id, f"Banned {target_id}")
        except Exception:
            send_message(chat_id, "Usage: /ban <user_id>")
        return

    if text.startswith("/unban ") and user_id == OWNER_ID:
        try:
            target_id = int(text.split()[1])
            BANNED_USERS.discard(target_id)
            send_message(chat_id, f"Unbanned {target_id}")
        except Exception:
            send_message(chat_id, "Usage: /unban <user_id>")
        return

    if text.startswith("http://") or text.startswith("https://"):
        code = secrets.token_urlsafe(5)
        LINKS[code] = text
        send_message(chat_id, f"{BASE_URL}/r/{code}")
    else:
        send_message(chat_id, "Please ek valid http/https link bhejo.")


def polling_loop():
    import json

    if not BOT_TOKEN:
        print("[bot] BOT_TOKEN missing; polling skipped.", flush=True)
        return

    delete_webhook_once()
    offset = 0

    while True:
        try:
            url = (
                f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
                f"?timeout=25&offset={offset}"
            )
            with urllib.request.urlopen(url, timeout=35) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            if not data.get("ok"):
                time.sleep(3)
                continue

            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                try:
                    handle_update(upd)
                except Exception as exc:
                    print(f"[handler] error: {exc}", flush=True)
        except Exception as exc:
            print(f"[polling] error: {exc}", flush=True)
            time.sleep(4)


threading.Thread(target=polling_loop, daemon=True).start()
