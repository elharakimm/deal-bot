"""Price tracking for the deal bot.

Fetches Steam prices and Epic giveaways from public APIs (no keys needed)
and decides which wishlist games deserve a notification:

- a game is **free** on Steam or Epic right now
- a game hit a **new all-time low** price
- a game dropped below the chat's discount threshold

Reuses the same public endpoints as the game-deals project:

- Steam app details:  https://store.steampowered.com/api/appdetails
- Steam store search: https://store.steampowered.com/api/storesearch
- Epic free games:    https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions
"""

from __future__ import annotations

import html
import re
from datetime import date

import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "Mozilla/5.0 (compatible; deal-bot/1.0)"
    )
}
STEAM_APP = "https://store.steampowered.com/api/appdetails"
STEAM_SEARCH = "https://store.steampowered.com/api/storesearch"
EPIC_API = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"

TIMEOUT = 12


def esc(text: str) -> str:
    """Escape text before inserting it into an HTML Telegram message."""
    return html.escape(str(text), quote=False)


def fmt_usd(cents: int) -> str:
    """Format cents as a USD price (fallback when Steam omits the string)."""
    return f"${cents / 100:,.2f}"


# ---------------------------------------------------------------- steam

def search_steam(term: str, limit: int = 5) -> list[dict]:
    """Search the Steam store. Returns [{appid, name, price, url, image}]."""
    results: list[dict] = []
    try:
        resp = requests.get(
            STEAM_SEARCH,
            params={"term": term, "l": "english", "cc": "us", "num_per_page": limit * 2},
            headers=HEADERS, timeout=TIMEOUT,
        )
        items = resp.json().get("items", [])
    except (requests.RequestException, ValueError, AttributeError):
        return results

    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name", "")
        appid = item.get("id")
        if not name or not isinstance(appid, int):
            continue
        price = item.get("price") or {}
        final = price.get("final")
        results.append({
            "appid": appid,
            "name": name,
            "price": final,                                             # cents
            "formatted": price.get("final_formatted") or (
                fmt_usd(final) if final is not None else None),
            "discount": price.get("discount_percent", 0) if price else 0,
            "url": f"https://store.steampowered.com/app/{appid}/",
            "image": item.get("tiny_image", ""),
        })
        if len(results) >= limit:
            break
    return results


def fetch_steam_app(appid: int) -> dict | None:
    """Fetch one game's current price (USD). Returns a flat dict or None."""
    price = None
    data = None
    try:
        resp = requests.get(
            STEAM_APP,
            params={"appids": appid, "cc": "us", "l": "english"},
            headers=HEADERS, timeout=TIMEOUT,
        )
        payload = resp.json()
        entry = payload.get(str(appid), {}) if isinstance(payload, dict) else {}
        if entry.get("success") and entry.get("data"):
            data = entry["data"]
            price = data.get("price_overview")
    except (requests.RequestException, ValueError):
        pass

    # appdetails sometimes hides the price for a few games (e.g. GTA V Legacy).
    # Fall back to the store search API, matching by exact appid.
    if data and price is None:
        try:
            resp = requests.get(
                STEAM_SEARCH,
                params={"term": str(appid), "l": "english", "cc": "us",
                        "num_per_page": 10},
                headers=HEADERS, timeout=TIMEOUT,
            )
            items = resp.json().get("items", [])
        except (requests.RequestException, ValueError, AttributeError):
            items = []
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("id") == appid:
                price = {"final": (item.get("price") or {}).get("final")}
                break

    if data is None:
        return None

    price_dict = price or {}
    final = price_dict.get("final")
    formatted = price_dict.get("final_formatted") or (
        fmt_usd(final) if final is not None else None)
    discount = price_dict.get("discount_percent", 0)
    return {
        "appid": appid,
        "name": data.get("name", f"App {appid}"),
        "is_free": bool(data.get("is_free")),
        "final": final,                                             # cents
        "formatted": formatted,
        "discount": discount,
        "currency": price_dict.get("currency", "USD"),
        "url": f"https://store.steampowered.com/app/{appid}/",
    }


# ---------------------------------------------------------------- epic

def fetch_epic_free() -> list[dict]:
    """Return the games currently free on the Epic Games Store."""
    try:
        resp = requests.get(
            EPIC_API,
            params={"locale": "en-US", "country": "US", "allowCountries": "US"},
            headers=HEADERS, timeout=TIMEOUT,
        )
        elements = resp.json()["data"]["Catalog"]["searchStore"]["elements"]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return []

    free: list[dict] = []
    for game in elements:
        if not isinstance(game, dict):
            continue
        is_free = game.get("price", {}).get("totalPrice", {}).get("discountPrice", 1) == 0
        if not is_free:
            continue
        title = game.get("title", "")
        if not title:
            continue
        slug = ""
        mappings = game.get("catalogNs", {}).get("mappings") or []
        if mappings:
            slug = mappings[0].get("pageSlug", "")
        if not slug:
            slug = game.get("urlSlug", "")
        free.append({
            "title": title,
            "url": f"https://store.epicgames.com/en-US/p/{slug}" if slug else "",
        })
    free.sort(key=lambda g: g["title"].lower())
    return free


