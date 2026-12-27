import asyncio
import html
import json
import logging
import os
import random
import sqlite3
import time
from datetime import date, datetime, timezone
from typing import Optional, List, Dict

import aiosqlite
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.types import (
    ReplyKeyboardRemove, InlineKeyboardMarkup, InlineKeyboardButton,
    BotCommand, BotCommandScopeChat, MenuButtonCommands
)
from aiogram.dispatcher.handler import CancelHandler
from aiogram.dispatcher.middlewares import BaseMiddleware
from aiogram.utils import executor
from aiogram.utils.exceptions import MessageNotModified, TelegramAPIError

import timezones
from texts import CHOOSE_LANGUAGE, COMMANDS, LANGUAGES, current_lang, t

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN not found")

ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]

START_COINS = 500
DAILY_BONUS = 150
CHEST_COST = 300
DUEL_MIN_BET = 50
LOTTERY_TICKET = 100
ROB_COOLDOWN = 3600
SPIN_COOLDOWN = 3 * 3600
PREMIUM_SPIN_COOLDOWN = 5400
PREMIUM_PRICES = {7: 1000, 14: 2200, 30: 7900}  # days: coins
SECRET_ODDS = 10_000          # 1 in N spins
SECRET_SHOP_ODDS = 137_000    # 1 in N shop visits
SECRET_SHOP_PRICE = 23_000
SECRET_OFFER_LIFETIME = 86400
DAILY_SHOP_SLOTS = 3
CHEST_CARDS = 3
ADMIN_MAX_CHESTS = 10
ADMIN_MAX_DAYS = 3650
ADMIN_MAX_COINS = 1_000_000_000
DAILY_SHOP_PRICES = {
    "common": 200, "rare": 600, "epic": 1500, "legendary": 4000,
    "mythic": 10_000, "secret": SECRET_SHOP_PRICE,
}

RARITIES = {
    "common": {"chance": 55, "emoji": "⚪"},
    "rare": {"chance": 25, "emoji": "🔵"},
    "epic": {"chance": 12, "emoji": "🟣"},
    "legendary": {"chance": 6, "emoji": "🟡"},
    "mythic": {"chance": 2, "emoji": "🔴"},
    # Rolled separately (SECRET_ODDS), never through the percentages above.
    "secret": {"chance": 0, "emoji": "🌌"},
}
# Share of Premium /random drops that are forced to be epic or legendary.
PREMIUM_BOOST = 0.10
# Coins paid for each card dropped by /random.
DROP_COINS = {"common": 50, "rare": 100, "epic": 250, "legendary": 500, "mythic": 1000, "secret": 10_000}

# On Railway the attached volume's path is set automatically; elsewhere use the working directory.
DB_PATH = os.path.join(os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "."), "cardbot.db")

# ====================== DATABASE ======================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                nickname TEXT,
                coins INTEGER DEFAULT 500,
                premium INTEGER DEFAULT 0,
                premium_until INTEGER DEFAULT 0,
                marriage_id INTEGER DEFAULT 0,
                last_daily INTEGER DEFAULT 0,
                last_rob INTEGER DEFAULT 0,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0,
                created_at INTEGER
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER,
                name TEXT,
                universe TEXT,
                rarity TEXT,
                power INTEGER,
                created_at INTEGER
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS market (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER,
                card_id INTEGER UNIQUE,
                price INTEGER,
                created_at INTEGER
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS promos (
                code TEXT PRIMARY KEY,
                coins INTEGER,
                uses_left INTEGER,
                premium_days INTEGER DEFAULT 0
            )
        """)
        # Databases created before the spin cooldown don't have this column yet.
        async with db.execute("PRAGMA table_info(users)") as cur:
            columns = [row[1] for row in await cur.fetchall()]
        if "last_spin_time" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN last_spin_time INTEGER")
        # NULL until the player picks a language, so /start knows to ask.
        if "language" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN language TEXT")
        if "is_premium" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN is_premium INTEGER NOT NULL DEFAULT 0")
            # Keep Premium that was granted by promo codes before this column existed.
            await db.execute(
                "UPDATE users SET is_premium = 1 WHERE premium = 1 AND premium_until > ?",
                (int(time.time()),)
            )
        if "is_banned" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN is_banned INTEGER NOT NULL DEFAULT 0")
        # NULL timezone means "not chosen yet" and is treated as UTC.
        for column in ("timezone", "daily_shop_cards", "daily_shop_date"):
            if column not in columns:
                await db.execute(f"ALTER TABLE users ADD COLUMN {column} TEXT")
        # One copy of each SECRET card per player, whichever way it arrives.
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS one_secret_per_owner "
            "ON cards (owner_id, name) WHERE rarity = 'secret'"
        )
        await db.execute("""
            CREATE TABLE IF NOT EXISTS shop_offers (
                user_id INTEGER PRIMARY KEY,
                card_name TEXT,
                expires_at INTEGER
            )
        """)
        await db.commit()

async def get_user(user_id: int) -> Optional[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

async def create_user(user_id: int, username: str = None, nickname: str = None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, nickname, coins, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, username, nickname or username or str(user_id), START_COINS, int(time.time()))
        )
        await db.commit()

async def update_user(user_id: int, **kwargs):
    if not kwargs:
        return
    sets = ", ".join(f"{k} = ?" for k in kwargs)
    values = list(kwargs.values()) + [user_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {sets} WHERE user_id = ?", values)
        await db.commit()

async def add_coins(user_id: int, amount: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET coins = coins + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()

async def add_card(owner_id: int, name: str, universe: str, rarity: str, power: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO cards (owner_id, name, universe, rarity, power, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (owner_id, name, universe, rarity, power, int(time.time()))
        )
        await db.commit()
        return cur.lastrowid

async def spin_card(owner_id: int, card: tuple, cooldown: int, coins: int):
    """Award a card and its coins if the spin cooldown is over.

    Returns (card_id, 0) on success, (None, seconds_left) while cooling down,
    or (None, 0) for a SECRET card the player already owns (coins only).
    """
    name, universe, rarity, power = card
    now = int(time.time())  # Unix time, always UTC
    async with aiosqlite.connect(DB_PATH) as db:
        # Check and claim in one statement, so rapid repeated requests can't both pass.
        cur = await db.execute(
            "UPDATE users SET last_spin_time = ? "
            "WHERE user_id = ? AND (last_spin_time IS NULL OR last_spin_time <= ?)",
            (now, owner_id, now - cooldown)
        )
        if cur.rowcount == 0:
            async with db.execute("SELECT last_spin_time FROM users WHERE user_id = ?", (owner_id,)) as sel:
                row = await sel.fetchone()
            last = row[0] if row and row[0] else now
            return None, max(1, last + cooldown - now)
        # Same transaction: the cooldown is only spent if the reward is saved.
        try:
            cur = await db.execute(
                "INSERT INTO cards (owner_id, name, universe, rarity, power, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (owner_id, name, universe, rarity, power, now)
            )
            card_id = cur.lastrowid
        except sqlite3.IntegrityError:
            card_id = None
        await db.execute("UPDATE users SET coins = coins + ? WHERE user_id = ?", (coins, owner_id))
        await db.commit()
        return card_id, 0

async def check_premium(user_id: int) -> Optional[int]:
    """Clear expired Premium. Returns when active Premium ends, else None."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_premium = 0, premium_until = NULL "
            "WHERE user_id = ? AND (premium_until IS NULL OR premium_until <= ?)",
            (user_id, int(time.time()))
        )
        await db.commit()
        async with db.execute(
            "SELECT premium_until FROM users WHERE user_id = ? AND is_premium = 1", (user_id,)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else None

async def extend_premium(user_id: int, days: int):
    """Add days on top of any time still left."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_premium = 1, premium_until = MAX(COALESCE(premium_until, 0), ?) + ? "
            "WHERE user_id = ?",
            (int(time.time()), days * 86400, user_id)
        )
        await db.commit()

async def purchase_premium(user_id: int, days: int, seen_until: int) -> str:
    """Buy Premium with coins. Returns "ok", "poor" or "outdated".

    `seen_until` is the expiry shown with the button. It changes on purchase,
    so a double tap can't charge twice.
    """
    price, now = PREMIUM_PRICES[days], int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE users SET coins = coins - ?, is_premium = 1, "
            "premium_until = MAX(COALESCE(premium_until, 0), ?) + ? "
            "WHERE user_id = ? AND coins >= ? "
            "AND (CASE WHEN premium_until > ? THEN premium_until ELSE 0 END) = ?",
            (price, now, days * 86400, user_id, price, now, seen_until)
        )
        await db.commit()
        if cur.rowcount:
            return "ok"
        async with db.execute("SELECT coins FROM users WHERE user_id = ?", (user_id,)) as sel:
            row = await sel.fetchone()
        return "poor" if not row or row[0] < price else "outdated"

async def shop_offer(user_id: int) -> Optional[str]:
    """The SECRET card in this player's shop, rolling for a new one if there is none."""
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM shop_offers WHERE expires_at <= ?", (now,))
        await db.commit()
        async with db.execute("SELECT card_name FROM shop_offers WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if row:
            return row[0]
        if random.randrange(SECRET_SHOP_ODDS) != 0:
            return None
        name = random.choice(SECRET_CARDS)[0]
        await db.execute(
            "INSERT OR REPLACE INTO shop_offers (user_id, card_name, expires_at) VALUES (?, ?, ?)",
            (user_id, name, now + SECRET_OFFER_LIFETIME)
        )
        await db.commit()
        return name

async def buy_secret(user_id: int, card: tuple) -> str:
    """Returns "ok", "gone", "poor" or "owned". Nothing changes unless "ok"."""
    name, universe, rarity, power = card
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "DELETE FROM shop_offers WHERE user_id = ? AND card_name = ? AND expires_at > ?",
            (user_id, name, now)
        )
        if cur.rowcount == 0:
            return "gone"
        cur = await db.execute(
            "UPDATE users SET coins = coins - ? WHERE user_id = ? AND coins >= ?",
            (SECRET_SHOP_PRICE, user_id, SECRET_SHOP_PRICE)
        )
        if cur.rowcount == 0:
            return "poor"  # closing without commit rolls back
        try:
            await db.execute(
                "INSERT INTO cards (owner_id, name, universe, rarity, power, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, name, universe, rarity, power, now)
            )
        except sqlite3.IntegrityError:
            return "owned"
        await db.commit()
        return "ok"

async def buy_listing(market_id: int, buyer_id: int) -> str:
    """Move coins and card together. Returns "ok", "gone", "poor" or "owned"."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT seller_id, card_id, price FROM market WHERE id = ? "
            "AND seller_id NOT IN (SELECT user_id FROM users WHERE is_banned = 1)", (market_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            return "gone"
        seller_id, card_id, price = row
        cur = await db.execute("DELETE FROM market WHERE id = ?", (market_id,))
        if cur.rowcount == 0:
            return "gone"
        cur = await db.execute(
            "UPDATE users SET coins = coins - ? WHERE user_id = ? AND coins >= ?",
            (price, buyer_id, price)
        )
        if cur.rowcount == 0:
            return "poor"  # closing without commit rolls back
        try:
            cur = await db.execute(
                "UPDATE cards SET owner_id = ? WHERE id = ? AND owner_id = ?", (buyer_id, card_id, seller_id)
            )
        except sqlite3.IntegrityError:
            return "owned"
        if cur.rowcount == 0:
            return "gone"
        await db.execute("UPDATE users SET coins = coins + ? WHERE user_id = ?", (price, seller_id))
        await db.commit()
        return "ok"

def roll_daily_shop() -> List[Dict]:
    cards = []
    while len(cards) < DAILY_SHOP_SLOTS:
        if random.randrange(SECRET_SHOP_ODDS) == 0:
            card = random.choice(SECRET_CARDS)
        else:
            card = get_random_card()
        name, universe, rarity, power = card
        if any(c["name"] == name for c in cards):
            continue
        cards.append({
            "name": name, "universe": universe, "rarity": rarity, "power": power,
            "price": DAILY_SHOP_PRICES[rarity], "sold": False,
        })
    return cards

def shop_is_current(shop_date: Optional[str], tz: Optional[str], now: float) -> bool:
    # ">=" rather than "==": moving to an earlier time zone must not reroll the shop.
    return bool(shop_date) and shop_date >= timezones.local_date(tz, now).isoformat()

async def get_daily_shop(user_id: int):
    """Returns (cards, shop_date, seconds_until_refresh), generating a new day's shop if due."""
    now = time.time()
    user = await get_user(user_id)
    tz = user["timezone"]
    if not shop_is_current(user["daily_shop_date"], tz, now):
        async with aiosqlite.connect(DB_PATH) as db:
            # Only replace the shop we looked at, so two quick opens can't roll twice.
            await db.execute(
                "UPDATE users SET daily_shop_cards = ?, daily_shop_date = ? "
                "WHERE user_id = ? AND daily_shop_date IS ?",
                (json.dumps(roll_daily_shop()), timezones.local_date(tz, now).isoformat(),
                 user_id, user["daily_shop_date"])
            )
            await db.commit()
        user = await get_user(user_id)
    shop_date = user["daily_shop_date"]
    left = timezones.seconds_until_day_after(date.fromisoformat(shop_date), tz, now)
    return json.loads(user["daily_shop_cards"]), shop_date, left

async def buy_daily_card(user_id: int, shop_date: str, slot: int) -> str:
    """Returns "ok", "expired", "sold", "poor" or "owned". Nothing changes unless "ok"."""
    async with aiosqlite.connect(DB_PATH) as db:
        # Lock before reading, so the same slot can't be bought twice.
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT coins, timezone, daily_shop_cards, daily_shop_date FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or row[3] != shop_date or not shop_is_current(row[3], row[1], time.time()):
            return "expired"  # closing without commit rolls back
        coins, cards = row[0], json.loads(row[2])
        if not 0 <= slot < len(cards):
            return "expired"
        card = cards[slot]
        if card["sold"]:
            return "sold"
        if coins < card["price"]:
            return "poor"
        try:
            await db.execute(
                "INSERT INTO cards (owner_id, name, universe, rarity, power, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, card["name"], card["universe"], card["rarity"], card["power"], int(time.time()))
            )
        except sqlite3.IntegrityError:
            return "owned"
        card["sold"] = True
        await db.execute(
            "UPDATE users SET coins = coins - ?, daily_shop_cards = ? WHERE user_id = ?",
            (card["price"], json.dumps(cards), user_id)
        )
        await db.commit()
        return "ok"

async def find_users(query: str) -> List[Dict]:
    """Find players by Telegram ID or @username."""
    query = query.strip()
    if query.startswith("@"):
        sql, value = "SELECT * FROM users WHERE username = ? COLLATE NOCASE", query[1:]
    elif query.isdecimal() and len(query) <= 18:
        sql, value = "SELECT * FROM users WHERE user_id = ?", int(query)
    else:
        return []
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(sql, (value,)) as cur:
            return [dict(r) for r in await cur.fetchall()]

async def delete_user(user_id: int):
    """Remove a player and everything they own, in one transaction."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM market WHERE seller_id = ?", (user_id,))
        await db.execute("DELETE FROM shop_offers WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM cards WHERE owner_id = ?", (user_id,))
        await db.execute("UPDATE users SET marriage_id = 0 WHERE marriage_id = ?", (user_id,))
        await db.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        await db.commit()

async def admin_change_coins(user_id: int, amount: int) -> int:
    """Add or (negative) deduct coins, never below zero. Returns the new balance."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET coins = MAX(coins + ?, 0) WHERE user_id = ?", (amount, user_id))
        await db.commit()
        async with db.execute("SELECT coins FROM users WHERE user_id = ?", (user_id,)) as cur:
            return (await cur.fetchone())[0]

