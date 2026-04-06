"""
Допоміжні утиліти: Telegram-сповіщення, рандомний розподіл розміру.
"""

import random
import logging
import requests

logger = logging.getLogger(__name__)


def send_telegram(token: str, chat_id: str, text: str) -> None:
    """Відправляє повідомлення в Telegram. Не кидає виняток при помилці."""
    if not token or not chat_id:
        return
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=10)
    except Exception as e:
        logger.warning(f"Telegram помилка: {e}")


def random_split(total: float, n: int) -> list[float]:
    """
    Розбиває total на n частин рандомно (рівномірний розподіл).
    Сума частин = total (з урахуванням float-округлення).

    Наприклад: random_split(2400, 2) → [1134.5, 1265.5]
    """
    if n <= 0:
        raise ValueError("n має бути > 0")
    if n == 1:
        return [total]

    # Генеруємо n-1 точок розрізу в [0, total]
    cuts = sorted(random.uniform(0, total) for _ in range(n - 1))
    points = [0.0] + cuts + [total]
    return [points[i + 1] - points[i] for i in range(n)]


def parse_hedge_split(split_str: str, total: float) -> tuple[float, float]:
    """
    Парсить HEDGE_SPLIT (напр. '60/40' або '50/50') і повертає (size1, size2).
    Якщо формат невірний — ділить порівну.
    """
    try:
        parts = split_str.split("/")
        if len(parts) != 2:
            raise ValueError
        w1, w2 = float(parts[0]), float(parts[1])
        total_w = w1 + w2
        return total * w1 / total_w, total * w2 / total_w
    except Exception:
        logger.warning(f"Невірний HEDGE_SPLIT '{split_str}', використовую 50/50")
        return total / 2, total / 2
