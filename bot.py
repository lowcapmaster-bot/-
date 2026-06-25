"""
777 Crypto Signals Bot
----------------------
Een Telegram-bot waarmee de eigenaar (jij) coin-tips kan posten
(tekst + optioneel een foto) naar alle abonnees, met live prijsdata
van CoinGecko (prijs, 24u-verandering, market cap).

Commands:
  /start        - uitleg
  /subscribe    - abonneer jezelf op updates
  /unsubscribe  - schrijf jezelf uit
  /subscribers  - (alleen owner) aantal abonnees zien
  /post <TICKER> <tekst>   - (alleen owner) post een coin-signaal, evt met foto als reply/caption
"""

import json
import logging
import os
from pathlib import Path

import requests
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

# --------------------------------------------------------------------------
# Configuratie
# --------------------------------------------------------------------------

BOT_TOKEN = os.environ["BOT_TOKEN"]  # verplicht: token van BotFather
OWNER_ID = int(os.environ["OWNER_ID"])  # verplicht: jouw Telegram user ID

DATA_FILE = Path(__file__).parent / "subscribers.json"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("777bot")

# --------------------------------------------------------------------------
# Opslag van abonnees (simpel JSON-bestand)
# --------------------------------------------------------------------------


def load_subscribers() -> set[int]:
    if not DATA_FILE.exists():
        return set()
    try:
        with open(DATA_FILE, "r") as f:
            return set(json.load(f))
    except (json.JSONDecodeError, FileNotFoundError):
        return set()


def save_subscribers(subscribers: set[int]) -> None:
    with open(DATA_FILE, "w") as f:
        json.dump(list(subscribers), f)


# --------------------------------------------------------------------------
# CoinGecko helper
# --------------------------------------------------------------------------

# Veelgebruikte tickers -> CoinGecko id. Vul gerust aan als je een coin mist.
TICKER_TO_ID = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "BNB": "binancecoin",
    "XRP": "ripple",
    "ADA": "cardano",
    "DOGE": "dogecoin",
    "TON": "the-open-network",
    "AVAX": "avalanche-2",
    "DOT": "polkadot",
    "MATIC": "matic-network",
    "LINK": "chainlink",
    "SHIB": "shiba-inu",
    "TRX": "tron",
    "LTC": "litecoin",
    "PEPE": "pepe",
    "ARB": "arbitrum",
    "OP": "optimism",
    "SUI": "sui",
    "NEAR": "near",
}


def fetch_coin_data(ticker: str) -> dict | None:
    """Haalt prijs, 24u-verandering en market cap op via CoinGecko."""
    ticker_upper = ticker.upper()
    coin_id = TICKER_TO_ID.get(ticker_upper, ticker.lower())

    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {
        "ids": coin_id,
        "vs_currencies": "usd",
        "include_24hr_change": "true",
        "include_market_cap": "true",
    }

    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if coin_id not in data:
            return None
        coin = data[coin_id]
        return {
            "ticker": ticker_upper,
            "price": coin.get("usd"),
            "change_24h": coin.get("usd_24h_change"),
            "market_cap": coin.get("usd_market_cap"),
        }
    except requests.RequestException as e:
        logger.error(f"CoinGecko fout: {e}")
        return None


def format_number(n: float) -> str:
    """Maakt grote getallen leesbaar: 1234567 -> 1.23M"""
    if n is None:
        return "n/a"
    if n >= 1_000_000_000_000:
        return f"{n / 1_000_000_000_000:.2f}T"
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.2f}K"
    return f"{n:.2f}"


