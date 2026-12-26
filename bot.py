import asyncio
import logging
import os
import random
import time
from typing import Optional, List, Dict

import aiosqlite
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery,
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)

load_dotenv()

# ====================== CONFIG ======================
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN not found in .env")

ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]

START_COINS = 500
DAILY_BONUS = 150
CHEST_COST = 300
DUEL_MIN_BET = 50
LOTTERY_TICKET = 100
ROB_COOLDOWN = 3600

RARITIES = {
    "common": {"chance": 55, "emoji": "⚪", "price": 50},
    "rare": {"chance": 25, "emoji": "🔵", "price": 150},
    "epic": {"chance": 12, "emoji": "🟣", "price": 400},
    "legendary": {"chance": 6, "emoji": "🟡", "price": 1200},
    "mythic": {"chance": 2, "emoji": "🔴", "price": 5000},
}

DB_PATH = "cardbot.db"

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
                last_chest INTEGER DEFAULT 0,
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

async def transfer_card(card_id: int, new_owner_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE cards SET owner_id = ? WHERE id = ?", (new_owner_id, card_id))
        await db.commit()

async def get_top_players(limit: int = 10) -> List[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT user_id, nickname, coins, wins FROM users ORDER BY coins DESC LIMIT ?", (limit,)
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

async def get_market_listings(limit: int = 20) -> List[Dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT m.id as market_id, m.price, m.seller_id,
                   c.id as card_id, c.name, c.universe, c.rarity, c.power
            FROM market m
            JOIN cards c ON m.card_id = c.id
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

async def get_user_count() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cur:
            return (await cur.fetchone())[0]

async def get_cards_count() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM cards") as cur:
            return (await cur.fetchone())[0]

# ====================== CARDS ======================
CARD_POOL = [
    ("Paimon", "Genshin Impact", "mythic", 9500),
    ("Paimon (Hungry)", "Genshin Impact", "legendary", 7800),
    ("Zhongli", "Genshin Impact", "mythic", 9700),
    ("Raiden", "Genshin Impact", "mythic", 9600),
    ("Hu Tao", "Genshin Impact", "legendary", 8400),
    ("Ganyu", "Genshin Impact", "legendary", 8200),
    ("Keqing", "Genshin Impact", "epic", 6500),
    ("Diluc", "Genshin Impact", "epic", 6300),
    ("Venti", "Genshin Impact", "legendary", 8100),
    ("Xiao", "Genshin Impact", "legendary", 8300),
    ("Naruto", "Naruto", "legendary", 8200),
    ("Sasuke", "Naruto", "epic", 6100),
    ("Itachi", "Naruto", "epic", 6500),
    ("Madara", "Naruto", "mythic", 9800),
    ("Kakashi", "Naruto", "epic", 5900),
    ("Hinata", "Naruto", "rare", 3000),
    ("Sakura", "Naruto", "common", 1100),
    ("Jiraiya", "Naruto", "legendary", 7900),
    ("Obito", "Naruto", "legendary", 8000),
    ("Goku", "Dragon Ball", "mythic", 9800),
    ("Vegeta", "Dragon Ball", "legendary", 8000),
    ("Gohan", "Dragon Ball", "epic", 6200),
    ("Frieza", "Dragon Ball", "legendary", 8500),
    ("Cell", "Dragon Ball", "epic", 6400),
    ("Buu", "Dragon Ball", "legendary", 8700),
    ("Luffy", "One Piece", "legendary", 7900),
    ("Zoro", "One Piece", "epic", 5800),
    ("Sanji", "One Piece", "epic", 5600),
    ("Shanks", "One Piece", "mythic", 9400),
    ("Akainu", "One Piece", "legendary", 8600),
    ("Chopper", "One Piece", "rare", 2800),
    ("Nami", "One Piece", "rare", 3100),
    ("Eren", "Attack on Titan", "legendary", 7700),
    ("Mikasa", "Attack on Titan", "epic", 6000),
    ("Levi", "Attack on Titan", "legendary", 8500),
    ("Armin", "Attack on Titan", "epic", 5500),
    ("Erwin", "Attack on Titan", "epic", 5800),
    ("Tanjiro", "Demon Slayer", "epic", 5600),
    ("Nezuko", "Demon Slayer", "rare", 3200),
    ("Zenitsu", "Demon Slayer", "rare", 2900),
    ("Inosuke", "Demon Slayer", "rare", 3000),
    ("Giyu", "Demon Slayer", "epic", 6100),
    ("Rengoku", "Demon Slayer", "legendary", 7800),
    ("Ainz", "Overlord", "mythic", 9200),
    ("Albedo", "Overlord", "legendary", 8100),
    ("Shalltear", "Overlord", "epic", 6000),
    ("Kirito", "SAO", "epic", 5900),
    ("Asuna", "SAO", "rare", 3100),
    ("Edward", "Fullmetal Alchemist", "legendary", 7600),
    ("Alucard", "Hellsing", "mythic", 9400),
    ("Saber", "Fate", "legendary", 8300),
    ("Rin", "Fate", "epic", 5700),
    ("Gilgamesh", "Fate", "mythic", 9600),
    ("Rem", "Re:Zero", "epic", 6200),
    ("Emilia", "Re:Zero", "rare", 3400),
    ("Ram", "Re:Zero", "rare", 3300),
    ("Megumin", "Konosuba", "rare", 2900),
    ("Aqua", "Konosuba", "common", 1200),
    ("Kazuma", "Konosuba", "rare", 2700),
    ("Zero Two", "Darling in the Franxx", "epic", 6100),
    ("Ichigo", "Bleach", "legendary", 8000),
    ("Aizen", "Bleach", "mythic", 9300),
    ("Light", "Death Note", "legendary", 7500),
    ("L", "Death Note", "epic", 6400),
    ("Megumi", "Jujutsu Kaisen", "epic", 5800),
    ("Gojo", "Jujutsu Kaisen", "mythic", 9900),
    ("Sukuna", "Jujutsu Kaisen", "mythic", 9850),
    ("Yuji", "Jujutsu Kaisen", "epic", 5700),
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
    if force_rarity:
        pool = [c for c in CARD_POOL if c[2] == force_rarity]
        if not pool:
            pool = CARD_POOL
    else:
        rarity = roll_rarity()
        pool = [c for c in CARD_POOL if c[2] == rarity] or CARD_POOL
    return random.choice(pool)

# ====================== KEYBOARDS ======================
def main_menu():
    kb = [
        [KeyboardButton(text="🎴 Random"), KeyboardButton(text="🎁 Bonus"), KeyboardButton(text="📦 Chest")],
        [KeyboardButton(text="👤 Profile"), KeyboardButton(text="🏆 Top"), KeyboardButton(text="🛒 Shop")],
        [KeyboardButton(text="🎲 Dice"), KeyboardButton(text="📜 Quests"), KeyboardButton(text="💎 Premium")],
        [KeyboardButton(text="💍 Marriage"), KeyboardButton(text="🏪 Market"), KeyboardButton(text="⚙️ Settings")],
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def shop_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎴 Common — 200🪙", callback_data="buy_common")],
        [InlineKeyboardButton(text="🔵 Rare — 500🪙", callback_data="buy_rare")],
        [InlineKeyboardButton(text="🟣 Epic — 1200🪙", callback_data="buy_epic")],
        [InlineKeyboardButton(text="📦 Chest x3 — 800🪙", callback_data="buy_chest3")],
    ])

def market_main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 View Listings", callback_data="market_list")],
        [InlineKeyboardButton(text="💰 Sell Card", callback_data="market_sell")],
        [InlineKeyboardButton(text="📦 My Listings", callback_data="market_my")],
    ])

def market_list_kb(listings: list):
    buttons = []
    for item in listings[:10]:
        buttons.append([
            InlineKeyboardButton(
                text=f"{item['name']} ({item['rarity']}) — {item['price']}🪙",
                callback_data=f"market_view:{item['market_id']}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="🔄 Refresh", callback_data="market_list")])
    buttons.append([InlineKeyboardButton(text="◀️ Back", callback_data="market_back")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def market_item_kb(market_id: int, is_owner: bool = False):
    buttons = []
    if is_owner:
        buttons.append([InlineKeyboardButton(text="❌ Remove Listing", callback_data=f"market_remove:{market_id}")])
    else:
        buttons.append([InlineKeyboardButton(text="🛒 Buy", callback_data=f"market_buy:{market_id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Back to List", callback_data="market_list")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def confirm_duel(bet: int, challenger_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Accept", callback_data=f"duel_accept:{challenger_id}:{bet}"),
            InlineKeyboardButton(text="❌ Decline", callback_data=f"duel_decline:{challenger_id}"),
        ]
    ])

# ====================== ROUTER & HANDLERS ======================
router = Router()

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

# ---------- START ----------
@router.message(CommandStart())
async def cmd_start(message: Message):
    user = message.from_user
    await create_user(user.id, user.username, user.full_name)
    text = (
        f"👋 Hello, <b>{user.full_name}</b>!\n\n"
        "🎴 <b>Anime Universe Card Bot</b>\n"
        "Collect cards, compete, trade and fight!\n\n"
        "Main commands:\n"
        "/Random — search for cards\n"
        "/top — top players\n"
        "/profile — your profile\n"
        "/shop — shop\n"
        "/chest — open chest\n"
        "/bonus — daily bonus\n"
        "/market — marketplace\n\n"
        "Type <b>paimon card</b> to get a special card!"
    )
    await message.answer(text, reply_markup=main_menu())

@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "📖 <b>Command List</b>\n\n"
        "🎴 Cards: /Random, /chest, /bonus, /quests\n"
        "👤 Profile: /profile, /name, /settings, /top\n"
        "💰 Economy: /shop, /market, /promo, /premium, /rob, /sell\n"
        "🎲 Games: /diceplay, /duel, /lottery\n"
        "🎉 Fun: /roleplay, /marriage, /quote, /sticker\n"
        "Type «paimon card» for a special card!"
    )

# ---------- CARDS ----------
@router.message(Command("Random", "random", "card"))
@router.message(F.text.lower().in_({"random", "card", "🎴 random"}))
async def cmd_random(message: Message):
    if not await get_user(message.from_user.id):
        await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)

    name, universe, rarity, power = get_random_card()
    card_id = await add_card(message.from_user.id, name, universe, rarity, power)
    emoji = RARITIES[rarity]["emoji"]
    await message.answer(
        f"🎴 You found a card!\n\n"
        f"{emoji} <b>{name}</b>\n"
        f"🌌 Universe: {universe}\n"
        f"⭐ Rarity: {rarity.upper()}\n"
        f"💪 Power: {power}\n"
        f"🆔 ID: #{card_id}"
    )

@router.message(F.text.lower().regexp(r"(card\s*)?paimon|paimon\s*card"))
async def paimon_card(message: Message):
    if not await get_user(message.from_user.id):
        await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)

    if random.random() < 0.3:
        name, universe, rarity, power = "Paimon (Hungry)", "Genshin Impact", "legendary", 7800
    else:
        name, universe, rarity, power = "Paimon", "Genshin Impact", "mythic", 9500

    card_id = await add_card(message.from_user.id, name, universe, rarity, power)
    emoji = RARITIES[rarity]["emoji"]
    await message.answer(
        f"✨ Special card!\n\n"
        f"{emoji} <b>{name}</b>\n"
        f"🌌 Universe: {universe}\n"
        f"⭐ Rarity: {rarity.upper()}\n"
        f"💪 Power: {power}\n"
        f"🆔 ID: #{card_id}\n\n"
        f"«Hey, Traveler! Give me some food!»"
    )

@router.message(Command("chest"))
@router.message(F.text.in_({"📦 Chest", "📦 chest"}))
async def cmd_chest(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)

    if user["coins"] < CHEST_COST:
        await message.answer(f"❌ You need {CHEST_COST} coins. You have {user['coins']}🪙")
        return

    await add_coins(message.from_user.id, -CHEST_COST)
    cards = []
    for _ in range(3):
        name, universe, rarity, power = get_random_card()
        await add_card(message.from_user.id, name, universe, rarity, power)
        emoji = RARITIES[rarity]["emoji"]
        cards.append(f"{emoji} <b>{name}</b> ({rarity}) — power {power}")

    await message.answer("📦 <b>Chest opened!</b>\n\n" + "\n".join(cards))

@router.message(Command("bonus"))
@router.message(F.text.in_({"🎁 Bonus", "🎁 bonus"}))
async def cmd_bonus(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)

    now = int(time.time())
    if now - user["last_daily"] < 86400:
        left = 86400 - (now - user["last_daily"])
        h, m = divmod(left // 60, 60)
        await message.answer(f"⏳ Bonus already claimed. Next one in {h}h {m}m")
        return

    await update_user(message.from_user.id, last_daily=now)
    await add_coins(message.from_user.id, DAILY_BONUS)

    name, universe, rarity, power = get_random_card()
    await add_card(message.from_user.id, name, universe, rarity, power)
    emoji = RARITIES[rarity]["emoji"]

    await message.answer(
        f"🎁 Daily bonus!\n+{DAILY_BONUS}🪙\n"
        f"{emoji} Card: <b>{name}</b> ({rarity})"
    )

@router.message(Command("quests"))
@router.message(F.text.in_({"📜 Quests", "📜 quests"}))
async def cmd_quests(message: Message):
    await message.answer(
        "📜 <b>Daily Quests</b>\n\n"
        "1. Open 1 chest → +200🪙\n"
        "2. Get 3 cards via /Random → +250🪙\n"
        "3. Play dice 2 times → +150🪙\n\n"
        "Complete actions — rewards are given automatically."
    )

# ---------- PROFILE ----------
@router.message(Command("profile", "me"))
@router.message(F.text.in_({"👤 Profile", "👤 profile"}))
async def cmd_profile(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
        user = await get_user(message.from_user.id)

    cards = await get_user_cards(message.from_user.id)
    total_power = sum(c["power"] for c in cards)
    premium = "✅" if user["premium"] and user["premium_until"] > time.time() else "❌"

    text = (
        f"👤 <b>Profile</b>\n\n"
        f"🏷 Nickname: <b>{user['nickname']}</b>\n"
        f"💰 Coins: <b>{user['coins']}</b>🪙\n"
        f"🎴 Cards: <b>{len(cards)}</b>\n"
        f"💪 Total Power: <b>{total_power}</b>\n"
        f"🏆 Wins: {user['wins']} | Losses: {user['losses']}\n"
        f"💎 Premium: {premium}\n"
    )
    if cards:
        text += "\n<b>Top-5 cards:</b>\n"
        for c in cards[:5]:
            emoji = RARITIES.get(c["rarity"], {}).get("emoji", "⚪")
            text += f"{emoji} {c['name']} ({c['rarity']}) — {c['power']}\n"

    await message.answer(text)

@router.message(Command("name"))
async def cmd_name(message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: /name NewNickname")
        return
    new_name = args[1][:32]
    await update_user(message.from_user.id, nickname=new_name)
    await message.answer(f"✅ Nickname changed to: <b>{new_name}</b>")

@router.message(Command("settings"))
@router.message(F.text.in_({"⚙️ Settings", "⚙️ settings"}))
async def cmd_settings(message: Message):
    await message.answer(
        "⚙️ <b>Settings</b>\n\n"
        "/name [nickname] — change nickname\n"
        "/profile — view profile"
    )

@router.message(Command("top"))
@router.message(F.text.in_({"🏆 Top", "🏆 top"}))
async def cmd_top(message: Message):
    top = await get_top_players(10)
    if not top:
        await message.answer("Top is empty.")
        return
    text = "🏆 <b>Top players by coins</b>\n\n"
    medals = ["🥇", "🥈", "🥉"]
    for i, p in enumerate(top, 1):
        medal = medals[i-1] if i <= 3 else f"{i}."
        text += f"{medal} <b>{p['nickname']}</b> — {p['coins']}🪙 (wins: {p['wins']})\n"
    await message.answer(text)

# ---------- ECONOMY & MARKET ----------
@router.message(Command("shop"))
@router.message(F.text.in_({"🛒 Shop", "🛒 shop"}))
async def cmd_shop(message: Message):
    await message.answer("🛒 <b>Game Shop</b>\nChoose an item:", reply_markup=shop_kb())

@router.callback_query(F.data.startswith("buy_"))
async def shop_buy(callback: CallbackQuery):
    user = await get_user(callback.from_user.id)
    if not user:
        await create_user(callback.from_user.id, callback.from_user.username)
        user = await get_user(callback.from_user.id)

    prices = {"buy_common": 200, "buy_rare": 500, "buy_epic": 1200, "buy_chest3": 800}
    rarity_map = {"buy_common": "common", "buy_rare": "rare", "buy_epic": "epic"}
    action = callback.data
    price = prices.get(action)
    if not price:
        await callback.answer("Unknown item")
        return
    if user["coins"] < price:
        await callback.answer("Not enough coins!", show_alert=True)
        return

    await add_coins(callback.from_user.id, -price)

    if action == "buy_chest3":
        cards_text = []
        for _ in range(3):
            name, universe, rarity, power = get_random_card()
            await add_card(callback.from_user.id, name, universe, rarity, power)
            emoji = RARITIES[rarity]["emoji"]
            cards_text.append(f"{emoji} {name} ({rarity})")
        await callback.message.answer("📦 Purchased 3 cards:\n" + "\n".join(cards_text))
    else:
        rarity = rarity_map[action]
        name, universe, _, power = get_random_card(force_rarity=rarity)
        await add_card(callback.from_user.id, name, universe, rarity, power)
        emoji = RARITIES[rarity]["emoji"]
        await callback.message.answer(f"✅ Purchased: {emoji} <b>{name}</b> ({rarity}) — power {power}")
    await callback.answer()

@router.message(Command("promo"))
async def cmd_promo(message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: /promo CODE")
        return
    promo = await use_promo(args[1].strip())
    if not promo:
        await message.answer("❌ Invalid promo code or no uses left.")
        return
    await add_coins(message.from_user.id, promo["coins"])
    text = f"✅ Promo activated! +{promo['coins']}🪙"
    if promo["premium_days"] > 0:
        until = int(time.time()) + promo["premium_days"] * 86400
        await update_user(message.from_user.id, premium=1, premium_until=until)
        text += f"\n💎 Premium for {promo['premium_days']} days!"
    await message.answer(text)

@router.message(Command("premium"))
@router.message(F.text.in_({"💎 Premium", "💎 premium"}))
async def cmd_premium(message: Message):
    await message.answer(
        "💎 <b>Premium</b>\n\n"
        "• +50% rewards\n"
        "• Unique cards\n"
        "• Reduced cooldowns\n\n"
        "Buy via /promo or from admin."
    )

@router.message(Command("rob"))
async def cmd_rob(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)

    now = int(time.time())
    if now - user["last_rob"] < ROB_COOLDOWN:
        left = ROB_COOLDOWN - (now - user["last_rob"])
        await message.answer(f"⏳ You can rob once per hour. {left // 60} min left.")
        return

    top = await get_top_players(20)
    victims = [p for p in top if p["user_id"] != message.from_user.id and p["coins"] > 100]
    if not victims:
        await message.answer("No one to rob...")
        return

    victim = random.choice(victims)
    stolen = random.randint(30, min(200, victim["coins"] // 10))
    await add_coins(message.from_user.id, stolen)
    await add_coins(victim["user_id"], -stolen)
    await update_user(message.from_user.id, last_rob=now)
    await message.answer(f"🔫 You robbed <b>{victim['nickname']}</b> and took <b>{stolen}</b>🪙!")

@router.message(Command("market"))
@router.message(F.text.in_({"🏪 Market", "🏪 market"}))
async def cmd_market(message: Message):
    await message.answer(
        "🏪 <b>Marketplace</b>\n\nPlayers sell and buy cards here.",
        reply_markup=market_main_kb()
    )

@router.callback_query(F.data == "market_back")
async def market_back(callback: CallbackQuery):
    await callback.message.edit_text("🏪 <b>Marketplace</b>\n\nChoose an action:", reply_markup=market_main_kb())
    await callback.answer()

@router.callback_query(F.data == "market_list")
async def market_list(callback: CallbackQuery):
    listings = await get_market_listings(15)
    if not listings:
        await callback.message.edit_text("🏪 Marketplace is empty.", reply_markup=market_main_kb())
        await callback.answer()
        return
    text = "📋 <b>Current Listings</b>\n\n"
    for item in listings[:10]:
        emoji = RARITIES.get(item["rarity"], {}).get("emoji", "⚪")
        text += f"{emoji} <b>{item['name']}</b> ({item['rarity']}) — <b>{item['price']}</b>🪙\n"
    await callback.message.edit_text(text, reply_markup=market_list_kb(listings))
    await callback.answer()

@router.callback_query(F.data.startswith("market_view:"))
async def market_view(callback: CallbackQuery):
    market_id = int(callback.data.split(":")[1])
    item = await get_market_item(market_id)
    if not item:
        await callback.answer("Listing already sold or removed", show_alert=True)
        return
    emoji = RARITIES.get(item["rarity"], {}).get("emoji", "⚪")
    is_owner = item["seller_id"] == callback.from_user.id
    text = (
        f"{emoji} <b>{item['name']}</b>\n"
        f"🌌 {item['universe']}\n"
        f"⭐ {item['rarity'].upper()}\n"
        f"💪 Power: {item['power']}\n"
        f"💰 Price: <b>{item['price']}</b>🪙\n"
        f"🆔 Card #{item['card_id']}"
    )
    await callback.message.edit_text(text, reply_markup=market_item_kb(market_id, is_owner))
    await callback.answer()

@router.callback_query(F.data.startswith("market_buy:"))
async def market_buy(callback: CallbackQuery):
    market_id = int(callback.data.split(":")[1])
    item = await get_market_item(market_id)
    if not item:
        await callback.answer("Listing no longer available", show_alert=True)
        return
    if item["seller_id"] == callback.from_user.id:
        await callback.answer("You can't buy your own card", show_alert=True)
        return
    buyer = await get_user(callback.from_user.id)
    if not buyer or buyer["coins"] < item["price"]:
        await callback.answer("Not enough coins!", show_alert=True)
        return

    await add_coins(callback.from_user.id, -item["price"])
    await add_coins(item["seller_id"], item["price"])
    await transfer_card(item["card_id"], callback.from_user.id)
    await remove_from_market(market_id)
    await callback.message.edit_text(f"✅ You bought <b>{item['name']}</b> for {item['price']}🪙!")
    await callback.answer("Purchase successful!")

@router.callback_query(F.data.startswith("market_remove:"))
async def market_remove(callback: CallbackQuery):
    market_id = int(callback.data.split(":")[1])
    item = await get_market_item(market_id)
    if not item or item["seller_id"] != callback.from_user.id:
        await callback.answer("This is not your listing", show_alert=True)
        return
    await remove_from_market(market_id)
    await callback.message.edit_text("❌ Listing removed.")
    await callback.answer()

@router.callback_query(F.data == "market_sell")
async def market_sell_start(callback: CallbackQuery):
    cards = await get_user_cards(callback.from_user.id)
    available = [c for c in cards if not await is_card_on_market(c["id"])]
    if not available:
        await callback.answer("You have no free cards to sell", show_alert=True)
        return
    buttons = []
    for c in available[:8]:
        emoji = RARITIES.get(c["rarity"], {}).get("emoji", "⚪")
        buttons.append([InlineKeyboardButton(
            text=f"{emoji} {c['name']} (#{c['id']})",
            callback_data=f"market_sellcard:{c['id']}"
        )])
    buttons.append([InlineKeyboardButton(text="◀️ Back", callback_data="market_back")])
    await callback.message.edit_text(
        "Choose a card to sell:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("market_sellcard:"))
async def market_sellcard(callback: CallbackQuery):
    card_id = int(callback.data.split(":")[1])
    card = await get_card(card_id)
    if not card or card["owner_id"] != callback.from_user.id:
        await callback.answer("Card not found", show_alert=True)
        return
    if await is_card_on_market(card_id):
        await callback.answer("Already on market", show_alert=True)
        return
    await callback.message.edit_text(
        f"You selected <b>{card['name']}</b> (#{card_id})\n\n"
        f"Send the price with command:\n<code>/sell {card_id} price</code>\n\n"
        f"Example: <code>/sell {card_id} 500</code>"
    )
    await callback.answer()

@router.message(Command("sell"))
async def cmd_sell(message: Message):
    args = message.text.split()
    if len(args) < 3:
        await message.answer("Usage: /sell <card_id> <price>\nExample: /sell 15 500")
        return
    try:
        card_id = int(args[1])
        price = int(args[2])
    except ValueError:
        await message.answer("ID and price must be numbers")
        return
    if price < 50:
        await message.answer("Minimum price is 50🪙")
        return
    card = await get_card(card_id)
    if not card or card["owner_id"] != message.from_user.id:
        await message.answer("This is not your card")
        return
    if await is_card_on_market(card_id):
        await message.answer("This card is already on the market")
        return
    market_id = await add_to_market(message.from_user.id, card_id, price)
    emoji = RARITIES.get(card["rarity"], {}).get("emoji", "⚪")
    await message.answer(
        f"✅ Card listed!\n{emoji} <b>{card['name']}</b> for <b>{price}</b>🪙\nListing #{market_id}"
    )

@router.callback_query(F.data == "market_my")
async def market_my(callback: CallbackQuery):
    listings = await get_market_listings(50)
    my = [l for l in listings if l["seller_id"] == callback.from_user.id]
    if not my:
        await callback.answer("You have no active listings", show_alert=True)
        return
    text = "📦 <b>Your Listings</b>\n\n"
    buttons = []
    for item in my:
        emoji = RARITIES.get(item["rarity"], {}).get("emoji", "⚪")
        text += f"{emoji} {item['name']} — {item['price']}🪙\n"
        buttons.append([InlineKeyboardButton(
            text=f"❌ Remove {item['name']}",
            callback_data=f"market_remove:{item['market_id']}"
        )])
    buttons.append([InlineKeyboardButton(text="◀️ Back", callback_data="market_back")])
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()

# ---------- GAMES ----------
@router.message(Command("diceplay", "dice"))
@router.message(F.text.in_({"🎲 Dice", "🎲 dice"}))
async def cmd_dice(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)
    if user["coins"] < 50:
        await message.answer("You need at least 50🪙")
        return
    bet = 50
    await add_coins(message.from_user.id, -bet)
    player = random.randint(1, 6)
    bot_roll = random.randint(1, 6)
    if player > bot_roll:
        win = bet * 2
        await add_coins(message.from_user.id, win)
        await update_user(message.from_user.id, wins=user["wins"] + 1)
        result = f"🎉 You won! {player} > {bot_roll}\n+{win}🪙"
    elif player < bot_roll:
        await update_user(message.from_user.id, losses=user["losses"] + 1)
        result = f"😢 You lost. {player} < {bot_roll}"
    else:
        await add_coins(message.from_user.id, bet)
        result = f"🤝 Draw! {player} = {bot_roll}"
    await message.answer(f"🎲 Dice\nYou: {player} | Bot: {bot_roll}\n{result}")

@router.message(Command("duel"))
async def cmd_duel(message: Message):
    if message.chat.type == "private":
        await message.answer("Duels only work in groups!")
        return
    args = message.text.split()
    if len(args) < 2:
        await message.answer(f"Usage: /duel [bet]\nMinimum {DUEL_MIN_BET}🪙")
        return
    try:
        bet = int(args[1])
    except ValueError:
        await message.answer("Bet must be a number")
        return
    if bet < DUEL_MIN_BET:
        await message.answer(f"Minimum bet is {DUEL_MIN_BET}🪙")
        return
    user = await get_user(message.from_user.id)
    if not user or user["coins"] < bet:
        await message.answer("Not enough coins")
        return
    await message.answer(
        f"⚔️ <b>{message.from_user.full_name}</b> challenges to a duel!\nBet: <b>{bet}</b>🪙",
        reply_markup=confirm_duel(bet, message.from_user.id)
    )

@router.callback_query(F.data.startswith("duel_accept:"))
async def duel_accept(callback: CallbackQuery):
    _, challenger_id, bet = callback.data.split(":")
    challenger_id, bet = int(challenger_id), int(bet)
    if callback.from_user.id == challenger_id:
        await callback.answer("You can't accept your own challenge!", show_alert=True)
        return
    user1 = await get_user(challenger_id)
    user2 = await get_user(callback.from_user.id)
    if not user1 or not user2 or user1["coins"] < bet or user2["coins"] < bet:
        await callback.answer("Someone doesn't have enough coins", show_alert=True)
        return
    await add_coins(challenger_id, -bet)
    await add_coins(callback.from_user.id, -bet)
    p1, p2 = random.randint(1, 6), random.randint(1, 6)
    if p1 > p2:
        await add_coins(challenger_id, bet * 2)
        winner = f"Winner: ID {challenger_id}"
    elif p2 > p1:
        await add_coins(callback.from_user.id, bet * 2)
        winner = f"Winner: {callback.from_user.full_name}"
    else:
        await add_coins(challenger_id, bet)
        await add_coins(callback.from_user.id, bet)
        winner = "Draw! Bets returned."
    await callback.message.edit_text(f"⚔️ Duel!\nPlayer 1: {p1}\nPlayer 2: {p2}\n\n{winner}")
    await callback.answer()

@router.callback_query(F.data.startswith("duel_decline:"))
async def duel_decline(callback: CallbackQuery):
    await callback.message.edit_text("❌ Duel declined.")
    await callback.answer()

@router.message(Command("lottery"))
async def cmd_lottery(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)
    if user["coins"] < LOTTERY_TICKET:
        await message.answer(f"Ticket costs {LOTTERY_TICKET}🪙")
        return
    await add_coins(message.from_user.id, -LOTTERY_TICKET)
    roll = random.randint(1, 100)
    if roll <= 2:
        prize = 5000
        text = f"🎉 JACKPOT! +{prize}🪙"
    elif roll <= 10:
        prize = 800
        text = f"🎁 Big win! +{prize}🪙"
    elif roll <= 30:
        prize = 250
        text = f"✅ You won! +{prize}🪙"
    else:
        prize = 0
        text = "😔 No luck this time."
    if prize:
        await add_coins(message.from_user.id, prize)
    await message.answer(f"🎟 Lottery\n{text}")

# ---------- FUN ----------
@router.message(Command("roleplay", "rp"))
async def cmd_rp(message: Message):
    actions = ["hugged", "patted on the head", "gave a high-five", "treated to sweets",
               "told a joke", "showed card collection"]
    action = random.choice(actions)
    target = message.reply_to_message.from_user.full_name if message.reply_to_message else "the air"
    await message.answer(f"🎭 {message.from_user.full_name} {action} {target}")

@router.message(Command("marriage"))
@router.message(F.text.in_({"💍 Marriage", "💍 marriage"}))
async def cmd_marriage(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)
    if user["marriage_id"]:
        await message.answer(f"You are already married to ID {user['marriage_id']}. Use /divorce to divorce.")
        return
    if not message.reply_to_message:
        await message.answer("Reply to a person's message: /marriage")
        return
    partner = message.reply_to_message.from_user
    if partner.id == message.from_user.id:
        await message.answer("You can't marry yourself.")
        return
    await update_user(message.from_user.id, marriage_id=partner.id)
    await update_user(partner.id, marriage_id=message.from_user.id)
    await message.answer(f"💍 <b>{message.from_user.full_name}</b> and <b>{partner.full_name}</b> are now married!")

@router.message(Command("divorce"))
async def cmd_divorce(message: Message):
    user = await get_user(message.from_user.id)
    if not user or not user["marriage_id"]:
        await message.answer("You are not married.")
        return
    partner_id = user["marriage_id"]
    await update_user(message.from_user.id, marriage_id=0)
    await update_user(partner_id, marriage_id=0)
    await message.answer("💔 Marriage dissolved.")

@router.message(Command("quote"))
async def cmd_quote(message: Message):
    cards = await get_user_cards(message.from_user.id)
    if not cards:
        await message.answer("You have no cards.")
        return
    card = random.choice(cards)
    quotes = {
        "Paimon": "Hey! Give me some food, Traveler!",
        "Naruto": "I will become Hokage, just watch!",
        "Goku": "Kamehameha!",
        "Luffy": "I'm gonna be the Pirate King!",
        "Levi": "Give your hearts!",
        "Gojo": "Throughout Heaven and Earth, I alone am the honored one.",
    }
    q = quotes.get(card["name"], f"The power of this card is {card['power']}!")
    await message.answer(f"📜 <b>Quote</b>\n\n«{q}»\n\n— {card['name']} ({card['universe']})")

@router.message(Command("sticker"))
async def cmd_sticker(message: Message):
    cards = await get_user_cards(message.from_user.id)
    if not cards:
        await message.answer("You need at least one card.")
        return
    card = random.choice(cards)
    await message.answer(
        f"🖼 Sticker from card <b>{card['name']}</b>\n"
        f"Rarity: {card['rarity']} | Power: {card['power']}"
    )

# ---------- ADMIN ----------
@router.message(Command("givecoins"))
async def admin_givecoins(message: Message):
    if not is_admin(message.from_user.id):
        return
    args = message.text.split()
    if len(args) < 3:
        await message.answer("Usage: /givecoins <user_id> <amount>")
        return
    try:
        target_id = int(args[1])
        amount = int(args[2])
    except ValueError:
        await message.answer("Numbers required")
        return
    if not await get_user(target_id):
        await create_user(target_id)
    await add_coins(target_id, amount)
    await message.answer(f"✅ Gave {amount}🪙 to user {target_id}")

@router.message(Command("givecard"))
async def admin_givecard(message: Message):
    if not is_admin(message.from_user.id):
        return
    args = message.text.split(maxsplit=2)
    if len(args) < 2:
        await message.answer("Usage: /givecard <user_id> [name]")
        return
    try:
        target_id = int(args[1])
    except ValueError:
        await message.answer("user_id must be a number")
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
    await message.answer(f"✅ Gave <b>{name}</b> (#{card_id}) → {target_id}")

@router.message(Command("addpromo"))
async def admin_addpromo(message: Message):
    if not is_admin(message.from_user.id):
        return
    args = message.text.split()
    if len(args) < 4:
        await message.answer("Usage: /addpromo <code> <coins> <uses> [premium_days]")
        return
    code = args[1]
    try:
        coins = int(args[2])
        uses = int(args[3])
        premium_days = int(args[4]) if len(args) > 4 else 0
    except ValueError:
        await message.answer("Numbers required")
        return
    await add_promo(code, coins, uses, premium_days)
    await message.answer(f"✅ Promo <b>{code.upper()}</b> created\nCoins: {coins} | Uses: {uses} | Premium: {premium_days}d")

@router.message(Command("stats"))
async def admin_stats(message: Message):
    if not is_admin(message.from_user.id):
        return
    users = await get_user_count()
    cards = await get_cards_count()
    await message.answer(f"📊 <b>Bot Stats</b>\n\n👥 Users: <b>{users}</b>\n🎴 Cards: <b>{cards}</b>")

# ====================== RUN ======================
async def main():
    logging.basicConfig(level=logging.INFO)
    await init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    print("Bot is running...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
