"""
bot_opener.py — відкриває лонг на main + шорти на hedge1/hedge2.

Логіка:
  - Main: лонг MAIN_SIZE за MAIN_PRICE (LIMIT)
  - Hedge1/Hedge2: шорти з рандомним розподілом total_hedge_size = MAIN_SIZE
  - Розподіл відповідно до HEDGE_SPLIT (за замовчуванням 50/50)

Запуск:
  python bot_opener.py
"""

import logging
import threading
import time

import config
import api
import helpers

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("opener")


def setup_sessions() -> tuple[api.Session, api.Session, api.Session]:
    """Ініціалізує keypairs і Session-об'єкти для всіх трьох акаунтів."""
    main_key, main_pub, main_pub_raw = api.load_keypair(config.MAIN_PRIVATE_KEY)
    h1_key, h1_pub, h1_pub_raw = api.load_keypair(config.HEDGE1_PRIVATE_KEY)
    h2_key, h2_pub, h2_pub_raw = api.load_keypair(config.HEDGE2_PRIVATE_KEY)

    main_session = api.Session(config.API_URL, main_key, main_pub, main_pub_raw)
    h1_session = api.Session(config.API_URL, h1_key, h1_pub, h1_pub_raw)
    h2_session = api.Session(config.API_URL, h2_key, h2_pub, h2_pub_raw)

    for session in (main_session, h1_session, h2_session):
        session.ensure_valid()

    return main_session, h1_session, h2_session


def open_long(
    session: api.Session,
    market_id: int,
    size: float,
    price: float,
    size_decimals: int,
    price_decimals: int,
    label: str,
) -> None:
    """Відкриває лонг (BID) — для main акаунту."""
    try:
        api.open_position(
            session=session,
            market_id=market_id,
            side=api.SIDE_BID,
            size=size,
            price=price,
            size_decimals=size_decimals,
            price_decimals=price_decimals,
            fill_mode=api.FILL_MODE_LIMIT,
        )
        msg = f"✅ {label}: LONG {size:.2f} @ {price}"
        logger.info(msg)
        helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, msg)
    except Exception as e:
        msg = f"❌ {label}: помилка відкриття LONG — {e}"
        logger.error(msg)
        helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, msg)


def open_short(
    session: api.Session,
    market_id: int,
    size: float,
    price: float,
    size_decimals: int,
    price_decimals: int,
    label: str,
) -> None:
    """Відкриває шорт (ASK) — для hedge акаунтів."""
    try:
        api.open_position(
            session=session,
            market_id=market_id,
            side=api.SIDE_ASK,
            size=size,
            price=price,
            size_decimals=size_decimals,
            price_decimals=price_decimals,
            fill_mode=api.FILL_MODE_LIMIT,
        )
        msg = f"✅ {label}: SHORT {size:.2f} @ {price}"
        logger.info(msg)
        helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, msg)
    except Exception as e:
        msg = f"❌ {label}: помилка відкриття SHORT — {e}"
        logger.error(msg)
        helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, msg)


def main() -> None:
    logger.info(f"Opener запущено. Символ: {config.SYMBOL}")

    # Завантажуємо інфо про ринок
    market_info = api.get_market_info(config.API_URL, config.SYMBOL)
    market_id = market_info["marketId"]
    size_decimals = market_info["sizeDecimals"]
    price_decimals = market_info["priceDecimals"]
    logger.info(f"Ринок: {config.SYMBOL} id={market_id}")

    # Ініціалізуємо сесії
    main_session, h1_session, h2_session = setup_sessions()

    # Розраховуємо розміри хеджів
    h1_size, h2_size = helpers.parse_hedge_split(config.HEDGE_SPLIT, config.MAIN_SIZE)

    # Отримуємо поточний mark price для хеджів (вони відкриваються по ринку)
    mark_price = api.get_mark_price(config.API_URL, market_id)
    if mark_price is None:
        raise RuntimeError("Не вдалось отримати mark price")

    logger.info(
        f"Плануємо: LONG {config.MAIN_SIZE} @ {config.MAIN_PRICE} | "
        f"SHORT h1={h1_size:.2f} h2={h2_size:.2f} @ ~{mark_price}"
    )

    msg = (
        f"🚀 Opener запущено\n"
        f"LONG: {config.MAIN_SIZE} {config.SYMBOL} @ {config.MAIN_PRICE}\n"
        f"SHORT h1: {h1_size:.2f} | h2: {h2_size:.2f} @ ~{mark_price:.4f}"
    )
    helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, msg)

    # Відкриваємо всі три позиції паралельно
    threads = [
        threading.Thread(
            target=open_long,
            args=(main_session, market_id, config.MAIN_SIZE, config.MAIN_PRICE,
                  size_decimals, price_decimals, "MAIN"),
            daemon=True,
        ),
        threading.Thread(
            target=open_short,
            args=(h1_session, market_id, h1_size, mark_price,
                  size_decimals, price_decimals, "HEDGE1"),
            daemon=True,
        ),
        threading.Thread(
            target=open_short,
            args=(h2_session, market_id, h2_size, mark_price,
                  size_decimals, price_decimals, "HEDGE2"),
            daemon=True,
        ),
    ]

    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)

    logger.info("Opener завершив роботу.")
    helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, "✅ Opener завершив роботу.")


if __name__ == "__main__":
    main()