async def clear_player(user_id: int):
    """Wipe a player's progress. A ban survives the wipe."""
    user = await get_user(user_id)
    await delete_user(user_id)
    if user and user["is_banned"]:
        await create_user(user_id, user["username"])
        await update_user(user_id, is_banned=1)

async def economy_stats() -> Dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT
                (SELECT COUNT(*) FROM users) AS users,
                (SELECT COUNT(*) FROM users WHERE is_banned = 1) AS banned,
                (SELECT COUNT(*) FROM users WHERE is_premium = 1 AND premium_until > ?) AS premium,
                (SELECT COALESCE(SUM(coins), 0) FROM users) AS coins,
                (SELECT COUNT(*) FROM cards) AS cards,
                (SELECT COUNT(*) FROM cards WHERE rarity = 'secret') AS secrets,
                (SELECT COUNT(*) FROM market) AS listings
        """, (int(time.time()),)) as cur:
            return dict(await cur.fetchone())

async def count_eligible() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users WHERE is_banned = 0") as cur:
            return (await cur.fetchone())[0]

async def mass_reward(kind: str, value: int) -> int:
    """Apply one reward to every player who isn't banned, in one transaction. Returns how many."""
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        if kind == "coins":
            cur = await db.execute("UPDATE users SET coins = coins + ? WHERE is_banned = 0", (value,))
            count = cur.rowcount
        elif kind == "premium":
            cur = await db.execute(
                "UPDATE users SET is_premium = 1, premium_until = MAX(COALESCE(premium_until, 0), ?) + ? "
                "WHERE is_banned = 0",
                (now, value * 86400)
            )
            count = cur.rowcount
        elif kind == "cooldown":
            cur = await db.execute("UPDATE users SET last_spin_time = NULL WHERE is_banned = 0")
            count = cur.rowcount
        elif kind == "chest":
            async with db.execute("SELECT user_id FROM users WHERE is_banned = 0") as cur:
                players = [row[0] for row in await cur.fetchall()]
            # get_random_card never returns SECRET cards.
            await db.executemany(
                "INSERT INTO cards (owner_id, name, universe, rarity, power, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                [(player, *get_random_card(), now) for player in players for _ in range(value * CHEST_CARDS)]
            )
            count = len(players)
        else:
            raise ValueError(f"Unknown reward: {kind}")
        await db.commit()
        return count