def build_signal_message(coin: dict, user_text: str) -> str:
    change = coin["change_24h"] or 0
    arrow = "🟢" if change >= 0 else "🔴"
    sign = "+" if change >= 0 else ""

    price = coin["price"]
    price_str = f"${price:,.6f}" if price < 1 else f"${price:,.4f}" if price < 100 else f"${price:,.2f}"

    text = (
        f"🚨 *777 SIGNAL* 🚨\n\n"
        f"💰 *{coin['ticker']}*\n"
        f"Prijs: `{price_str}`\n"
        f"24u: {arrow} `{sign}{change:.2f}%`\n"
        f"Market cap: `${format_number(coin['market_cap'])}`\n"
    )

    if user_text:
        text += f"\n📝 {user_text}\n"

    text += "\n⚠️ Geen financieel advies. DYOR."
    return text


# --------------------------------------------------------------------------
# Command handlers
# --------------------------------------------------------------------------


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 Welkom bij *777*!\n\n"
        "Hier deel ik crypto-coins waar ik potentie in zie.\n\n"
        "Gebruik /subscribe om updates te ontvangen.\n"
        "Gebruik /unsubscribe om je weer uit te schrijven.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    subscribers = load_subscribers()

    if chat_id in subscribers:
        await update.message.reply_text("✅ Je bent al geabonneerd!")
        return

    subscribers.add(chat_id)
    save_subscribers(subscribers)
    await update.message.reply_text(
        "🎉 Je bent geabonneerd op *777*!\nJe ontvangt vanaf nu alle coin-signalen.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    subscribers = load_subscribers()

    if chat_id not in subscribers:
        await update.message.reply_text("Je was niet geabonneerd.")
        return

    subscribers.discard(chat_id)
    save_subscribers(subscribers)
    await update.message.reply_text("👋 Je bent uitgeschreven. Tot ziens!")


async def subscribers_count(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("⛔ Dit command is alleen voor de eigenaar.")
        return

    subscribers = load_subscribers()
    await update.message.reply_text(f"👥 Aantal abonnees: {len(subscribers)}")


async def post_signal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Gebruik: /post TICKER jouw tekst hier
    Optioneel: stuur een foto met als caption "/post TICKER jouw tekst hier"
    """
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("⛔ Alleen de eigenaar mag posten.")
        return

    args = context.args
    if not args:
        await update.message.reply_text(
            "Gebruik: `/post TICKER jouw tekst`\n"
            "Of: stuur een foto met als bijschrift `/post TICKER jouw tekst`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    ticker = args[0]
    user_text = " ".join(args[1:])

    await update.message.reply_text(f"⏳ Data ophalen voor {ticker.upper()}...")

    coin = fetch_coin_data(ticker)
    if coin is None:
        await update.message.reply_text(
            f"❌ Kon geen data vinden voor '{ticker}'. "
            "Controleer de ticker of voeg 'm toe aan TICKER_TO_ID in de code."
        )
        return

    message = build_signal_message(coin, user_text)
    subscribers = load_subscribers()

    if not subscribers:
        await update.message.reply_text("⚠️ Er zijn nog geen abonnees.")
        return

    # Heeft de owner een foto meegestuurd?
    photo_file_id = None
    if update.message.photo:
        photo_file_id = update.message.photo[-1].file_id

    sent, failed = 0, 0
    for chat_id in subscribers:
        try:
            if photo_file_id:
                await context.bot.send_photo(
                    chat_id=chat_id,
                    photo=photo_file_id,
                    caption=message,
                    parse_mode=ParseMode.MARKDOWN,
                )
            else:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=message,
                    parse_mode=ParseMode.MARKDOWN,
                )
            sent += 1
        except Exception as e:
            logger.warning(f"Kon niet versturen naar {chat_id}: {e}")
            failed += 1

    await update.message.reply_text(f"✅ Verstuurd naar {sent} abonnees ({failed} mislukt).")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> None:
    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("subscribe", subscribe))
    application.add_handler(CommandHandler("unsubscribe", unsubscribe))
    application.add_handler(CommandHandler("subscribers", subscribers_count))
    application.add_handler(CommandHandler("post", post_signal))

    logger.info("777 bot gestart, aan het pollen...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
