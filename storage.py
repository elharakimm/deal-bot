"""Wishlist storage for the deal bot.

Persists each chat's wishlist in a JSON file:

    wishlists.json = {
        "123456": {
            "min_discount": 20,
            "games": [
                {"appid": 271590, "name": "Grand Theft Auto V", "added": "2026-08-13",
                 "min_price": null, "min_date": null, "last_price": null,
                 "last_discount": 0, "url": "https://store.steampowered.com/app/271590/"},
            ],
            "epic_seen": ["Lords of the Fallen"],
        },
        ...
    }
"""

from __future__ import annotations

import json
import os
from datetime import date
from threading import RLock

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
STORE_PATH = os.path.join(DATA_DIR, "wishlists.json")


class WishlistStore:
    def __init__(self, path: str = STORE_PATH):
        self.path = path
        self._lock = RLock()
        self._data: dict[str, dict] = {}
        self._load()

    # ------------------------------------------------------------ persistence

    def _load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as fh:
                self._data = json.load(fh)
        except (FileNotFoundError, json.JSONDecodeError):
            self._data = {}

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    # ---------------------------------------------------------------- helpers

    def _bucket(self, chat_id: str) -> dict:
        bucket = self._data.setdefault(chat_id, {
            "min_discount": 20,
            "games": [],
            "epic_seen": [],
        })
        bucket.setdefault("min_discount", 20)
        bucket.setdefault("games", [])
        bucket.setdefault("epic_seen", [])
        return bucket

    # ---------------------------------------------------------------- api

    def games(self, chat_id: str) -> list[dict]:
        with self._lock:
            return list(self._bucket(chat_id)["games"])

    def game_by_appid(self, chat_id: str, appid: int) -> dict | None:
        with self._lock:
            for game in self._bucket(chat_id)["games"]:
                if game["appid"] == appid:
                    return game
        return None

    def add_game(self, chat_id: str, appid: int, name: str, url: str) -> bool:
        """Add a game to the wishlist. Returns False if it is already there."""
        with self._lock:
            bucket = self._bucket(chat_id)
            for game in bucket["games"]:
                if game["appid"] == appid:
                    return False
            bucket["games"].append({
                "appid": appid,
                "name": name,
                "url": url,
                "added": date.today().isoformat(),
                "min_price": None,
                "min_date": None,
                "last_price": None,
                "last_discount": 0,
            })
            self._save()
            return True

    def remove_game(self, chat_id: str, appid: int) -> bool:
        with self._lock:
            bucket = self._bucket(chat_id)
            before = len(bucket["games"])
            bucket["games"] = [g for g in bucket["games"] if g["appid"] != appid]
            removed = len(bucket["games"]) < before
            if removed:
                self._save()
            return removed

    def set_min_discount(self, chat_id: str, pct: int) -> None:
        with self._lock:
            self._bucket(chat_id)["min_discount"] = max(0, min(int(pct), 95))
            self._save()

    def min_discount(self, chat_id: str) -> int:
        with self._lock:
            return self._bucket(chat_id)["min_discount"]

    def update_prices(self, chat_id: str, appid: int, price: int | None,
                      discount: int, min_price: int | None,
                      min_date: str | None) -> None:
        """Persist fresh price / all-time-low state for one game."""
        with self._lock:
            for game in self._bucket(chat_id)["games"]:
                if game["appid"] == appid:
                    game["last_price"] = price
                    game["last_discount"] = discount
                    if min_price is not None:
                        game["min_price"] = min_price
                        game["min_date"] = min_date
                    self._save()
                    return

    def mark_epic_seen(self, chat_id: str, title: str) -> None:
        with self._lock:
            seen = self._bucket(chat_id)["epic_seen"]
            if title not in seen:
                seen.append(title)
                self._save()

    def epic_seen(self, chat_id: str) -> set[str]:
        with self._lock:
            return set(self._bucket(chat_id)["epic_seen"])

    def all_chats(self) -> list[str]:
        with self._lock:
            return list(self._data.keys())