async def get_user_cards(user_id: int) -> List[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM cards WHERE owner_id = ? ORDER BY power DESC", (user_id,)) as cur:
            return [dict(r) for r in await cur.fetchall()]

async def get_card(card_id: int) -> Optional[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM cards WHERE id = ?", (card_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

async def get_top_players(limit: int = 10) -> List[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT user_id, nickname, coins, wins FROM users WHERE is_banned = 0 ORDER BY coins DESC LIMIT ?", (limit,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]

async def add_promo(code: str, coins: int, uses: int, premium_days: int = 0):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO promos (code, coins, uses_left, premium_days) VALUES (?, ?, ?, ?)",
            (code.upper(), coins, uses, premium_days)
        )
        await db.commit()

async def use_promo(code: str) -> Optional[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM promos WHERE code = ? AND uses_left > 0", (code.upper(),)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            promo = dict(row)
            await db.execute("UPDATE promos SET uses_left = uses_left - 1 WHERE code = ?", (code.upper(),))
            await db.commit()
            return promo

async def add_to_market(seller_id: int, card_id: int, price: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO market (seller_id, card_id, price, created_at) VALUES (?, ?, ?, ?)",
            (seller_id, card_id, price, int(time.time()))
        )
        await db.commit()
        return cur.lastrowid

async def get_market_listings(limit: int = 15) -> List[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT m.id as market_id, m.price, m.seller_id,
                   c.id as card_id, c.name, c.universe, c.rarity, c.power
            FROM market m
            JOIN cards c ON m.card_id = c.id
            WHERE m.seller_id NOT IN (SELECT user_id FROM users WHERE is_banned = 1)
            ORDER BY m.created_at DESC LIMIT ?
        """, (limit,)) as cur:
            return [dict(r) for r in await cur.fetchall()]

async def get_market_item(market_id: int) -> Optional[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT m.id as market_id, m.price, m.seller_id,
                   c.id as card_id, c.name, c.universe, c.rarity, c.power, c.owner_id
            FROM market m
            JOIN cards c ON m.card_id = c.id
            WHERE m.id = ?
        """, (market_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

async def remove_from_market(market_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM market WHERE id = ?", (market_id,))
        await db.commit()

async def is_card_on_market(card_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT 1 FROM market WHERE card_id = ?", (card_id,)) as cur:
            return await cur.fetchone() is not None

# ====================== CARDS ======================
CARD_POOL = [
    ("Paimon", "Genshin Impact", "mythic", 9500),
    ("Paimon (Hungry)", "Genshin Impact", "legendary", 7800),
    ("Zhongli", "Genshin Impact", "mythic", 9700),
    ("Raiden", "Genshin Impact", "mythic", 9600),
    ("Hu Tao", "Genshin Impact", "legendary", 8400),
    ("Ganyu", "Genshin Impact", "legendary", 8200),
    ("Naruto", "Naruto", "legendary", 8200),
    ("Sasuke", "Naruto", "epic", 6100),
    ("Itachi", "Naruto", "epic", 6500),
    ("Madara", "Naruto", "mythic", 9800),
    ("Goku", "Dragon Ball", "mythic", 9800),
    ("Vegeta", "Dragon Ball", "legendary", 8000),
    ("Luffy", "One Piece", "legendary", 7900),
    ("Zoro", "One Piece", "epic", 5800),
    ("Eren", "Attack on Titan", "legendary", 7700),
    ("Levi", "Attack on Titan", "legendary", 8500),
    ("Tanjiro", "Demon Slayer", "epic", 5600),
    ("Nezuko", "Demon Slayer", "rare", 3200),
    ("Ainz", "Overlord", "mythic", 9200),
    ("Albedo", "Overlord", "legendary", 8100),
    ("Kirito", "SAO", "epic", 5900),
    ("Asuna", "SAO", "rare", 3100),
    ("Saber", "Fate", "legendary", 8300),
    ("Rem", "Re:Zero", "epic", 6200),
    ("Emilia", "Re:Zero", "rare", 3400),
    ("Megumin", "Konosuba", "rare", 2900),
    ("Gojo", "Jujutsu Kaisen", "mythic", 9900),
    ("Sukuna", "Jujutsu Kaisen", "mythic", 9850),
    ("Yuji", "Jujutsu Kaisen", "epic", 5700),
    ("Ichigo", "Bleach", "legendary", 8000),
    ("Light", "Death Note", "legendary", 7500),
    ("Amber", "Genshin Impact", "common", 1500),
    ("Konohamaru", "Naruto", "common", 1300),
    ("Krillin", "Dragon Ball", "common", 1800),
    ("Usopp", "One Piece", "common", 1600),
    ("Sasha", "Attack on Titan", "common", 1700),
    ("Murata", "Demon Slayer", "common", 1100),
    ("Kon", "Bleach", "common", 1000),
    ("Matsuda", "Death Note", "common", 900),
]

# Separate from CARD_POOL so chests, the shop tiers and /givecard never hand them out.
SECRET_CARDS = [
    ("Monkey D. Luffy (Gear 5)", "One Piece", "secret", 50000),
    ("Sosuke Aizen (Thousand-Year Blood War)", "Bleach", "secret", 50000),
    ("Sosuke Aizen (Hogyoku)", "Bleach", "secret", 50000),
]

def roll_rarity() -> str:
    r = random.randint(1, 100)
    acc = 0
    for rarity, data in RARITIES.items():
        acc += data["chance"]
        if r <= acc:
            return rarity
    return "common"

def get_random_card(force_rarity: str = None):
    rarity = force_rarity or roll_rarity()
    pool = [c for c in CARD_POOL if c[2] == rarity] or CARD_POOL
    return random.choice(pool)

def roll_spin_card(premium: bool):
    """A /random drop: the only roll that can produce a SECRET card."""
    if random.randrange(SECRET_ODDS) == 0:
        return random.choice(SECRET_CARDS)
    if premium and random.random() < PREMIUM_BOOST:
        return get_random_card(force_rarity=random.choice(["epic", "legendary"]))
    return get_random_card()

def with_premium_bonus(coins: int, premium: bool) -> int:
    return coins * 3 // 2 if premium else coins

# ====================== KEYBOARDS ======================
def rarity_name(rarity: str) -> str:
    return t(f"rarity_{rarity}")

def language_kb():
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("🇬🇧 English", callback_data="lang:en"),
        InlineKeyboardButton("🇷🇺 Русский", callback_data="lang:ru"),
    )
    return kb

def shop_kb(secret_name: str = None):
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(InlineKeyboardButton(t("shop_common"), callback_data="buy_common"))
    kb.add(InlineKeyboardButton(t("shop_rare"), callback_data="buy_rare"))
    kb.add(InlineKeyboardButton(t("shop_epic"), callback_data="buy_epic"))
    kb.add(InlineKeyboardButton(t("shop_chest"), callback_data="buy_chest3"))
    for index, card in enumerate(SECRET_CARDS):
        if card[0] == secret_name:
            kb.add(InlineKeyboardButton(f"🌌 {secret_name} — {SECRET_SHOP_PRICE:,}🪙", callback_data=f"secret:{index}"))
    kb.add(InlineKeyboardButton(t("daily_shop_btn"), callback_data="dailyopen"))
    return kb

def market_main_kb():
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(InlineKeyboardButton(t("market_view_btn"), callback_data="market_list"))
    kb.add(InlineKeyboardButton(t("market_sell_btn"), callback_data="market_sell"))
    kb.add(InlineKeyboardButton(t("market_my_btn"), callback_data="market_my"))
    return kb

# ====================== BOT ======================
logging.basicConfig(level=logging.INFO)
class KeyboardRemovingBot(Bot):
    """Every message without its own buttons also removes the old bottom keyboard."""

    async def send_message(self, *args, reply_markup=None, **kwargs):
        return await super().send_message(
            *args, reply_markup=reply_markup or ReplyKeyboardRemove(), **kwargs
        )

bot = KeyboardRemovingBot(token=BOT_TOKEN, parse_mode="HTML")
storage = MemoryStorage()
dp = Dispatcher(bot, storage=storage)

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

async def get_language(tg_user: types.User) -> str:
    """The saved language, or the Telegram app's language until one is picked."""
    user = await get_user(tg_user.id)
    if user and user["language"] in LANGUAGES:
        return user["language"]
    return "ru" if (tg_user.language_code or "").startswith("ru") else "en"

def bot_commands(lang: str) -> List[BotCommand]:
    return [BotCommand(command, ru if lang == "ru" else en) for command, en, ru in COMMANDS]

async def set_chat_commands(chat_id: int, lang: str):
    """Show the "/" menu in the saved language, whatever the Telegram app's language is."""
    try:
        await bot.set_my_commands(bot_commands(lang), scope=BotCommandScopeChat(chat_id))
    except TelegramAPIError:
        logging.exception("Could not set the command menu for chat %s", chat_id)

def premium_status(until: Optional[int]) -> str:
    if until is None:
        return "❌"
    date = datetime.fromtimestamp(until, timezone.utc).strftime("%Y-%m-%d %H:%M")
    return t("premium_active", date=date)

async def premium_menu(user_id: int):
    until = await check_premium(user_id)
    user = await get_user(user_id)
    kb = InlineKeyboardMarkup(row_width=1)
    for days, price in PREMIUM_PRICES.items():
        kb.add(InlineKeyboardButton(
            t("premium_buy_btn", days=days, price=f"{price:,}"),
            callback_data=f"premium:{days}:{until or 0}"
        ))
    return t("premium", coins=user["coins"], status=premium_status(until)), kb

class LanguageMiddleware(BaseMiddleware):
    async def on_pre_process_message(self, message: types.Message, data: dict):
        current_lang.set(await get_language(message.from_user))
        await self._stop_banned(message.from_user, message.chat, message.answer)
        # A command while the admin panel or time zone prompt waits for input leaves that mode.
        if message.is_command():
            state = dp.current_state(chat=message.chat.id, user=message.from_user.id)
            waiting = (*AdminSingle.all_states_names, *AdminMass.all_states_names,
                       TimezoneStates.waiting_zone.state)
            if await state.get_state() in waiting:
                await state.finish()

    async def on_pre_process_callback_query(self, callback: types.CallbackQuery, data: dict):
        current_lang.set(await get_language(callback.from_user))
        user = await get_user(callback.from_user.id)
        if user and user["is_banned"] and not is_admin(callback.from_user.id):
            await callback.answer(t("banned"), show_alert=True)
            raise CancelHandler()

    async def _stop_banned(self, tg_user: types.User, chat: types.Chat, answer):
        user = await get_user(tg_user.id)
        if user and user["is_banned"] and not is_admin(tg_user.id):
            if chat.type == "private":  # stay silent in groups
                await answer(t("banned"))
            raise CancelHandler()

dp.middleware.setup(LanguageMiddleware())

def format_hms(seconds: int) -> str:
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"

# ---------- START ----------
@dp.message_handler(commands=["start"])
async def cmd_start(message: types.Message):
    user = message.from_user
    await create_user(user.id, user.username, user.full_name)
    await update_user(user.id, username=user.username)
    saved = (await get_user(user.id))["language"]
    if saved not in LANGUAGES:
        # One message can't carry both markups: drop the old keyboard, then ask.
        await message.answer("👋")
        await message.answer(CHOOSE_LANGUAGE, reply_markup=language_kb())
        return
    if message.chat.type == "private":
        await set_chat_commands(message.chat.id, saved)
    await message.answer(t("welcome", name=user.full_name))

@dp.message_handler(commands=["help"])
async def cmd_help(message: types.Message):
    await message.answer(t("help"))

@dp.message_handler(commands=["language"])
async def cmd_language(message: types.Message):
    await message.answer(CHOOSE_LANGUAGE, reply_markup=language_kb())

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("lang:"))
async def choose_language(callback: types.CallbackQuery):
    lang = callback.data.split(":")[1]
    if lang not in LANGUAGES:
        await callback.answer()
        return
    user = callback.from_user
    await create_user(user.id, user.username, user.full_name)
    first_choice = (await get_user(user.id))["language"] is None
    await update_user(user.id, language=lang)
    current_lang.set(lang)
    if callback.message.chat.type == "private":
        await set_chat_commands(callback.message.chat.id, lang)
    await callback.message.edit_text(t("language_set"))
    if first_choice:
        await callback.message.answer(t("welcome", name=user.full_name))
    await callback.answer()

# ---------- CARDS ----------
@dp.message_handler(commands=["random", "card"])
@dp.message_handler(lambda m: m.text and m.text.lower() in ["random", "card"])
async def cmd_random(message: types.Message):
    if not await get_user(message.from_user.id):
        await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)

    premium = await check_premium(message.from_user.id) is not None
    card = roll_spin_card(premium)
    name, universe, rarity, power = card
    coins = with_premium_bonus(DROP_COINS[rarity], premium)
    cooldown = PREMIUM_SPIN_COOLDOWN if premium else SPIN_COOLDOWN
    card_id, wait = await spin_card(message.from_user.id, card, cooldown, coins)
    if wait:
        await message.answer(t("spin_wait", time=format_hms(wait)))
        return
    if card_id is None:
        await message.answer(t("secret_duplicate", name=name, coins=coins))
        return
    emoji = RARITIES[rarity]["emoji"]
    await message.answer(t(
        "card_found", emoji=emoji, name=name, universe=universe,
        rarity=rarity_name(rarity).upper(), power=power, id=card_id
    ) + t("coins_earned", coins=coins))

@dp.message_handler(lambda m: m.text and not m.text.startswith("/") and "paimon" in m.text.lower())
async def paimon_card(message: types.Message):
    if not await get_user(message.from_user.id):
        await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)

    if random.random() < 0.3:
        name, universe, rarity, power = "Paimon (Hungry)", "Genshin Impact", "legendary", 7800
    else:
        name, universe, rarity, power = "Paimon", "Genshin Impact", "mythic", 9500

    premium = await check_premium(message.from_user.id) is not None
    cooldown = PREMIUM_SPIN_COOLDOWN if premium else SPIN_COOLDOWN
    card_id, wait = await spin_card(message.from_user.id, (name, universe, rarity, power), cooldown, 0)
    if card_id is None:
        await message.answer(t("spin_wait", time=format_hms(wait)))
        return
    emoji = RARITIES[rarity]["emoji"]
    await message.answer(t(
        "card_special", emoji=emoji, name=name, universe=universe,
        rarity=rarity_name(rarity).upper(), power=power, id=card_id
    ))

@dp.message_handler(commands=["chest"])
async def cmd_chest(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)

    if user["coins"] < CHEST_COST:
        await message.answer(t("need_coins_chest", cost=CHEST_COST, coins=user["coins"]))
        return

    await add_coins(message.from_user.id, -CHEST_COST)
    cards = []
    for _ in range(3):
        name, universe, rarity, power = get_random_card()
        await add_card(message.from_user.id, name, universe, rarity, power)
        emoji = RARITIES[rarity]["emoji"]
        cards.append(t("chest_line", emoji=emoji, name=name, rarity=rarity_name(rarity), power=power))

    await message.answer(t("chest_opened") + "\n".join(cards))

@dp.message_handler(commands=["bonus"])
async def cmd_bonus(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)

    now = int(time.time())
    if now - user["last_daily"] < 86400:
        left = 86400 - (now - user["last_daily"])
        h, m = divmod(left // 60, 60)
        await message.answer(t("bonus_wait", h=h, m=m))
        return

    bonus = with_premium_bonus(DAILY_BONUS, await check_premium(message.from_user.id) is not None)
    await update_user(message.from_user.id, last_daily=now)
    await add_coins(message.from_user.id, bonus)

    name, universe, rarity, power = get_random_card()
    await add_card(message.from_user.id, name, universe, rarity, power)
    emoji = RARITIES[rarity]["emoji"]

    await message.answer(t("bonus", coins=bonus, emoji=emoji, name=name, rarity=rarity_name(rarity)))

@dp.message_handler(commands=["quests"])
async def cmd_quests(message: types.Message):
    await message.answer(t("quests"))

# ---------- PROFILE ----------
@dp.message_handler(commands=["profile", "me"])
async def cmd_profile(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
        user = await get_user(message.from_user.id)

    cards = await get_user_cards(message.from_user.id)
    total_power = sum(c["power"] for c in cards)
    premium = premium_status(await check_premium(message.from_user.id))

    text = t(
        "profile", nickname=user["nickname"], coins=user["coins"], cards=len(cards),
        power=total_power, wins=user["wins"], losses=user["losses"], premium=premium
    )
    if cards:
        text += t("top_cards")
        for c in cards[:5]:
            emoji = RARITIES.get(c["rarity"], {}).get("emoji", "⚪")
            text += f"{emoji} {c['name']} ({rarity_name(c['rarity'])}) — {c['power']}\n"

    await message.answer(text)

@dp.message_handler(commands=["name"])
async def cmd_name(message: types.Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(t("name_usage"))
        return
    new_name = args[1][:32]
    await update_user(message.from_user.id, nickname=new_name)
    await message.answer(t("name_changed", name=new_name))

@dp.message_handler(commands=["settings"])
async def cmd_settings(message: types.Message):
    await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    user = await get_user(message.from_user.id)
    kb = language_kb()
    kb.add(InlineKeyboardButton(t("timezone_btn"), callback_data="tzmenu"))
    await message.answer(t("settings", zone=zone_label(user["timezone"])), reply_markup=kb)

@dp.message_handler(commands=["top"])
async def cmd_top(message: types.Message):
    top = await get_top_players(10)
    if not top:
        await message.answer(t("top_empty"))
        return
    text = t("top_title")
    medals = ["🥇", "🥈", "🥉"]
    for i, p in enumerate(top, 1):
        medal = medals[i-1] if i <= 3 else f"{i}."
        text += t("top_line", medal=medal, nickname=p["nickname"], coins=p["coins"], wins=p["wins"])
    await message.answer(text)

# ---------- ECONOMY ----------
@dp.message_handler(commands=["shop"])
async def cmd_shop(message: types.Message):
    await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    offer = await shop_offer(message.from_user.id)
    text = t("shop")
    if offer:
        text += t("shop_secret", name=offer, price=f"{SECRET_SHOP_PRICE:,}")
    await message.answer(text, reply_markup=shop_kb(offer))

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("secret:"))
async def shop_buy_secret(callback: types.CallbackQuery):
    card = SECRET_CARDS[int(callback.data.split(":")[1])]
    result = await buy_secret(callback.from_user.id, card)
    if result != "ok":
        key = {"gone": "offer_gone", "poor": "not_enough_coins_alert", "owned": "secret_owned"}[result]
        await callback.answer(t(key), show_alert=True)
        return
    await callback.message.answer(t("secret_bought", name=card[0]))
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("buy_"))
async def shop_buy(callback: types.CallbackQuery):
    user = await get_user(callback.from_user.id)
    if not user:
        await create_user(callback.from_user.id, callback.from_user.username)
        user = await get_user(callback.from_user.id)

    prices = {"buy_common": 200, "buy_rare": 500, "buy_epic": 1200, "buy_chest3": 800}
    rarity_map = {"buy_common": "common", "buy_rare": "rare", "buy_epic": "epic"}
    action = callback.data
    price = prices.get(action)
    if not price:
        await callback.answer(t("unknown_item"))
        return
    if user["coins"] < price:
        await callback.answer(t("not_enough_coins_alert"), show_alert=True)
        return

    await add_coins(callback.from_user.id, -price)

    if action == "buy_chest3":
        cards_text = []
        for _ in range(3):
            name, universe, rarity, power = get_random_card()
            await add_card(callback.from_user.id, name, universe, rarity, power)
            emoji = RARITIES[rarity]["emoji"]
            cards_text.append(f"{emoji} {name} ({rarity_name(rarity)})")
        await callback.message.answer(t("bought_chest") + "\n".join(cards_text))
    else:
        rarity = rarity_map[action]
        name, universe, _, power = get_random_card(force_rarity=rarity)
        await add_card(callback.from_user.id, name, universe, rarity, power)
        emoji = RARITIES[rarity]["emoji"]
        await callback.message.answer(t("bought_card", emoji=emoji, name=name, rarity=rarity_name(rarity), power=power))
    await callback.answer()

@dp.message_handler(commands=["promo"])
async def cmd_promo(message: types.Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(t("promo_usage"))
        return
    promo = await use_promo(args[1].strip())
    if not promo:
        await message.answer(t("promo_invalid"))
        return
    await add_coins(message.from_user.id, promo["coins"])
    text = t("promo_ok", coins=promo["coins"])
    if promo["premium_days"] > 0:
        await extend_premium(message.from_user.id, promo["premium_days"])
        text += t("promo_premium", days=promo["premium_days"])
    await message.answer(text)

@dp.message_handler(commands=["premium"])
async def cmd_premium(message: types.Message):
    await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    text, kb = await premium_menu(message.from_user.id)
    await message.answer(text, reply_markup=kb)

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("premium:"))
async def buy_premium(callback: types.CallbackQuery):
    _, days, seen_until = callback.data.split(":")
    days = int(days)
    if days not in PREMIUM_PRICES:
        await callback.answer()
        return
    result = await purchase_premium(callback.from_user.id, days, int(seen_until))
    if result != "ok":
        key = {"poor": "not_enough_coins_alert", "outdated": "premium_outdated"}[result]
        await callback.answer(t(key), show_alert=True)
        return
    until = await check_premium(callback.from_user.id)
    text, kb = await premium_menu(callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.message.answer(t("premium_bought", days=days, status=premium_status(until)))
    await callback.answer()

@dp.message_handler(commands=["rob"])
async def cmd_rob(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)

    now = int(time.time())
    if now - user["last_rob"] < ROB_COOLDOWN:
        left = ROB_COOLDOWN - (now - user["last_rob"])
        await message.answer(t("rob_wait", min=left // 60))
        return

    top = await get_top_players(20)
    victims = [p for p in top if p["user_id"] != message.from_user.id and p["coins"] > 100]
    if not victims:
        await message.answer(t("rob_nobody"))
        return

    victim = random.choice(victims)
    stolen = random.randint(30, min(200, victim["coins"] // 10))
    await add_coins(message.from_user.id, stolen)
    await add_coins(victim["user_id"], -stolen)
    await update_user(message.from_user.id, last_rob=now)
    await message.answer(t("robbed", name=victim["nickname"], coins=stolen))

@dp.message_handler(commands=["market"])
async def cmd_market(message: types.Message):
    await message.answer(t("market"), reply_markup=market_main_kb())

@dp.callback_query_handler(lambda c: c.data == "market_list")
async def market_list(callback: types.CallbackQuery):
    listings = await get_market_listings(12)
    if not listings:
        await callback.message.edit_text(t("market_empty"), reply_markup=market_main_kb())
        await callback.answer()
        return
    text = t("listings")
    kb = InlineKeyboardMarkup(row_width=1)
    for item in listings[:8]:
        emoji = RARITIES.get(item["rarity"], {}).get("emoji", "⚪")
        text += f"{emoji} <b>{item['name']}</b> ({rarity_name(item['rarity'])}) — <b>{item['price']}</b>🪙\n"
        kb.add(InlineKeyboardButton(
            f"{item['name']} — {item['price']}🪙",
            callback_data=f"market_view:{item['market_id']}"
        ))
    kb.add(InlineKeyboardButton(t("back"), callback_data="market_back"))
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data == "market_back")
async def market_back(callback: types.CallbackQuery):
    await callback.message.edit_text(t("market_choose"), reply_markup=market_main_kb())
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("market_view:"))
async def market_view(callback: types.CallbackQuery):
    market_id = int(callback.data.split(":")[1])
    item = await get_market_item(market_id)
    if not item:
        await callback.answer(t("listing_gone"), show_alert=True)
        return
    emoji = RARITIES.get(item["rarity"], {}).get("emoji", "⚪")
    is_owner = item["seller_id"] == callback.from_user.id
    text = t(
        "listing", emoji=emoji, name=item["name"], universe=item["universe"],
        rarity=rarity_name(item["rarity"]).upper(), power=item["power"],
        price=item["price"], id=item["card_id"]
    )
    kb = InlineKeyboardMarkup()
    if is_owner:
        kb.add(InlineKeyboardButton(t("remove_listing_btn"), callback_data=f"market_remove:{market_id}"))
    else:
        kb.add(InlineKeyboardButton(t("buy_btn"), callback_data=f"market_buy:{market_id}"))
    kb.add(InlineKeyboardButton(t("back"), callback_data="market_list"))
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("market_buy:"))
async def market_buy(callback: types.CallbackQuery):
    market_id = int(callback.data.split(":")[1])
    item = await get_market_item(market_id)
    if not item:
        await callback.answer(t("listing_gone"), show_alert=True)
        return
    if item["seller_id"] == callback.from_user.id:
        await callback.answer(t("own_card"), show_alert=True)
        return
    result = await buy_listing(market_id, callback.from_user.id)
    if result != "ok":
        key = {"gone": "listing_gone", "poor": "not_enough_coins_alert", "owned": "secret_owned"}[result]
        await callback.answer(t(key), show_alert=True)
        return
    await callback.message.edit_text(t("bought_listing", name=item["name"], price=item["price"]))
    await callback.answer(t("purchase_ok"))

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("market_remove:"))
async def market_remove(callback: types.CallbackQuery):
    market_id = int(callback.data.split(":")[1])
    item = await get_market_item(market_id)
    if not item or item["seller_id"] != callback.from_user.id:
        await callback.answer(t("not_your_listing"), show_alert=True)
        return
    await remove_from_market(market_id)
    await callback.message.edit_text(t("listing_removed"))
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data == "market_sell")
async def market_sell_start(callback: types.CallbackQuery):
    cards = await get_user_cards(callback.from_user.id)
    available = []
    for c in cards:
        if not await is_card_on_market(c["id"]):
            available.append(c)
    if not available:
        await callback.answer(t("no_free_cards"), show_alert=True)
        return
    kb = InlineKeyboardMarkup(row_width=1)
    for c in available[:8]:
        emoji = RARITIES.get(c["rarity"], {}).get("emoji", "⚪")
        kb.add(InlineKeyboardButton(
            f"{emoji} {c['name']} (#{c['id']})",
            callback_data=f"market_sellcard:{c['id']}"
        ))
    kb.add(InlineKeyboardButton(t("back"), callback_data="market_back"))
    await callback.message.edit_text(t("choose_sell"), reply_markup=kb)
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("market_sellcard:"))
async def market_sellcard(callback: types.CallbackQuery):
    card_id = int(callback.data.split(":")[1])
    card = await get_card(card_id)
    if not card or card["owner_id"] != callback.from_user.id:
        await callback.answer(t("card_not_found"), show_alert=True)
        return
    if await is_card_on_market(card_id):
        await callback.answer(t("already_listed_alert"), show_alert=True)
        return
    await callback.message.edit_text(t("sell_how", name=card["name"], id=card_id))
    await callback.answer()

@dp.message_handler(commands=["sell"])
async def cmd_sell(message: types.Message):
    args = message.text.split()
    if len(args) < 3:
        await message.answer(t("sell_usage"))
        return
    try:
        card_id = int(args[1])
        price = int(args[2])
    except ValueError:
        await message.answer(t("numbers_only"))
        return
    if price < 50:
        await message.answer(t("min_price"))
        return
    card = await get_card(card_id)
    if not card or card["owner_id"] != message.from_user.id:
        await message.answer(t("not_your_card"))
        return
    if await is_card_on_market(card_id):
        await message.answer(t("already_listed"))
        return
    market_id = await add_to_market(message.from_user.id, card_id, price)
    emoji = RARITIES.get(card["rarity"], {}).get("emoji", "⚪")
    await message.answer(t("listed", emoji=emoji, name=card["name"], price=price, id=market_id))

@dp.callback_query_handler(lambda c: c.data == "market_my")
async def market_my(callback: types.CallbackQuery):
    listings = await get_market_listings(50)
    my = [l for l in listings if l["seller_id"] == callback.from_user.id]
    if not my:
        await callback.answer(t("no_listings"), show_alert=True)
        return
    text = t("your_listings")
    kb = InlineKeyboardMarkup(row_width=1)
    for item in my:
        emoji = RARITIES.get(item["rarity"], {}).get("emoji", "⚪")
        text += f"{emoji} {item['name']} — {item['price']}🪙\n"
        kb.add(InlineKeyboardButton(
            t("remove_named_btn", name=item["name"]),
            callback_data=f"market_remove:{item['market_id']}"
        ))
    kb.add(InlineKeyboardButton(t("back"), callback_data="market_back"))
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()

# ---------- GAMES ----------
@dp.message_handler(commands=["dice", "diceplay"])
async def cmd_dice(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)
    if user["coins"] < 50:
        await message.answer(t("dice_min"))
        return
    bet = 50
    await add_coins(message.from_user.id, -bet)
    player = random.randint(1, 6)
    bot_roll = random.randint(1, 6)
    if player > bot_roll:
        win = bet * 2
        await add_coins(message.from_user.id, win)
        await update_user(message.from_user.id, wins=user["wins"] + 1)
        result = t("dice_won", p=player, b=bot_roll, win=win)
    elif player < bot_roll:
        await update_user(message.from_user.id, losses=user["losses"] + 1)
        result = t("dice_lost", p=player, b=bot_roll)
    else:
        await add_coins(message.from_user.id, bet)
        result = t("dice_draw", p=player, b=bot_roll)
    await message.answer(t("dice_result", p=player, b=bot_roll, result=result))

@dp.message_handler(commands=["duel"])
async def cmd_duel(message: types.Message):
    if message.chat.type == "private":
        await message.answer(t("duel_groups"))
        return
    args = message.text.split()
    if len(args) < 2:
        await message.answer(t("duel_usage", min=DUEL_MIN_BET))
        return
    try:
        bet = int(args[1])
    except ValueError:
        await message.answer(t("bet_number"))
        return
    if bet < DUEL_MIN_BET:
        await message.answer(t("min_bet", min=DUEL_MIN_BET))
        return
    user = await get_user(message.from_user.id)
    if not user or user["coins"] < bet:
        await message.answer(t("not_enough_coins"))
        return
    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton(t("accept_btn"), callback_data=f"duel_accept:{message.from_user.id}:{bet}"),
        InlineKeyboardButton(t("decline_btn"), callback_data=f"duel_decline:{message.from_user.id}")
    )
    await message.answer(
        t("duel_challenge", name=message.from_user.full_name, bet=bet),
        reply_markup=kb
    )

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("duel_accept:"))
async def duel_accept(callback: types.CallbackQuery):
    _, challenger_id, bet = callback.data.split(":")
    challenger_id, bet = int(challenger_id), int(bet)
    if callback.from_user.id == challenger_id:
        await callback.answer(t("own_duel"), show_alert=True)
        return
    user1 = await get_user(challenger_id)
    user2 = await get_user(callback.from_user.id)
    if not user1 or not user2 or user1["is_banned"] or user1["coins"] < bet or user2["coins"] < bet:
        await callback.answer(t("duel_no_coins"), show_alert=True)
        return
    await add_coins(challenger_id, -bet)
    await add_coins(callback.from_user.id, -bet)
    p1, p2 = random.randint(1, 6), random.randint(1, 6)
    if p1 > p2:
        await add_coins(challenger_id, bet * 2)
        winner = t("winner_id", id=challenger_id)
    elif p2 > p1:
        await add_coins(callback.from_user.id, bet * 2)
        winner = t("winner", name=callback.from_user.full_name)
    else:
        await add_coins(challenger_id, bet)
        await add_coins(callback.from_user.id, bet)
        winner = t("duel_draw")
    await callback.message.edit_text(t("duel_result", p1=p1, p2=p2, winner=winner))
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("duel_decline:"))
async def duel_decline(callback: types.CallbackQuery):
    await callback.message.edit_text(t("duel_declined"))
    await callback.answer()

