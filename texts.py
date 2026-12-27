"""English and Russian strings for the bot."""
from contextvars import ContextVar

LANGUAGES = ("en", "ru")

# Language of the user whose update is being handled.
current_lang: ContextVar[str] = ContextVar("current_lang", default="en")

# Shown before a language is known to be wanted, so it is written in both.
CHOOSE_LANGUAGE = "🌐 Choose your language / Выберите язык:"

# (command, English description, Russian description) for the "/" menu.
COMMANDS = [
    ("random", "🎴 Get a random card", "🎴 Получить случайную карту"),
    ("bonus", "🎁 Daily bonus", "🎁 Ежедневный бонус"),
    ("chest", "📦 Open a chest", "📦 Открыть сундук"),
    ("profile", "👤 Your profile", "👤 Ваш профиль"),
    ("top", "🏆 Top players", "🏆 Лучшие игроки"),
    ("shop", "🛒 Shop", "🛒 Магазин"),
    ("dailyshop", "🗓 Daily card shop", "🗓 Ежедневный магазин карт"),
    ("dice", "🎲 Play dice", "🎲 Сыграть в кости"),
    ("quests", "📜 Daily quests", "📜 Ежедневные задания"),
    ("premium", "💎 Premium", "💎 Премиум"),
    ("marriage", "💍 Marriage", "💍 Брак"),
    ("market", "🏪 Card market", "🏪 Рынок карт"),
    ("settings", "⚙️ Settings", "⚙️ Настройки"),
    ("language", "🌐 Change language", "🌐 Сменить язык"),
    ("help", "📖 All commands", "📖 Все команды"),
    ("lottery", "🎟 Lottery", "🎟 Лотерея"),
    ("duel", "⚔️ Duel (in groups)", "⚔️ Дуэль (в группах)"),
    ("rob", "🔫 Rob a player", "🔫 Ограбить игрока"),
    ("sell", "💰 Sell a card", "💰 Продать карту"),
    ("promo", "🎟 Activate a promo code", "🎟 Активировать промокод"),
    ("name", "🏷 Change nickname", "🏷 Сменить никнейм"),
    ("divorce", "💔 Divorce", "💔 Развод"),
    ("rp", "🎭 Roleplay action", "🎭 РП-действие"),
    ("quote", "💬 Quote from your card", "💬 Цитата вашей карты"),
    ("sticker", "🖼 Sticker from your card", "🖼 Стикер из вашей карты"),
    ("start", "👋 Start the bot", "👋 Запустить бота"),
]