# ---------------------------------------------------------------- matching

def _norm(name: str) -> str:
    name = name.lower()
    return re.sub(r"[^a-z0-9]+", " ", name).strip()


def epic_match(wish_name: str, epic_titles: list[str]) -> str | None:
    """Return the Epic title that matches a wishlist name, if any."""
    target = _norm(wish_name)
    if len(target) < 3:
        return None
    for title in epic_titles:
        cand = _norm(title)
        if not cand:
            continue
        if cand == target:
            return title
        # loose match on reasonably long names
        if len(target) >= 5 and (target in cand or cand in target):
            return title
    return None


# ---------------------------------------------------------------- checking

def check_wishlist(game: dict, current: dict, min_discount: int) -> dict | None:
    """Compare a stored wishlist entry against its fresh Steam price.

    Returns a notification dict or None if nothing worth reporting:

        {"kind": "atl" | "free" | "drop", "text": "..."}
    """
    price = current["final"]
    discount = current["discount"]
    name = esc(current["name"])

    prev_price = game.get("last_price")
    min_price = game.get("min_price")

    # -- free on Steam
    if current["is_free"] or (price is not None and price == 0):
        if prev_price not in (None, 0):
            return {
                "kind": "free",
                "text": (
                    f"<b>{name}</b> is now <b>FREE</b> on Steam "
                    f"(was {current['formatted'] or 'a paid game'}).\n{current['url']}"
                ),
            }
        return None

    if price is None:
        return None

    formatted = current["formatted"] or f"{current['currency']} {price / 100:.2f}"

    # -- new all-time low
    if min_price is None or price < min_price:
        stamp = date.today().isoformat()
        low = formatted
        if min_price is not None:
            low += f" (previous low {min_price / 100:.2f} {current['currency']})"
        return {
            "kind": "atl",
            "text": (
                f"\U0001f3c6 <b>{name}</b> hit a <b>NEW ALL-TIME LOW</b>!\n"
                f"{low}  ({discount}% off)\n{current['url']}"
            ),
        }

    # -- price drop vs the last time we checked
    if prev_price is not None and price < prev_price and discount >= min_discount:
        saved = prev_price - price
        return {
            "kind": "drop",
            "text": (
                f"\U0001f4b0 <b>{name}</b> dropped to {formatted} "
                f"({discount}% off, -{saved / 100:.2f} {current['currency']}).\n"
                f"{current['url']}"
            ),
        }

    return None


def build_steam_alerts(chat_id: str, store, min_discount: int) -> tuple[list[dict], int]:
    """Check every wishlist game for this chat. Returns (alerts, checked_count)."""
    alerts: list[dict] = []
    games = store.games(chat_id)
    if not games:
        return alerts, 0

    for game in games:
        current = fetch_steam_app(game["appid"])
        if current is None:
            continue
        alert = check_wishlist(game, current, min_discount)
        new_min = current["final"]
        new_min_date = date.today().isoformat() if (
            alert and alert["kind"] == "atl") else game.get("min_date")
        store.update_prices(
            chat_id, game["appid"],
            current["final"], current["discount"],
            new_min, new_min_date,
        )
        if alert:
            alerts.append(alert)
    return alerts, len(games)


def build_epic_alerts(chat_id: str, store) -> list[dict]:
    """Check current Epic giveaways against the wishlist. Returns alerts."""
    games = store.games(chat_id)
    if not games:
        return []
    try:
        free_games = fetch_epic_free()
    except requests.RequestException:
        return []
    if not free_games:
        return []

    titles = [g["title"] for g in free_games]
    seen = store.epic_seen(chat_id)
    alerts: list[dict] = []
    for game in games:
        match = epic_match(game["name"], titles)
        if not match:
            continue
        if match in seen:
            continue
        store.mark_epic_seen(chat_id, match)
        info = next(g for g in free_games if g["title"] == match)
        link = info["url"] or "https://store.epicgames.com/en-US/free-games"
        alerts.append({
            "kind": "epic_free",
            "text": (
                f"\U0001f381 <b>{esc(match)}</b> is <b>FREE</b> on the Epic Games "
                f"Store right now. Claim it!\n{link}"
            ),
        })
    return alerts


def run_check(chat_id: str, store) -> dict:
    """Run a full check for one chat. Returns {"alerts": [...], "checked": n}."""
    min_discount = store.min_discount(chat_id)
    steam_alerts, checked = build_steam_alerts(chat_id, store, min_discount)
    epic_alerts = build_epic_alerts(chat_id, store)
    return {"alerts": steam_alerts + epic_alerts, "checked": checked}