@dp.message_handler(commands=["lottery"])
async def cmd_lottery(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)
    if user["coins"] < LOTTERY_TICKET:
        await message.answer(t("ticket_cost", cost=LOTTERY_TICKET))
        return
    await add_coins(message.from_user.id, -LOTTERY_TICKET)
    roll = random.randint(1, 100)
    if roll <= 2:
        prize = 5000
        text = t("jackpot", prize=prize)
    elif roll <= 10:
        prize = 800
        text = t("big_win", prize=prize)
    elif roll <= 30:
        prize = 250
        text = t("small_win", prize=prize)
    else:
        prize = 0
        text = t("no_luck")
    if prize:
        await add_coins(message.from_user.id, prize)
    await message.answer(t("lottery", text=text))

# ---------- FUN ----------
@dp.message_handler(commands=["rp", "roleplay"])
async def cmd_rp(message: types.Message):
    actions = t("rp_actions").split("|")
    action = random.choice(actions)
    target = message.reply_to_message.from_user.full_name if message.reply_to_message else t("the_air")
    await message.answer(t("rp", name=message.from_user.full_name, action=action, target=target))

@dp.message_handler(commands=["marriage"])
async def cmd_marriage(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)
    if user["marriage_id"]:
        await message.answer(t("already_married", id=user["marriage_id"]))
        return
    if not message.reply_to_message:
        await message.answer(t("marry_reply"))
        return
    partner = message.reply_to_message.from_user
    if partner.id == message.from_user.id:
        await message.answer(t("marry_self"))
        return
    await update_user(message.from_user.id, marriage_id=partner.id)
    await update_user(partner.id, marriage_id=message.from_user.id)
    await message.answer(t("married", a=message.from_user.full_name, b=partner.full_name))