# key: (English, Russian)
TEXTS = {
    "rarity_common": ("common", "обычная"),
    "rarity_rare": ("rare", "редкая"),
    "rarity_epic": ("epic", "эпическая"),
    "rarity_legendary": ("legendary", "легендарная"),
    "rarity_mythic": ("mythic", "мифическая"),
    "rarity_secret": ("secret", "секретная"),

    "coins_earned": ("\n🪙 +{coins} Coins", "\n🪙 +{coins} монет"),
    "secret_duplicate": (
        "🌌 You rolled <b>{name}</b> again!\nSECRET cards are at maximum divine power and cannot be "
        "upgraded or stacked.\n🪙 +{coins} Coins instead.",
        "🌌 Снова выпала <b>{name}</b>!\nSECRET-карты обладают максимальной божественной силой: их нельзя "
        "улучшить или накопить.\n🪙 Вместо карты +{coins} монет.",
    ),
    "secret_owned": ("You already own this SECRET card.", "У вас уже есть эта SECRET-карта."),
    "shop_secret": (
        "\n\n🌌 <b>A SECRET card appeared!</b>\n{name} — {price}🪙",
        "\n\n🌌 <b>Появилась SECRET-карта!</b>\n{name} — {price}🪙",
    ),
    "offer_gone": ("This offer is no longer available.", "Это предложение уже недоступно."),
    "secret_bought": ("🌌 <b>{name}</b> is yours!", "🌌 <b>{name}</b> теперь ваша!"),
    "premium_active": ("✅ (until {date} UTC)", "✅ (до {date} UTC)"),
    "premium_buy_btn": ("Buy {days} Days — {price} Coins", "Купить {days} дн. — {price} монет"),
    "premium_bought": (
        "✅ Premium extended by {days} days.\n💎 Premium: {status}",
        "✅ Премиум продлён на {days} дн.\n💎 Премиум: {status}",
    ),
    "premium_outdated": ("This menu is out of date. Send /premium again.", "Меню устарело. Отправьте /premium ещё раз."),

    "keyboard_removed": (
        "⌨️ The buttons moved: use the <b>Menu</b> button or type /",
        "⌨️ Кнопки переехали: нажмите <b>Меню</b> или введите /",
    ),
    "language_set": ("✅ Language: English", "✅ Язык: Русский"),
    "welcome": (
        "👋 Hello, <b>{name}</b>!\n\n"
        "🎴 <b>Anime Universe Card Bot</b>\n"
        "Collect cards, compete, trade and fight!\n\n"
        "Main commands:\n"
        "/random — search for cards\n"
        "/top — top players\n"
        "/profile — your profile\n"
        "/shop — shop\n"
        "/chest — open chest\n"
        "/bonus — daily bonus\n"
        "/market — marketplace\n\n"
        "Type <b>paimon card</b> to get a special card!",
        "👋 Привет, <b>{name}</b>!\n\n"
        "🎴 <b>Карточный бот аниме-вселенных</b>\n"
        "Собирайте карты, соревнуйтесь, торгуйте и сражайтесь!\n\n"
        "Основные команды:\n"
        "/random — найти карту\n"
        "/top — лучшие игроки\n"
        "/profile — ваш профиль\n"
        "/shop — магазин\n"
        "/chest — открыть сундук\n"
        "/bonus — ежедневный бонус\n"
        "/market — рынок\n\n"
        "Напишите <b>paimon card</b>, чтобы получить особую карту!",
    ),
    "help": (
        "📖 <b>Command List</b>\n\n"
        "🎴 Cards: /random, /chest, /bonus, /quests\n"
        "👤 Profile: /profile, /name, /settings, /language, /top\n"
        "💰 Economy: /shop, /dailyshop, /market, /promo, /premium, /rob, /sell\n"
        "🎲 Games: /dice, /duel, /lottery\n"
        "🎉 Fun: /rp, /marriage, /divorce, /quote, /sticker",
        "📖 <b>Список команд</b>\n\n"
        "🎴 Карты: /random, /chest, /bonus, /quests\n"
        "👤 Профиль: /profile, /name, /settings, /language, /top\n"
        "💰 Экономика: /shop, /dailyshop, /market, /promo, /premium, /rob, /sell\n"
        "🎲 Игры: /dice, /duel, /lottery\n"
        "🎉 Развлечения: /rp, /marriage, /divorce, /quote, /sticker",
    ),
    "spin_wait": ("⏳ Next spin in <b>{time}</b>", "⏳ Следующая карта через <b>{time}</b>"),
    "card_found": (
        "🎴 You found a card!\n\n{emoji} <b>{name}</b>\n🌌 Universe: {universe}\n"
        "⭐ Rarity: {rarity}\n💪 Power: {power}\n🆔 ID: #{id}",
        "🎴 Вы нашли карту!\n\n{emoji} <b>{name}</b>\n🌌 Вселенная: {universe}\n"
        "⭐ Редкость: {rarity}\n💪 Сила: {power}\n🆔 ID: #{id}",
    ),
    "card_special": (
        "✨ Special card!\n\n{emoji} <b>{name}</b>\n🌌 Universe: {universe}\n"
        "⭐ Rarity: {rarity}\n💪 Power: {power}\n🆔 ID: #{id}\n\n"
        "«Hey, Traveler! Give me some food!»",
        "✨ Особая карта!\n\n{emoji} <b>{name}</b>\n🌌 Вселенная: {universe}\n"
        "⭐ Редкость: {rarity}\n💪 Сила: {power}\n🆔 ID: #{id}\n\n"
        "«Эй, Путешественник! Покорми меня!»",
    ),
    "need_coins_chest": (
        "❌ You need {cost} coins. You have {coins}🪙",
        "❌ Нужно {cost} монет. У вас {coins}🪙",
    ),
    "chest_line": ("{emoji} <b>{name}</b> ({rarity}) — power {power}", "{emoji} <b>{name}</b> ({rarity}) — сила {power}"),
    "chest_opened": ("📦 <b>Chest opened!</b>\n\n", "📦 <b>Сундук открыт!</b>\n\n"),
    "bonus_wait": (
        "⏳ Bonus already claimed. Next one in {h}h {m}m",
        "⏳ Бонус уже получен. Следующий через {h} ч {m} мин",
    ),
    "bonus": (
        "🎁 Daily bonus!\n+{coins}🪙\n{emoji} Card: <b>{name}</b> ({rarity})",
        "🎁 Ежедневный бонус!\n+{coins}🪙\n{emoji} Карта: <b>{name}</b> ({rarity})",
    ),
    "quests": (
        "📜 <b>Daily Quests</b>\n\n"
        "1. Open 1 chest → +200🪙\n"
        "2. Get 3 cards via /random → +250🪙\n"
        "3. Play dice 2 times → +150🪙",
        "📜 <b>Ежедневные задания</b>\n\n"
        "1. Откройте 1 сундук → +200🪙\n"
        "2. Получите 3 карты через /random → +250🪙\n"
        "3. Сыграйте в кости 2 раза → +150🪙",
    ),
    "profile": (
        "👤 <b>Profile</b>\n\n🏷 Nickname: <b>{nickname}</b>\n💰 Coins: <b>{coins}</b>🪙\n"
        "🎴 Cards: <b>{cards}</b>\n💪 Total Power: <b>{power}</b>\n"
        "🏆 Wins: {wins} | Losses: {losses}\n💎 Premium: {premium}\n",
        "👤 <b>Профиль</b>\n\n🏷 Никнейм: <b>{nickname}</b>\n💰 Монеты: <b>{coins}</b>🪙\n"
        "🎴 Карты: <b>{cards}</b>\n💪 Общая сила: <b>{power}</b>\n"
        "🏆 Побед: {wins} | Поражений: {losses}\n💎 Премиум: {premium}\n",
    ),
    "top_cards": ("\n<b>Top-5 cards:</b>\n", "\n<b>Топ-5 карт:</b>\n"),
    "name_usage": ("Usage: /name NewNickname", "Использование: /name НовыйНик"),
    "name_changed": ("✅ Nickname changed to: <b>{name}</b>", "✅ Никнейм изменён на: <b>{name}</b>"),
    "settings": (
        "⚙️ <b>Settings</b>\n\n/name [nickname] — change nickname\n/profile — view profile\n🕒 Time zone: {zone}\n\n🌐 Language:",
        "⚙️ <b>Настройки</b>\n\n/name [ник] — сменить никнейм\n/profile — открыть профиль\n🕒 Часовой пояс: {zone}\n\n🌐 Язык:",
    ),
    "daily_shop_btn": ("🗓 Daily Card Shop", "🗓 Ежедневный магазин"),
    "timezone_btn": ("🕒 Time zone", "🕒 Часовой пояс"),
    "timezone_ask": (
        "🕒 Choose your time zone, or type your city or UTC offset (for example <code>+3</code>).",
        "🕒 Выберите часовой пояс или напишите город или смещение от UTC (например, <code>+3</code>).",
    ),
    "timezone_unknown": (
        "I don't know that one. Try a city, an offset like <code>+3</code>, or a button.",
        "Не знаю такого. Напишите город, смещение вроде <code>+3</code> или нажмите кнопку.",
    ),
    "timezone_saved": ("✅ Time zone: {zone}", "✅ Часовой пояс: {zone}"),
    "daily_shop": (
        "🗓 <b>Daily Card Shop</b>\n⏳ New cards in <b>{left}</b>\n🕒 {zone}\n💰 Coins: <b>{coins}</b>🪙\n",
        "🗓 <b>Ежедневный магазин карт</b>\n⏳ Новые карты через <b>{left}</b>\n🕒 {zone}\n💰 Монеты: <b>{coins}</b>🪙\n",
    ),
    "daily_line": (
        "\n{number}. {emoji} <b>{name}</b> ({rarity})\n{universe} · power {power} · {status}\n",
        "\n{number}. {emoji} <b>{name}</b> ({rarity})\n{universe} · сила {power} · {status}\n",
    ),
    "sold": ("✅ Sold", "✅ Куплено"),
    "daily_buy_btn": ("Buy #{number} — {price}🪙", "Купить №{number} — {price}🪙"),
    "daily_refresh_btn": ("🔄 Update timer", "🔄 Обновить таймер"),
    "daily_expired": ("The shop has refreshed. Here are today's cards.", "Магазин обновился. Вот сегодняшние карты."),
    "not_your_shop": ("This is another player's shop. Send /dailyshop.", "Это магазин другого игрока. Отправьте /dailyshop."),
    "top_empty": ("Top is empty.", "Топ пока пуст."),
    "top_title": ("🏆 <b>Top players by coins</b>\n\n", "🏆 <b>Лучшие игроки по монетам</b>\n\n"),
    "top_line": (
        "{medal} <b>{nickname}</b> — {coins}🪙 (wins: {wins})\n",
        "{medal} <b>{nickname}</b> — {coins}🪙 (побед: {wins})\n",
    ),
    "shop": ("🛒 <b>Game Shop</b>\nChoose an item:", "🛒 <b>Игровой магазин</b>\nВыберите товар:"),
    "shop_common": ("🎴 Common — 200🪙", "🎴 Обычная — 200🪙"),
    "shop_rare": ("🔵 Rare — 500🪙", "🔵 Редкая — 500🪙"),
    "shop_epic": ("🟣 Epic — 1200🪙", "🟣 Эпическая — 1200🪙"),
    "shop_chest": ("📦 Chest x3 — 800🪙", "📦 Сундук x3 — 800🪙"),
    "unknown_item": ("Unknown item", "Неизвестный товар"),
    "not_enough_coins_alert": ("Not enough coins!", "Недостаточно монет!"),
    "bought_chest": ("📦 Purchased 3 cards:\n", "📦 Куплены 3 карты:\n"),
    "bought_card": (
        "✅ Purchased: {emoji} <b>{name}</b> ({rarity}) — power {power}",
        "✅ Куплено: {emoji} <b>{name}</b> ({rarity}) — сила {power}",
    ),
    "promo_usage": ("Usage: /promo CODE", "Использование: /promo КОД"),
    "promo_invalid": ("❌ Invalid promo code or no uses left.", "❌ Неверный промокод или он закончился."),
    "promo_ok": ("✅ Promo activated! +{coins}🪙", "✅ Промокод активирован! +{coins}🪙"),
    "promo_premium": ("\n💎 Premium for {days} days!", "\n💎 Премиум на {days} дн.!"),
    "premium": (
        "💎 <b>Premium</b>\n\n💰 Balance: <b>{coins}</b>🪙\n💎 Premium: {status}\n\n"
        "Perks:\n• /random every 1.5 hours instead of 3\n• +50% Coins from card drops and /bonus\n"
        "• Better Epic and Legendary drop rates",
        "💎 <b>Премиум</b>\n\n💰 Баланс: <b>{coins}</b>🪙\n💎 Премиум: {status}\n\n"
        "Преимущества:\n• /random каждые 1,5 часа вместо 3\n• +50% монет за карты и /bonus\n"
        "• Выше шанс эпических и легендарных карт",
    ),
    "rob_wait": (
        "⏳ You can rob once per hour. {min} min left.",
        "⏳ Грабить можно раз в час. Осталось {min} мин.",
    ),
    "rob_nobody": ("No one to rob...", "Некого грабить..."),
    "robbed": (
        "🔫 You robbed <b>{name}</b> and took <b>{coins}</b>🪙!",
        "🔫 Вы ограбили <b>{name}</b> и забрали <b>{coins}</b>🪙!",
    ),
    "market": (
        "🏪 <b>Marketplace</b>\n\nPlayers sell and buy cards here.",
        "🏪 <b>Рынок</b>\n\nЗдесь игроки продают и покупают карты.",
    ),
    "market_choose": ("🏪 <b>Marketplace</b>\n\nChoose an action:", "🏪 <b>Рынок</b>\n\nВыберите действие:"),
    "market_view_btn": ("📋 View Listings", "📋 Все лоты"),
    "market_sell_btn": ("💰 Sell Card", "💰 Продать карту"),
    "market_my_btn": ("📦 My Listings", "📦 Мои лоты"),
    "back": ("◀️ Back", "◀️ Назад"),
    "market_empty": ("🏪 Marketplace is empty.", "🏪 На рынке пусто."),
    "listings": ("📋 <b>Current Listings</b>\n\n", "📋 <b>Текущие лоты</b>\n\n"),
    "listing_gone": ("Listing no longer available", "Лот больше недоступен"),
    "listing": (
        "{emoji} <b>{name}</b>\n🌌 {universe}\n⭐ {rarity}\n💪 Power: {power}\n"
        "💰 Price: <b>{price}</b>🪙\n🆔 Card #{id}",
        "{emoji} <b>{name}</b>\n🌌 {universe}\n⭐ {rarity}\n💪 Сила: {power}\n"
        "💰 Цена: <b>{price}</b>🪙\n🆔 Карта #{id}",
    ),
    "remove_listing_btn": ("❌ Remove Listing", "❌ Снять лот"),
    "buy_btn": ("🛒 Buy", "🛒 Купить"),
    "own_card": ("You can't buy your own card", "Нельзя купить свою карту"),
    "bought_listing": ("✅ You bought <b>{name}</b> for {price}🪙!", "✅ Вы купили <b>{name}</b> за {price}🪙!"),
    "purchase_ok": ("Purchase successful!", "Покупка совершена!"),
    "not_your_listing": ("This is not your listing", "Это не ваш лот"),
    "listing_removed": ("❌ Listing removed.", "❌ Лот снят."),
    "no_free_cards": ("You have no free cards to sell", "У вас нет свободных карт для продажи"),
    "choose_sell": ("Choose a card to sell:", "Выберите карту для продажи:"),
    "card_not_found": ("Card not found", "Карта не найдена"),
    "already_listed_alert": ("Already on market", "Уже на рынке"),
    "sell_how": (
        "You selected <b>{name}</b> (#{id})\n\nSend the price with command:\n"
        "<code>/sell {id} price</code>\n\nExample: <code>/sell {id} 500</code>",
        "Вы выбрали <b>{name}</b> (#{id})\n\nОтправьте цену командой:\n"
        "<code>/sell {id} цена</code>\n\nПример: <code>/sell {id} 500</code>",
    ),
    "sell_usage": (
        "Usage: /sell &lt;card_id&gt; &lt;price&gt;\nExample: /sell 15 500",
        "Использование: /sell &lt;id_карты&gt; &lt;цена&gt;\nПример: /sell 15 500",
    ),
    "numbers_only": ("ID and price must be numbers", "ID и цена должны быть числами"),
    "min_price": ("Minimum price is 50🪙", "Минимальная цена — 50🪙"),
    "not_your_card": ("This is not your card", "Это не ваша карта"),
    "already_listed": ("This card is already on the market", "Эта карта уже на рынке"),
    "listed": (
        "✅ Card listed!\n{emoji} <b>{name}</b> for <b>{price}</b>🪙\nListing #{id}",
        "✅ Карта выставлена!\n{emoji} <b>{name}</b> за <b>{price}</b>🪙\nЛот #{id}",
    ),
    "no_listings": ("You have no active listings", "У вас нет активных лотов"),
    "your_listings": ("📦 <b>Your Listings</b>\n\n", "📦 <b>Ваши лоты</b>\n\n"),
    "remove_named_btn": ("❌ Remove {name}", "❌ Снять {name}"),
    "dice_min": ("You need at least 50🪙", "Нужно минимум 50🪙"),
    "dice_won": ("🎉 You won! {p} > {b}\n+{win}🪙", "🎉 Вы выиграли! {p} > {b}\n+{win}🪙"),
    "dice_lost": ("😢 You lost. {p} < {b}", "😢 Вы проиграли. {p} < {b}"),
    "dice_draw": ("🤝 Draw! {p} = {b}", "🤝 Ничья! {p} = {b}"),
    "dice_result": ("🎲 Dice\nYou: {p} | Bot: {b}\n{result}", "🎲 Кости\nВы: {p} | Бот: {b}\n{result}"),
    "duel_groups": ("Duels only work in groups!", "Дуэли работают только в группах!"),
    "duel_usage": ("Usage: /duel [bet]\nMinimum {min}🪙", "Использование: /duel [ставка]\nМинимум {min}🪙"),
    "bet_number": ("Bet must be a number", "Ставка должна быть числом"),
    "min_bet": ("Minimum bet is {min}🪙", "Минимальная ставка — {min}🪙"),
    "not_enough_coins": ("Not enough coins", "Недостаточно монет"),
    "accept_btn": ("✅ Accept", "✅ Принять"),
    "decline_btn": ("❌ Decline", "❌ Отклонить"),
    "duel_challenge": (
        "⚔️ <b>{name}</b> challenges to a duel!\nBet: <b>{bet}</b>🪙",
        "⚔️ <b>{name}</b> вызывает на дуэль!\nСтавка: <b>{bet}</b>🪙",
    ),
    "own_duel": ("You can't accept your own challenge!", "Нельзя принять свой вызов!"),
    "duel_no_coins": ("Someone doesn't have enough coins", "У одного из игроков не хватает монет"),
    "winner_id": ("Winner: ID {id}", "Победитель: ID {id}"),
    "winner": ("Winner: {name}", "Победитель: {name}"),
    "duel_draw": ("Draw! Bets returned.", "Ничья! Ставки возвращены."),
    "duel_result": (
        "⚔️ Duel!\nPlayer 1: {p1}\nPlayer 2: {p2}\n\n{winner}",
        "⚔️ Дуэль!\nИгрок 1: {p1}\nИгрок 2: {p2}\n\n{winner}",
    ),
    "duel_declined": ("❌ Duel declined.", "❌ Дуэль отклонена."),
    "ticket_cost": ("Ticket costs {cost}🪙", "Билет стоит {cost}🪙"),
    "jackpot": ("🎉 JACKPOT! +{prize}🪙", "🎉 ДЖЕКПОТ! +{prize}🪙"),
    "big_win": ("🎁 Big win! +{prize}🪙", "🎁 Крупный выигрыш! +{prize}🪙"),
    "small_win": ("✅ You won! +{prize}🪙", "✅ Вы выиграли! +{prize}🪙"),
    "no_luck": ("😔 No luck this time.", "😔 В этот раз не повезло."),
    "lottery": ("🎟 Lottery\n{text}", "🎟 Лотерея\n{text}"),
    "rp_actions": (
        "hugged|patted on the head|gave a high-five to|treated to sweets|told a joke to",
        "обнимает|гладит по голове|даёт пять|угощает сладостями|рассказывает шутку",
    ),
    "rp": ("🎭 {name} {action} {target}", "🎭 {name} {action}: {target}"),
    "the_air": ("the air", "воздух"),
    "already_married": (
        "You are already married to ID {id}. Use /divorce.",
        "Вы уже в браке с ID {id}. Используйте /divorce.",
    ),
    "marry_reply": (
        "Reply to a person's message with /marriage",
        "Ответьте командой /marriage на сообщение человека",
    ),
    "marry_self": ("You can't marry yourself.", "Нельзя вступить в брак с самим собой."),
    "married": (
        "💍 <b>{a}</b> and <b>{b}</b> are now married!",
        "💍 <b>{a}</b> и <b>{b}</b> теперь в браке!",
    ),
    "not_married": ("You are not married.", "Вы не в браке."),
    "divorced": ("💔 Marriage dissolved.", "💔 Брак расторгнут."),
    "no_cards": ("You have no cards.", "У вас нет карт."),
    "quote": ("📜 <b>Quote</b>\n\n«{quote}»\n\n— {name} ({universe})", "📜 <b>Цитата</b>\n\n«{quote}»\n\n— {name} ({universe})"),
    "quote_Paimon": ("Hey! Give me some food, Traveler!", "Эй! Покорми меня, Путешественник!"),
    "quote_Naruto": ("I will become Hokage, just watch!", "Я стану Хокагэ, вот увидите!"),
    "quote_Goku": ("Kamehameha!", "Камехамеха!"),
    "quote_Luffy": ("I'm gonna be the Pirate King!", "Я стану Королём пиратов!"),
    "quote_Levi": ("Give your hearts!", "Посвятите свои сердца!"),
    "quote_Gojo": (
        "Throughout Heaven and Earth, I alone am the honored one.",
        "На небесах и на земле лишь я один достойный.",
    ),
    "quote_default": ("The power of this card is {power}!", "Сила этой карты — {power}!"),
    "need_card": ("You need at least one card.", "Нужна хотя бы одна карта."),
    "sticker": (
        "🖼 Sticker from card <b>{name}</b>\nRarity: {rarity} | Power: {power}",
        "🖼 Стикер из карты <b>{name}</b>\nРедкость: {rarity} | Сила: {power}",
    ),

    # Admin
    "numbers_required": ("Numbers required", "Нужны числа"),
    "givecoins_usage": (
        "Usage: /givecoins &lt;user_id&gt; &lt;amount&gt;",
        "Использование: /givecoins &lt;user_id&gt; &lt;сумма&gt;",
    ),
    "gave_coins": ("✅ Gave {amount}🪙 to user {id}", "✅ Выдано {amount}🪙 игроку {id}"),
    "givecard_usage": (
        "Usage: /givecard &lt;user_id&gt; [name]",
        "Использование: /givecard &lt;user_id&gt; [имя]",
    ),
    "userid_number": ("user_id must be a number", "user_id должен быть числом"),
    "gave_card": ("✅ Gave <b>{name}</b> (#{card}) → {id}", "✅ Выдана <b>{name}</b> (#{card}) → {id}"),
    "addpromo_usage": (
        "Usage: /addpromo &lt;code&gt; &lt;coins&gt; &lt;uses&gt; [premium_days]",
        "Использование: /addpromo &lt;код&gt; &lt;монеты&gt; &lt;активации&gt; [дни_премиума]",
    ),
    "promo_created": (
        "✅ Promo <b>{code}</b> created\nCoins: {coins} | Uses: {uses} | Premium: {days}d",
        "✅ Промокод <b>{code}</b> создан\nМонеты: {coins} | Активации: {uses} | Премиум: {days} дн.",
    ),
    "admin_clear_btn": ("🧹 Clear player profile", "🧹 Очистить профиль игрока"),
    "admin_stats_btn": ("📊 Bot statistics", "📊 Статистика бота"),
    "cancel_btn": ("❌ Cancel", "❌ Отмена"),
    "access_denied": ("Access denied", "Доступ запрещён"),
    "admin_panel": ("🛠 <b>Admin panel</b>", "🛠 <b>Админ-панель</b>"),
    "send_player": (
        "Send the player's Telegram ID or @username.",
        "Отправьте Telegram ID или @username игрока.",
    ),
    "banned": ("🚫 You are banned from this bot.", "🚫 Вы заблокированы в этом боте."),
    "admin_coins_btn": ("💰 Give/Deduct Coins", "💰 Выдать/списать монеты"),
    "admin_card_btn": ("🃏 Give a card", "🃏 Выдать карту"),
    "admin_chest_btn": ("🎁 Give chests", "🎁 Выдать сундуки"),
    "admin_premium_btn": ("👑 Grant/Revoke Premium", "👑 Выдать/отозвать Премиум"),
    "admin_cooldown_btn": ("⏳ Reset cooldowns", "⏳ Сбросить перезарядки"),
    "admin_ban_btn": ("🔨 Ban/Unban", "🔨 Бан/разбан"),
    "admin_inspect_btn": ("🔍 Inspect profile", "🔍 Профиль игрока"),
    "admin_mass_btn": ("🎉 Give Reward to All", "🎉 Награда всем"),
    "admin_ask_amount": (
        "Balance: {coins}🪙\nSend the amount: positive to add, negative to deduct.",
        "Баланс: {coins}🪙\nОтправьте сумму: положительную — выдать, отрицательную — списать.",
    ),
    "admin_coins_done": ("✅ {id}: {amount}🪙, balance {coins}🪙", "✅ {id}: {amount}🪙, баланс {coins}🪙"),
    "admin_ask_card": (
        "Choose a rarity, or type part of a card name.",
        "Выберите редкость или напишите часть названия карты.",
    ),
    "admin_pick_card": ("Choose the card:", "Выберите карту:"),
    "admin_no_card": ("No card matches. Try again.", "Такой карты нет. Попробуйте ещё."),
    "admin_secret_owned": (
        "❌ {id} already owns {name}. SECRET cards can't be stacked.",
        "❌ У {id} уже есть {name}. SECRET-карты не складываются.",
    ),
    "admin_ask_chests": (
        "How many chests (1–{max})? Each gives 3 random cards.",
        "Сколько сундуков (1–{max})? В каждом 3 случайные карты.",
    ),
    "admin_chests_done": ("✅ {id}: chests opened: {count}\n{cards}", "✅ {id}: открыто сундуков: {count}\n{cards}"),
    "admin_ask_days": (
        "Premium: {status}\nSend the number of days to add, or 0 to revoke.",
        "Премиум: {status}\nСколько дней добавить? 0 — отозвать.",
    ),
    "admin_premium_done": ("✅ {id}: Premium {status}", "✅ {id}: Премиум {status}"),
    "admin_cooldowns_reset": (
        "✅ {id}: /random and /bonus are ready.", "✅ {id}: /random и /bonus снова доступны.",
    ),
    "admin_cannot_ban": ("Admins can't be banned.", "Администратора нельзя заблокировать."),
    "admin_is_banned": ("{id} is banned.", "{id} заблокирован."),
    "admin_not_banned": ("{id} is not banned.", "{id} не заблокирован."),
    "admin_do_ban": ("🔨 Ban", "🔨 Заблокировать"),
    "admin_do_unban": ("✅ Unban", "✅ Разблокировать"),
    "admin_banned": ("🔨 {id} is now banned.", "🔨 {id} теперь заблокирован."),
    "admin_unbanned": ("✅ {id} is unbanned.", "✅ {id} разблокирован."),
    "admin_report": (
        "🔍 <b>Player {id}</b>\n\n{raw}\n\n<b>Premium until:</b> {premium}\n"
        "<b>/random in:</b> {spin}\n<b>/bonus in:</b> {bonus}\n<b>Cards:</b> {cards} ({counts})\n"
        "<b>Market listings:</b> {listings}\n<b>Daily shop:</b> {shop}\n\n<b>Strongest cards:</b>\n{best}",
        "🔍 <b>Игрок {id}</b>\n\n{raw}\n\n<b>Премиум до:</b> {premium}\n"
        "<b>/random через:</b> {spin}\n<b>/bonus через:</b> {bonus}\n<b>Карты:</b> {cards} ({counts})\n"
        "<b>Лоты на рынке:</b> {listings}\n<b>Ежедневный магазин:</b> {shop}\n\n<b>Сильнейшие карты:</b>\n{best}",
    ),
    "admin_stats": (
        "📊 <b>Bot statistics</b>\n\nUsers: {users}\nBanned: {banned}\nActive Premium: {premium}\n"
        "Coins in circulation: {coins}🪙\nCards: {cards}\nSECRET cards: {secrets}\nMarket listings: {listings}",
        "📊 <b>Статистика бота</b>\n\nПользователи: {users}\nЗаблокированы: {banned}\n"
        "Активный Премиум: {premium}\nМонет в обороте: {coins}🪙\nКарт: {cards}\nSECRET-карт: {secrets}\n"
        "Лотов на рынке: {listings}",
    ),
    "admin_bad_number": ("That number isn't valid. Try again.", "Неверное число. Попробуйте ещё."),
    "admin_use_buttons": ("Use the buttons above, or cancel.", "Используйте кнопки выше или отмените."),
    "admin_outdated": ("This step has expired. Open /admin again.", "Шаг устарел. Откройте /admin заново."),
    "mass_choose": ("Choose the reward for all players:", "Выберите награду для всех игроков:"),
    "mass_coins_btn": ("💰 Coins", "💰 Монеты"),
    "mass_chest_btn": ("🎁 Chests", "🎁 Сундуки"),
    "mass_premium_btn": ("👑 Premium days", "👑 Дни Премиума"),
    "mass_cooldown_btn": ("⏳ Reset /random cooldown", "⏳ Сбросить перезарядку /random"),
    "mass_ask_coins": ("How many Coins for each player?", "Сколько монет каждому игроку?"),
    "mass_ask_chest": ("How many chests for each player (1–{max})?", "Сколько сундуков каждому (1–{max})?"),
    "mass_ask_premium": ("How many Premium days for each player?", "Сколько дней Премиума каждому?"),
    "mass_coins_label": ("{value} Coins", "монеты: {value}"),
    "mass_chest_label": ("chests: {value}", "сундуки: {value}"),
    "mass_premium_label": ("Premium days: {value}", "дни Премиума: {value}"),
    "mass_cooldown_label": ("a /random cooldown reset", "сброс перезарядки /random"),
    "mass_confirm": (
        "Reward: <b>{reward}</b>\nEligible players: <b>{count}</b>\n\nPlayers are not notified.",
        "Награда: <b>{reward}</b>\nПолучателей: <b>{count}</b>\n\nИгрокам не придут уведомления.",
    ),
    "confirm_btn": ("✅ Confirm", "✅ Подтвердить"),
    "mass_done": (
        "✅ Granted {reward} to {count} active players.",
        "✅ Выдано — {reward}. Получателей: {count}.",
    ),
    "cancelled": ("Cancelled.", "Отменено."),
    "several_players": (
        "Several players have that username, send the ID. Try again or cancel.",
        "Этот username есть у нескольких игроков, отправьте ID. Повторите или отмените.",
    ),
    "player_not_found": ("Player not found. Try again or cancel.", "Игрок не найден. Повторите или отмените."),
    "profile_cleared": (
        "✅ Profile {id} cleared: balance, cards, listings and spin cooldown.",
        "✅ Профиль {id} очищен: баланс, карты, лоты и перезарядка.",
    ),
}


def t(key: str, **kwargs) -> str:
    """Text for `key` in the current user's language."""
    en, ru = TEXTS[key]
    text = ru if current_lang.get() == "ru" else en
    return text.format(**kwargs) if kwargs else text
