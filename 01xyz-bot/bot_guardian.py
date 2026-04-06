"""
bot_guardian.py — моніторить mark price і закриває всі позиції при досягненні тригера.

Два тригери:
  TRIGGER_PRICE_LOW  — ціна падає до/нижче цього рівня (лонг на main під ризиком)
  TRIGGER_PRICE_HIGH — ціна росте до/вище цього рівня (шорти на hedge під ризиком)

При спрацюванні будь-якого тригера — закриваємо ВСІ позиції на всіх 3 акаунтах.

Запуск:
  python bot_guardian.py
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
logger = logging.getLogger("guardian")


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


def close_account(session: api.Session, market_id: int, size_decimals: int, label: str) -> None:
    """Закриває позицію одного акаунту (запускається в окремому треді)."""
    try:
        closed = api.close_position(session, market_id, size_decimals)
        if closed:
            msg = f"✅ {label}: позиція закрита"
        else:
            msg = f"ℹ️ {label}: позиції не було (вже закрита?)"
        logger.info(msg)
        helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, msg)
    except Exception as e:
        msg = f"❌ {label}: помилка закриття — {e}"
        logger.error(msg)
        helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, msg)


def close_all_positions(
    main_session: api.Session,
    h1_session: api.Session,
    h2_session: api.Session,
    market_id: int,
    size_decimals: int,
) -> None:
    """Закриває позиції на всіх трьох акаунтах паралельно."""
    logger.info("Закриваємо всі позиції (3 акаунти паралельно)…")

    threads = [
        threading.Thread(
            target=close_account,
            args=(main_session, market_id, size_decimals, "MAIN"),
            daemon=True,
        ),
        threading.Thread(
            target=close_account,
            args=(h1_session, market_id, size_decimals, "HEDGE1"),
            daemon=True,
        ),
        threading.Thread(
            target=close_account,
            args=(h2_session, market_id, size_decimals, "HEDGE2"),
            daemon=True,
        ),
    ]

    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)


def check_trigger(mark_price: float) -> str | None:
    """
    Перевіряє чи спрацював тригер.
    Повертає рядок з описом причини або None якщо все в нормі.
    """
    if mark_price <= config.TRIGGER_PRICE_LOW:
        return (
            f"📉 НИЖНІЙ тригер\n"
            f"Mark price ${mark_price:.4f} ≤ ${config.TRIGGER_PRICE_LOW}\n"
            f"Лонг на MAIN під ризиком ліквідації"
        )
    if mark_price >= config.TRIGGER_PRICE_HIGH:
        return (
            f"📈 ВЕРХНІЙ тригер\n"
            f"Mark price ${mark_price:.4f} ≥ ${config.TRIGGER_PRICE_HIGH}\n"
            f"Шорти на HEDGE під ризиком ліквідації"
        )
    return None


def main() -> None:
    logger.info(
        f"Guardian запущено. Символ: {config.SYMBOL} | "
        f"Тригери: LOW=${config.TRIGGER_PRICE_LOW} / HIGH=${config.TRIGGER_PRICE_HIGH}"
    )
    helpers.send_telegram(
        config.TG_BOT_TOKEN,
        config.TG_CHAT_ID,
        f"🚀 Guardian запущено\n"
        f"Символ: {config.SYMBOL}\n"
        f"📉 Нижній тригер: ${config.TRIGGER_PRICE_LOW}\n"
        f"📈 Верхній тригер: ${config.TRIGGER_PRICE_HIGH}",
    )

    market_info = api.get_market_info(config.API_URL, config.SYMBOL)
    market_id = market_info["marketId"]
    size_decimals = market_info["sizeDecimals"]
    logger.info(f"Ринок: {config.SYMBOL} id={market_id} sizeDecimals={size_decimals}")

    main_session, h1_session, h2_session = setup_sessions()

    while True:
        try:
            mark_price = api.get_mark_price(config.API_URL, market_id)

            if mark_price is None:
                logger.warning("Не вдалось отримати mark price, пропускаємо ітерацію")
                time.sleep(config.POLL_INTERVAL_SEC)
                continue

            logger.info(
                f"Mark price: ${mark_price:.4f} | "
                f"LOW: ${config.TRIGGER_PRICE_LOW} | "
                f"HIGH: ${config.TRIGGER_PRICE_HIGH}"
            )

            trigger_reason = check_trigger(mark_price)

            if trigger_reason:
                alert_msg = f"🚨 ТРИГЕР СПРАЦЮВАВ!\n{trigger_reason}\nЗакриваємо всі позиції…"
                logger.warning(alert_msg)
                helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, alert_msg)

                close_all_positions(main_session, h1_session, h2_session, market_id, size_decimals)

                helpers.send_telegram(
                    config.TG_BOT_TOKEN,
                    config.TG_CHAT_ID,
                    "✅ Закриття завершено. Guardian зупинено.",
                )
                logger.info("Тригер виконано, Guardian зупиняється.")
                break

        except KeyboardInterrupt:
            logger.info("Guardian зупинено вручну.")
            break
        except Exception as e:
            logger.error(f"Помилка в основному циклі: {e}")
            helpers.send_telegram(config.TG_BOT_TOKEN, config.TG_CHAT_ID, f"⚠️ Помилка Guardian: {e}")

        time.sleep(config.POLL_INTERVAL_SEC)


if __name__ == "__main__":
    main()