@dp.message_handler(commands=["divorce"])
async def cmd_divorce(message: types.Message):
    user = await get_user(message.from_user.id)
    if not user or not user["marriage_id"]:
        await message.answer(t("not_married"))
        return
    partner_id = user["marriage_id"]
    await update_user(message.from_user.id, marriage_id=0)
    await update_user(partner_id, marriage_id=0)
    await message.answer(t("divorced"))

@dp.message_handler(commands=["quote"])
async def cmd_quote(message: types.Message):
    cards = await get_user_cards(message.from_user.id)
    if not cards:
        await message.answer(t("no_cards"))
        return
    card = random.choice(cards)
    if card["name"] in ("Paimon", "Naruto", "Goku", "Luffy", "Levi", "Gojo"):
        q = t(f"quote_{card['name']}")
    else:
        q = t("quote_default", power=card["power"])
    await message.answer(t("quote", quote=q, name=card["name"], universe=card["universe"]))

@dp.message_handler(commands=["sticker"])
async def cmd_sticker(message: types.Message):
    cards = await get_user_cards(message.from_user.id)
    if not cards:
        await message.answer(t("need_card"))
        return
    card = random.choice(cards)
    await message.answer(t("sticker", name=card["name"], rarity=rarity_name(card["rarity"]), power=card["power"]))

