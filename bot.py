"""Deal Bot - Telegram wishlist with price-drop alerts.

Commands:
    /start            welcome + how to use
    /add <game>       add a game to your wishlist (picks from search results)
    /list             show your wishlist with current prices
    /remove <game>    remove a game (leave empty to pick from your list)
    /check            force a price check right now
    /min_discount <pct>  only alert about drops at/above this discount (default 20)
    /help             this message

The bot also checks every wishlist automatically twice a day (09:00 and
18:00) and pings you when something interesting happens.

Setup:
    1. Talk to @BotFather in Telegram -> /newbot -> copy the token.
    2. Put it in config.json (see config.example.json).
    3. pip install -r requirements.txt
    4. python bot.py
"""

from __future__ import annotations

import html
import json
import logging
import os
import time
from datetime import datetime, time as dtime

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from storage import STORE_PATH, WishlistStore
from tracker import fetch_steam_app, run_check, search_steam

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("deal-bot")

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
EXAMPLE_PATH = os.path.join(os.path.dirname(__file__), "config.example.json")

DEFAULT_MORNING = dtime(hour=9, minute=0)
DEFAULT_EVENING = dtime(hour=18, minute=0)
STARTUP_DELAY_SEC = 15


# ---------------------------------------------------------------- config

def load_config() -> dict:
    if not os.path.exists(CONFIG_PATH):
        if os.path.exists(EXAMPLE_PATH):
            with open(EXAMPLE_PATH, encoding="utf-8") as fh:
                example = json.load(fh)
            with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
                json.dump(example, fh, indent=2)
            logger.warning("config.json created from example - add your bot token!")
    try:
        with open(CONFIG_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


# ---------------------------------------------------------------- helpers

# ---------------------------------------------------------------- commands

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    context.bot_data["store"].set_min_discount(chat_id, 20)
    await update.message.reply_text(
        "\U0001f916 <b>Deal Bot</b> - I watch your Steam wishlist and ping you "
        "when a game is cheap or free.\n\n"
        "<b>Add games</b> to get started:\n"
        "/add cyberpunk 2077\n"
        "/add elden ring\n\n"
        "Commands: /add · /list · /remove · /check · /min_discount · /help\n\n"
        "I check your list automatically at 09:00 and 18:00.",
        parse_mode=ParseMode.HTML,
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "<b>Deal Bot commands</b>\n\n"
        "/add <game>  - add a game (I search Steam and let you pick)\n"
        "/list        - your wishlist with current prices\n"
        "/remove <game> - remove a game (or just /remove to pick)\n"
        "/check       - force a price check now\n"
        "/min_discount <pct> - only alert on drops of at least this % (default 20)\n"
        "/help        - this message\n\n"
        "<b>Alerts:</b> new all-time lows, games going free on Steam/Epic, "
        "and price drops at/above your discount threshold.",
        parse_mode=ParseMode.HTML,
    )


async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    term = " ".join(context.args).strip()
    if not term:
        await update.message.reply_text(
            "Usage: /add <game name>\nExample: /add red dead redemption 2"
        )
        return

    await update.message.reply_text(f"\u231b Searching Steam for <b>{term}</b>...",
                                    parse_mode=ParseMode.HTML)
    results = search_steam(term)

    if not results:
        await update.message.reply_text(
            f"Could not find <b>{term}</b> on Steam. Try a different spelling.",
            parse_mode=ParseMode.HTML,
        )
        return

    store: WishlistStore = context.bot_data["store"]
    chat_id = update.effective_chat.id

    if len(results) == 1:
        r = results[0]
        name = html.escape(r["name"])
        added = store.add_game(chat_id, r["appid"], r["name"], r["url"])
        price = f"{r['formatted']}" if r["price"] else "Free"
        if added:
            await update.message.reply_text(
                f"\u2705 Added <b>{name}</b> to your wishlist.\n"
                f"Current price: {price}\n\n/list to see everything, "
                "/check to verify now.",
                parse_mode=ParseMode.HTML,
            )
        else:
            await update.message.reply_text(
                f"<b>{name}</b> is already on your wishlist.", parse_mode=ParseMode.HTML
            )
        return

    buttons = []
    for r in results:
        price = f"{r['formatted']}" if r["price"] else "Free"
        buttons.append([
            InlineKeyboardButton(
                f"{r['name']}  \u2014  {price}",
                callback_data=f"pick:{r['appid']}",
            )
        ])
    buttons.append([InlineKeyboardButton("\u2716 Cancel", callback_data="pick:cancel")])
    await update.message.reply_text(
        "Several matches found - which one do you mean?",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def on_pick(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    chat_id = update.effective_chat.id
    store: WishlistStore = context.bot_data["store"]

    if data == "pick:cancel":
        await query.edit_message_text("\u2716 Canceled.")
        return

    try:
        appid = int(data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.edit_message_text("Something went wrong - try /add again.")
        return

    current = fetch_steam_app(appid)
    if current is None:
        await query.edit_message_text("Could not fetch that game - try /add again.")
        return

    added = store.add_game(chat_id, appid, current["name"], current["url"])
    name = html.escape(current["name"])
    if added:
        await query.edit_message_text(
            f"\u2705 Added <b>{name}</b> to your wishlist.\n"
            f"Current price: {current['formatted'] or 'Free'}",
            parse_mode=ParseMode.HTML,
        )
    else:
        await query.edit_message_text(
            f"<b>{name}</b> is already on your wishlist.",
            parse_mode=ParseMode.HTML,
        )


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store: WishlistStore = context.bot_data["store"]
    chat_id = update.effective_chat.id
    games = store.games(chat_id)

    if not games:
        await update.message.reply_text(
            "Your wishlist is empty. Add games with /add <name>."
        )
        return

    lines = [f"\U0001f4d6 <b>Your wishlist ({len(games)})</b>", ""]
    for game in games:
        current = fetch_steam_app(game["appid"])
        if current is None:
            lines.append(f"\u2022 {html.escape(game['name'])}  (\u26a0 no data)")
            continue
        if current["is_free"] or current["final"] == 0:
            price = "<b>FREE</b>"
        else:
            price = current["formatted"] or "n/a"
            if current["discount"]:
                price += f"  \U0001f4a5 -{current['discount']}%"
        low = game["min_price"]
        badge = ""
        if low is not None and current["final"] is not None and current["final"] <= low:
            badge = "  \U0001f3c6 <i>at all-time low</i>"
        lines.append(f"\u2022 {html.escape(current['name'])} \u2014 {price}{badge}")
    lines.append("")
    lines.append("Tip: /check forces a fresh check and alerts you right away.")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def cmd_remove(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store: WishlistStore = context.bot_data["store"]
    chat_id = update.effective_chat.id
    games = store.games(chat_id)

    if not games:
        await update.message.reply_text("Your wishlist is empty.")
        return

    term = " ".join(context.args).strip().lower()
    matches = [
        g for g in games
        if term and (term in g["name"].lower() or g["name"].lower() in term)
    ]

    if term and len(matches) == 1:
        g = matches[0]
        store.remove_game(chat_id, g["appid"])
        await update.message.reply_text(
            f"\U0001f5d1 Removed <b>{html.escape(g['name'])}</b>.",
            parse_mode=ParseMode.HTML,
        )
        return

    if term and not matches:
        await update.message.reply_text(
            f"No wishlist game matches <b>{html.escape(term)}</b>.",
            parse_mode=ParseMode.HTML,
        )
        return

    buttons = []
    for g in (matches or games):
        buttons.append([
            InlineKeyboardButton(g["name"], callback_data=f"del:{g['appid']}")
        ])
    buttons.append([InlineKeyboardButton("\u2716 Cancel", callback_data="del:cancel")])
    await update.message.reply_text(
        "Which one should I remove?",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def on_del(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    chat_id = update.effective_chat.id
    store: WishlistStore = context.bot_data["store"]

    if data == "del:cancel":
        await query.edit_message_text("\u2716 Canceled.")
        return

    try:
        appid = int(data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.edit_message_text("Something went wrong - try /remove again.")
        return

    game = store.game_by_appid(chat_id, appid)
    if game and store.remove_game(chat_id, appid):
        await query.edit_message_text(
            f"\U0001f5d1 Removed <b>{html.escape(game['name'])}</b>.",
            parse_mode=ParseMode.HTML,
        )
    else:
        await query.edit_message_text("That game is not on your wishlist.")


async def cmd_min_discount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store: WishlistStore = context.bot_data["store"]
    chat_id = update.effective_chat.id
    if not context.args:
        cur = store.min_discount(chat_id)
        await update.message.reply_text(
            f"Current discount threshold: <b>{cur}%</b>.\n"
            "Set it with /min_discount <pct> (0-95).",
            parse_mode=ParseMode.HTML,
        )
        return
    try:
        pct = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Give a number, e.g. /min_discount 40")
        return
    store.set_min_discount(chat_id, pct)
    await update.message.reply_text(
        f"\U0001f39a I will only alert on drops of <b>{pct}%</b> or more "
        "(all-time lows and free games always alert).",
        parse_mode=ParseMode.HTML,
    )


async def cmd_check(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    store: WishlistStore = context.bot_data["store"]
    games = store.games(chat_id)
    if not games:
        await update.message.reply_text(
            "Nothing to check yet - add a game with /add <name>."
        )
        return
    msg = await update.message.reply_text(
        f"\u231b Checking {len(games)} game(s)...\n(Steam + Epic, give me a moment)"
    )
    try:
        result = run_check(chat_id, store)
    except Exception as err:
        logger.exception("Check failed for chat %s", chat_id)
        await msg.edit_text(f"\u274c Check failed: {err}")
        return
    text = f"\u2714 Checked {result['checked']} game(s)."
    if result["alerts"]:
        for alert in result["alerts"]:
            await update.message.reply_text(alert["text"], parse_mode=ParseMode.HTML)
        text += " Found something worth a look \U0001f44d"
    else:
        text += " No new all-time lows, free games or drops right now."
    await msg.edit_text(text)


# ---------------------------------------------------------------- daily job

async def check_all(context: ContextTypes.DEFAULT_TYPE) -> None:
    store: WishlistStore = context.bot_data["store"]
    chats = store.all_chats()
    if not chats:
        return
    logger.info("Daily check for %d chat(s)...", len(chats))
    for chat_id in chats:
        if not store.games(chat_id):
            continue
        try:
            result = run_check(chat_id, store)
            for alert in result["alerts"]:
                await context.bot.send_message(
                    chat_id=chat_id, text=alert["text"], parse_mode=ParseMode.HTML,
                )
                time.sleep(0.1)  # stay well under Telegram's flood limit
            logger.info("Chat %s: %d alert(s) after %d game(s).",
                        chat_id, len(result["alerts"]), result["checked"])
        except Exception as err:
            logger.exception("Check failed for chat %s: %s", chat_id, err)


# ---------------------------------------------------------------- main

def main() -> None:
    config = load_config()
    token = config.get("bot_token", "").strip()
    if not token:
        raise SystemExit(
            "No bot token found. Open config.json, add the token from @BotFather "
            "(see README.md for the steps), then run again."
        )

    store = WishlistStore(config.get("store_path") or STORE_PATH)

    app = Application.builder().token(token).build()
    app.bot_data["store"] = store
    app.bot_data["started"] = datetime.now().isoformat()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("add", cmd_add))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("remove", cmd_remove))
    app.add_handler(CommandHandler("check", cmd_check))
    app.add_handler(CommandHandler("min_discount", cmd_min_discount))
    app.add_handler(CallbackQueryHandler(on_pick, pattern=r"^pick:"))
    app.add_handler(CallbackQueryHandler(on_del, pattern=r"^del:"))

    jq = app.job_queue
    if jq is None:
        logger.warning(
            "JobQueue unavailable (APScheduler missing) - automatic checks "
            "disabled. Install with: pip install 'python-telegram-bot[job-queue]'"
        )
    else:
        jq.run_daily(check_all, time=DEFAULT_MORNING, name="morning_check")
        jq.run_daily(check_all, time=DEFAULT_EVENING, name="evening_check")
        jq.run_once(check_all, when=STARTUP_DELAY_SEC, name="startup_check")

    logger.info("Deal Bot starting - wishlists stored at %s", store.path)
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