# ---------- ADMIN ----------
@dp.message_handler(commands=["givecoins"])
async def admin_givecoins(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    args = message.text.split()
    if len(args) < 3:
        await message.answer(t("givecoins_usage"))
        return
    try:
        target_id = int(args[1])
        amount = int(args[2])
    except ValueError:
        await message.answer(t("numbers_required"))
        return
    if not await get_user(target_id):
        await create_user(target_id)
    await add_coins(target_id, amount)
    await message.answer(t("gave_coins", amount=amount, id=target_id))

@dp.message_handler(commands=["givecard"])
async def admin_givecard(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    args = message.text.split(maxsplit=2)
    if len(args) < 2:
        await message.answer(t("givecard_usage"))
        return
    try:
        target_id = int(args[1])
    except ValueError:
        await message.answer(t("userid_number"))
        return
    if not await get_user(target_id):
        await create_user(target_id)
    if len(args) >= 3:
        name_query = args[2].lower()
        found = next((c for c in CARD_POOL if name_query in c[0].lower()), None)
        if found:
            name, universe, rarity, power = found
        else:
            name, universe, rarity, power = get_random_card()
    else:
        name, universe, rarity, power = get_random_card()
    card_id = await add_card(target_id, name, universe, rarity, power)
    await message.answer(t("gave_card", name=name, card=card_id, id=target_id))

@dp.message_handler(commands=["addpromo"])
async def admin_addpromo(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    args = message.text.split()
    if len(args) < 4:
        await message.answer(t("addpromo_usage"))
        return
    code = args[1]
    try:
        coins = int(args[2])
        uses = int(args[3])
        premium_days = int(args[4]) if len(args) > 4 else 0
    except ValueError:
        await message.answer(t("numbers_required"))
        return
    await add_promo(code, coins, uses, premium_days)
    await message.answer(t("promo_created", code=code.upper(), coins=coins, uses=uses, days=premium_days))

class AdminSingle(StatesGroup):
    player = State()
    amount = State()
    card = State()
    quantity = State()
    days = State()
    ban = State()

class AdminMass(StatesGroup):
    value = State()
    confirm = State()

ALL_CARDS = CARD_POOL + SECRET_CARDS
# action -> button text key
SINGLE_ACTIONS = {
    "coins": "admin_coins_btn", "card": "admin_card_btn", "chest": "admin_chest_btn",
    "premium": "admin_premium_btn", "cooldown": "admin_cooldown_btn", "ban": "admin_ban_btn",
    "inspect": "admin_inspect_btn", "clear": "admin_clear_btn",
}
MASS_REWARDS = {
    "coins": "mass_coins_btn", "chest": "mass_chest_btn",
    "premium": "mass_premium_btn", "cooldown": "mass_cooldown_btn",
}

def admin_kb():
    kb = InlineKeyboardMarkup(row_width=1)
    for action, key in SINGLE_ACTIONS.items():
        kb.add(InlineKeyboardButton(t(key), callback_data=f"admin_single:start:{action}"))
    kb.add(InlineKeyboardButton(t("admin_mass_btn"), callback_data="admin_mass:menu"))
    kb.add(InlineKeyboardButton(t("admin_stats_btn"), callback_data="admin:stats"))
    kb.add(InlineKeyboardButton(t("cancel_btn"), callback_data="admin:cancel"))
    return kb

def admin_cancel_kb(*buttons: InlineKeyboardButton, row_width: int = 1):
    """The given buttons, always followed by Cancel."""
    kb = InlineKeyboardMarkup(row_width=row_width)
    kb.add(*buttons)
    kb.row(InlineKeyboardButton(t("cancel_btn"), callback_data="admin:cancel"))
    return kb

def rarity_kb():
    return admin_cancel_kb(*[
        InlineKeyboardButton(
            f"{data['emoji']} {rarity_name(rarity)}", callback_data=f"admin_single:rarity:{rarity}"
        ) for rarity, data in RARITIES.items()
    ], row_width=2)

def card_list_kb(indexes: List[int]):
    return admin_cancel_kb(*[
        InlineKeyboardButton(
            f"{RARITIES[ALL_CARDS[i][2]]['emoji']} {ALL_CARDS[i][0]}", callback_data=f"admin_single:pick:{i}"
        ) for i in indexes
    ])

def parse_number(text: Optional[str], low: int, high: int) -> Optional[int]:
    try:
        number = int((text or "").strip().replace(",", "").replace(" ", ""))
    except ValueError:
        return None
    return number if low <= number <= high else None

def when(timestamp: Optional[int]) -> str:
    if not timestamp:
        return "—"
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

async def inspect_report(user_id: int) -> str:
    premium_until = await check_premium(user_id)
    user = await get_user(user_id)
    cards = await get_user_cards(user_id)
    now = int(time.time())
    cooldown = PREMIUM_SPIN_COOLDOWN if premium_until else SPIN_COOLDOWN
    spin_left = max(0, (user["last_spin_time"] or 0) + cooldown - now)
    bonus_left = max(0, (user["last_daily"] or 0) + 86400 - now)
    counts = ", ".join(
        f"{rarity_name(r)}: {sum(c['rarity'] == r for c in cards)}" for r in RARITIES
    )
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM market WHERE seller_id = ?", (user_id,)) as cur:
            listings = (await cur.fetchone())[0]
    # Raw row, escaped: names are typed by players and may contain "<".
    raw = "\n".join(
        f"{column}: {html.escape(str(value)[:200])}"
        for column, value in user.items() if column != "daily_shop_cards"
    )
    shop = json.loads(user["daily_shop_cards"] or "[]")
    shop_text = ", ".join(f"{c['name']}{' ✅' if c['sold'] else ''}" for c in shop) or "—"
    best = "\n".join(f"#{c['id']} {c['name']} ({rarity_name(c['rarity'])})" for c in cards[:15])
    return t(
        "admin_report", id=user_id, raw=raw, premium=when(premium_until),
        spin=format_hms(spin_left), bonus=format_hms(bonus_left), cards=len(cards),
        counts=counts, listings=listings, shop=shop_text, best=best or "—"
    )

async def grant_card(user_id: int, card: tuple) -> str:
    try:
        card_id = await add_card(user_id, *card)
    except sqlite3.IntegrityError:
        return t("admin_secret_owned", id=user_id, name=card[0])
    return t("gave_card", name=card[0], card=card_id, id=user_id)

async def player_chosen(message: types.Message, state: FSMContext, action: str, player_id: int):
    """Second step of a single-player action, once the player is known."""
    await state.update_data(player_id=player_id)
    if action == "coins":
        await AdminSingle.amount.set()
        user = await get_user(player_id)
        await message.answer(t("admin_ask_amount", coins=user["coins"]), reply_markup=admin_cancel_kb())
    elif action == "card":
        await AdminSingle.card.set()
        await message.answer(t("admin_ask_card"), reply_markup=rarity_kb())
    elif action == "chest":
        await AdminSingle.quantity.set()
        await message.answer(t("admin_ask_chests", max=ADMIN_MAX_CHESTS), reply_markup=admin_cancel_kb())
    elif action == "premium":
        await AdminSingle.days.set()
        status = premium_status(await check_premium(player_id))
        await message.answer(t("admin_ask_days", status=status), reply_markup=admin_cancel_kb())
    elif action == "ban":
        if is_admin(player_id):
            await state.finish()
            await message.answer(t("admin_cannot_ban"))
            return
        await AdminSingle.ban.set()
        banned = (await get_user(player_id))["is_banned"]
        button = InlineKeyboardButton(
            t("admin_do_unban" if banned else "admin_do_ban"),
            callback_data=f"admin_single:ban:{player_id}:{0 if banned else 1}"
        )
        await message.answer(
            t("admin_is_banned" if banned else "admin_not_banned", id=player_id),
            reply_markup=admin_cancel_kb(button)
        )
    else:  # actions that need nothing more
        await state.finish()
        if action == "cooldown":
            await update_user(player_id, last_spin_time=None, last_daily=0)
            await message.answer(t("admin_cooldowns_reset", id=player_id))
        elif action == "inspect":
            await message.answer(await inspect_report(player_id))
        elif action == "clear":
            await clear_player(player_id)
            await message.answer(t("profile_cleared", id=player_id))

@dp.message_handler(commands=["admin"], state="*")
async def cmd_admin(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer(t("access_denied"))
        return
    await state.finish()
    await message.answer(t("admin_panel"), reply_markup=admin_kb())

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("admin:"), state="*")
async def admin_common(callback: types.CallbackQuery, state: FSMContext):
    # Checked on every press: in a group, anyone can tap an admin's buttons.
    if not is_admin(callback.from_user.id):
        await callback.answer(t("access_denied"), show_alert=True)
        return
    if callback.data == "admin:cancel":
        await state.finish()
        await callback.message.edit_text(t("cancelled"))
    elif callback.data == "admin:stats":
        stats = await economy_stats()
        await callback.message.answer(t("admin_stats", **{k: f"{v:,}" for k, v in stats.items()}))
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("admin_single:"), state="*")
async def admin_single_button(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(t("access_denied"), show_alert=True)
        return
    _, step, *args = callback.data.split(":")
    message = callback.message
    if step == "start" and args[0] in SINGLE_ACTIONS:
        await state.finish()
        await AdminSingle.player.set()
        await state.update_data(action=args[0])
        await message.answer(
            f"{t(SINGLE_ACTIONS[args[0]])}\n{t('send_player')}", reply_markup=admin_cancel_kb()
        )
        await callback.answer()
        return

    # Later steps only count while their own flow is still open.
    current = await state.get_state()
    player_id = (await state.get_data()).get("player_id")
    if step in ("rarity", "pick") and current == AdminSingle.card.state:
        if step == "rarity":
            indexes = [i for i, card in enumerate(ALL_CARDS) if card[2] == args[0]]
            await message.answer(t("admin_pick_card"), reply_markup=card_list_kb(indexes))
        else:
            await state.finish()
            await message.answer(await grant_card(player_id, ALL_CARDS[int(args[0])]))
    elif step == "ban" and current == AdminSingle.ban.state and player_id == int(args[0]):
        await state.finish()
        banned = int(args[1])
        await update_user(player_id, is_banned=banned)
        await message.edit_text(t("admin_banned" if banned else "admin_unbanned", id=player_id))
    else:
        await callback.answer(t("admin_outdated"), show_alert=True)
        return
    await callback.answer()

@dp.message_handler(state=AdminSingle.all_states)
async def admin_single_input(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.finish()
        return
    current = await state.get_state()
    data = await state.get_data()
    player_id = data.get("player_id")

    if current == AdminSingle.player.state:
        players = await find_users(message.text or "")
        if len(players) != 1:
            key = "several_players" if players else "player_not_found"
            await message.answer(t(key), reply_markup=admin_cancel_kb())
            return
        await player_chosen(message, state, data["action"], players[0]["user_id"])
    elif current == AdminSingle.amount.state:
        amount = parse_number(message.text, -ADMIN_MAX_COINS, ADMIN_MAX_COINS)
        if not amount:
            await message.answer(t("admin_bad_number"), reply_markup=admin_cancel_kb())
            return
        await state.finish()
        balance = await admin_change_coins(player_id, amount)
        await message.answer(t("admin_coins_done", id=player_id, amount=f"{amount:+,}", coins=f"{balance:,}"))
    elif current == AdminSingle.card.state:
        query = (message.text or "").strip().lower()
        indexes = [i for i, card in enumerate(ALL_CARDS) if query and query in card[0].lower()]
        if not indexes:
            await message.answer(t("admin_no_card"), reply_markup=rarity_kb())
            return
        await message.answer(t("admin_pick_card"), reply_markup=card_list_kb(indexes[:20]))
    elif current == AdminSingle.quantity.state:
        quantity = parse_number(message.text, 1, ADMIN_MAX_CHESTS)
        if quantity is None:
            await message.answer(t("admin_bad_number"), reply_markup=admin_cancel_kb())
            return
        await state.finish()
        names = []
        for _ in range(quantity * CHEST_CARDS):
            card = get_random_card()
            await add_card(player_id, *card)
            names.append(f"{RARITIES[card[2]]['emoji']} {card[0]}")
        await message.answer(t("admin_chests_done", id=player_id, count=quantity, cards="\n".join(names)))
    elif current == AdminSingle.days.state:
        days = parse_number(message.text, 0, ADMIN_MAX_DAYS)
        if days is None:
            await message.answer(t("admin_bad_number"), reply_markup=admin_cancel_kb())
            return
        await state.finish()
        if days:
            await extend_premium(player_id, days)
        else:
            await update_user(player_id, is_premium=0, premium_until=None, premium=0)
        status = premium_status(await check_premium(player_id))
        await message.answer(t("admin_premium_done", id=player_id, status=status))
    else:  # AdminSingle.ban waits for a button
        await message.answer(t("admin_use_buttons"), reply_markup=admin_cancel_kb())

def reward_label(kind: str, value: int) -> str:
    return t(f"mass_{kind}_label", value=f"{value:,}")

async def ask_mass_confirmation(message: types.Message, state: FSMContext, kind: str, value: int):
    # The token ties the button to this exact reward, and only works once.
    token = str(random.randrange(10**9))
    await AdminMass.confirm.set()
    await state.set_data({"kind": kind, "value": value, "token": token})
    button = InlineKeyboardButton(t("confirm_btn"), callback_data=f"admin_mass:confirm:{token}")
    await message.answer(
        t("mass_confirm", reward=reward_label(kind, value), count=f"{await count_eligible():,}"),
        reply_markup=admin_cancel_kb(button)
    )

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("admin_mass:"), state="*")
async def admin_mass_button(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(t("access_denied"), show_alert=True)
        return
    _, step, *args = callback.data.split(":")
    message = callback.message
    if step == "menu":
        await state.finish()
        buttons = [
            InlineKeyboardButton(t(key), callback_data=f"admin_mass:type:{kind}")
            for kind, key in MASS_REWARDS.items()
        ]
        await message.answer(t("mass_choose"), reply_markup=admin_cancel_kb(*buttons))
    elif step == "type" and args[0] in MASS_REWARDS:
        await state.finish()
        kind = args[0]
        if kind == "cooldown":
            await ask_mass_confirmation(message, state, kind, 0)
        else:
            await AdminMass.value.set()
            await state.set_data({"kind": kind})
            await message.answer(t(f"mass_ask_{kind}", max=ADMIN_MAX_CHESTS), reply_markup=admin_cancel_kb())
    elif step == "confirm":
        data = await state.get_data()
        if await state.get_state() != AdminMass.confirm.state or data.get("token") != args[0]:
            await callback.answer(t("admin_outdated"), show_alert=True)
            return
        await state.finish()  # before the update, so a second tap finds nothing to do
        count = await mass_reward(data["kind"], data["value"])
        await message.edit_text(
            t("mass_done", reward=reward_label(data["kind"], data["value"]), count=f"{count:,}")
        )
    await callback.answer()

@dp.message_handler(state=AdminMass.all_states)
async def admin_mass_input(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.finish()
        return
    if await state.get_state() != AdminMass.value.state:
        await message.answer(t("admin_use_buttons"), reply_markup=admin_cancel_kb())
        return
    kind = (await state.get_data())["kind"]
    limit = {"coins": ADMIN_MAX_COINS, "chest": ADMIN_MAX_CHESTS, "premium": ADMIN_MAX_DAYS}[kind]
    value = parse_number(message.text, 1, limit)
    if value is None:
        await message.answer(t("admin_bad_number"), reply_markup=admin_cancel_kb())
        return
    await ask_mass_confirmation(message, state, kind, value)

# ---------- TIME ZONE & DAILY SHOP ----------
class TimezoneStates(StatesGroup):
    waiting_zone = State()

def zone_label(zone: Optional[str]) -> str:
    name = zone or "UTC"
    # Fixed offsets and plain UTC already say what their offset is.
    return name if name.startswith("UTC") else f"{name} ({timezones.utc_offset(name)})"

def timezone_kb():
    kb = InlineKeyboardMarkup(row_width=2)
    buttons = []
    for zone, en, ru in timezones.POPULAR:
        city = ru if current_lang.get() == "ru" else en
        label = city if zone == "UTC" else f"{city} ({timezones.utc_offset(zone)})"
        buttons.append(InlineKeyboardButton(label, callback_data=f"tz:{zone}"))
    kb.add(*buttons)
    kb.add(InlineKeyboardButton(t("cancel_btn"), callback_data="tzcancel"))
    return kb

async def ask_timezone(message: types.Message, user_id: int, open_shop: bool):
    state = dp.current_state(chat=message.chat.id, user=user_id)
    await state.set_state(TimezoneStates.waiting_zone.state)
    await state.set_data({"open_shop": open_shop})
    await message.answer(t("timezone_ask"), reply_markup=timezone_kb())

async def save_timezone(message: types.Message, user: types.User, zone: str, state: FSMContext):
    await create_user(user.id, user.username, user.full_name)
    await update_user(user.id, timezone=zone)
    open_shop = (await state.get_data()).get("open_shop")
    await state.finish()
    await message.answer(t("timezone_saved", zone=zone_label(zone)))
    if open_shop:
        await show_daily_shop(message, user)

async def daily_shop_view(user_id: int):
    cards, shop_date, left = await get_daily_shop(user_id)
    user = await get_user(user_id)
    text = t("daily_shop", left=format_hms(left), zone=zone_label(user["timezone"]), coins=user["coins"])
    kb = InlineKeyboardMarkup(row_width=1)
    for slot, card in enumerate(cards):
        number, price = slot + 1, f"{card['price']:,}"
        status = t("sold") if card["sold"] else f"{price}🪙"
        text += t(
            "daily_line", number=number, emoji=RARITIES[card["rarity"]]["emoji"], name=card["name"],
            universe=card["universe"], rarity=rarity_name(card["rarity"]), power=card["power"], status=status
        )
        label = f"#{number} {t('sold')}" if card["sold"] else t("daily_buy_btn", number=number, price=price)
        kb.add(InlineKeyboardButton(label, callback_data=f"daily:{user_id}:{shop_date}:{slot}"))
    kb.add(InlineKeyboardButton(t("daily_refresh_btn"), callback_data=f"dailyref:{user_id}"))
    return text, kb

async def show_daily_shop(message: types.Message, user: types.User):
    await create_user(user.id, user.username, user.full_name)
    if not (await get_user(user.id))["timezone"]:
        await ask_timezone(message, user.id, open_shop=True)
        return
    text, kb = await daily_shop_view(user.id)
    await message.answer(text, reply_markup=kb)

async def redraw_daily_shop(callback: types.CallbackQuery):
    text, kb = await daily_shop_view(callback.from_user.id)
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except MessageNotModified:
        pass

@dp.message_handler(commands=["dailyshop"])
async def cmd_daily_shop(message: types.Message):
    await show_daily_shop(message, message.from_user)

@dp.callback_query_handler(lambda c: c.data == "dailyopen", state="*")
async def open_daily_shop(callback: types.CallbackQuery):
    await show_daily_shop(callback.message, callback.from_user)
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data and c.data.startswith(("daily:", "dailyref:")))
async def daily_shop_action(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    if int(parts[1]) != callback.from_user.id:
        await callback.answer(t("not_your_shop"), show_alert=True)
        return
    if parts[0] == "dailyref":
        await redraw_daily_shop(callback)
        await callback.answer()
        return
    result = await buy_daily_card(callback.from_user.id, parts[2], int(parts[3]))
    key = {
        "ok": "purchase_ok", "expired": "daily_expired", "sold": "sold",
        "poor": "not_enough_coins_alert", "owned": "secret_owned",
    }[result]
    if result in ("ok", "expired", "sold"):
        await redraw_daily_shop(callback)
    await callback.answer(t(key), show_alert=result != "ok")

@dp.callback_query_handler(lambda c: c.data == "tzmenu", state="*")
async def timezone_menu(callback: types.CallbackQuery):
    await ask_timezone(callback.message, callback.from_user.id, open_shop=False)
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data == "tzcancel", state="*")
async def timezone_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.finish()
    await callback.message.edit_text(t("cancelled"))
    await callback.answer()

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("tz:"), state="*")
async def timezone_button(callback: types.CallbackQuery, state: FSMContext):
    zone = timezones.parse_zone(callback.data[3:])
    if zone:
        await save_timezone(callback.message, callback.from_user, zone, state)
    await callback.answer()

@dp.message_handler(state=TimezoneStates.waiting_zone)
async def timezone_typed(message: types.Message, state: FSMContext):
    zone = timezones.parse_zone(message.text or "")
    if not zone:
        await message.answer(t("timezone_unknown"), reply_markup=timezone_kb())
        return
    await save_timezone(message, message.from_user, zone, state)

# ---------- OLD KEYBOARD ----------
# Chats keep the old bottom keyboard until a message removes it.
OLD_BUTTONS = {
    "🎴 random": cmd_random, "🎁 bonus": cmd_bonus, "📦 chest": cmd_chest,
    "👤 profile": cmd_profile, "🏆 top": cmd_top, "🛒 shop": cmd_shop,
    "🎲 dice": cmd_dice, "📜 quests": cmd_quests, "💎 premium": cmd_premium,
    "💍 marriage": cmd_marriage, "🏪 market": cmd_market, "⚙️ settings": cmd_settings,
}

@dp.message_handler(lambda m: m.text and m.text.lower() in OLD_BUTTONS)
async def old_button(message: types.Message):
    await message.answer(t("keyboard_removed"))
    await OLD_BUTTONS[message.text.lower()](message)

# ====================== START ======================
async def setup_command_menu():
    try:
        await bot.set_my_commands(bot_commands("en"))
        await bot.set_my_commands(bot_commands("ru"), language_code="ru")
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    except TelegramAPIError:
        logging.exception("Could not set up the command menu")

async def refresh_chat_commands():
    """Per-chat menus override the default one, so new commands must be pushed to them."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id, language FROM users WHERE language IS NOT NULL") as cur:
            players = await cur.fetchall()
    for user_id, lang in players:
        try:
            await bot.set_my_commands(bot_commands(lang), scope=BotCommandScopeChat(user_id))
        except TelegramAPIError:
            logging.warning("Could not refresh the command menu for chat %s", user_id)
        await asyncio.sleep(0.1)

async def on_startup(dp):
    await init_db()
    await setup_command_menu()
    asyncio.create_task(refresh_chat_commands())
    print("Bot is running...")

if __name__ == "__main__":
    executor.start_polling(dp, on_startup=on_startup, skip_updates=True)
