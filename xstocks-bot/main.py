"""
xStocks Daily Boost (Multi-Wallet)

Автоматичний Say GM + Spin Roulette для xStocks.
Підтримує декілька гаманців одночасно + Telegram повідомлення.

Встановлення:
    pip3 install solders requests

Налаштування (.env):
    WALLET_1=приватний_ключ_solana_base58
    WALLET_2=приватний_ключ_solana_base58
    TG_BOT_TOKEN=токен_бота
    TG_CHAT_ID=твій_chat_id

Запуск:
    python3 main.py --auto            # один раз, всі гаманці
    python3 main.py --daemon          # нескінченно кожні 24год
    python3 main.py --auto --wallet WALLET_1
"""

import os
import sys
import time
import json
import base64
import argparse
import random
from pathlib import Path
from datetime import datetime, timedelta

try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
except ImportError:
    print("❌ pip3 install requests")
    sys.exit(1)

try:
    from solders.keypair import Keypair
except ImportError:
    print("❌ pip3 install solders")
    sys.exit(1)


# ─── Config ───────────────────────────────────────────────────────────────────

API_BASE = "https://api.backed.fi/xdrop-api/api/v1"

HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "Origin": "https://defi.xstocks.fi",
    "Referer": "https://defi.xstocks.fi/",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/146.0.0.0 Safari/537.36",
}

MAX_RETRIES = 25
INITIAL_DELAY = 5
TIMEOUT = 60
DAEMON_BASE_HOURS = 24
DAEMON_RANDOM_MINUTES = 60

TG_BOT_TOKEN = None
TG_CHAT_ID = None


# ─── Session ──────────────────────────────────────────────────────────────────

def create_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)
    retry_strategy = Retry(total=3, backoff_factor=2, status_forcelist=[502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    return session

SESSION = create_session()


# ─── Telegram ─────────────────────────────────────────────────────────────────

def tg_send(text: str):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML"},
            timeout=10,
        )
    except Exception:
        pass


def build_tg_message(results: list[dict], next_run: datetime) -> str:
    lines = ["<b>🎰 xStocks Daily Boost</b>", ""]
    for r in results:
        status = "✅" if not r["errors"] else "❌"
        lines.append(f"{status} <b>{r['label']}</b>")
        if r["gm_pts"] == "вже":
            lines.append(f"   GM: вже зроблено")
        else:
            lines.append(f"   GM: +{r['gm_pts']} pt")
        if r["spin_pts"] == "вже":
            lines.append(f"   Spin: вже зроблено")
        else:
            lines.append(f"   Spin: {r['spin_old']}x → {r['spin_new']}x (+{r['spin_pts']} pts)")
        if r["errors"]:
            lines.append(f"   ⚠️ {', '.join(r['errors'])}")
        lines.append("")
    lines.append(f"⏰ Наступний: {next_run.strftime('%d.%m %H:%M')}")
    return "\n".join(lines)


# ─── Wallet Loading ───────────────────────────────────────────────────────────

def parse_keypair(private_key: str):
    try:
        return Keypair.from_base58_string(private_key)
    except Exception:
        try:
            return Keypair.from_bytes(base64.b64decode(private_key))
        except Exception:
            try:
                return Keypair.from_bytes(bytes(json.loads(private_key)))
            except Exception:
                return None


def load_wallets():
    global TG_BOT_TOKEN, TG_CHAT_ID
    env_path = Path(__file__).parent / ".env"
    wallets = []

    if not env_path.exists():
        print("❌ Файл .env не знайдено!")
        sys.exit(1)

    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip().strip('"').strip("'")
        if not value:
            continue
        if name == "TG_BOT_TOKEN":
            TG_BOT_TOKEN = value
            continue
        if name == "TG_CHAT_ID":
            TG_CHAT_ID = value
            continue
        if value in ("ключ", "ключ_1", "ключ_2", "ключ_3", "приватний_ключ_solana_base58"):
            continue
        keypair = parse_keypair(value)
        if keypair:
            wallets.append((name, keypair))
        else:
            print(f"⚠️  Невірний ключ: {name}")

    if not wallets:
        print("❌ Жодного валідного ключа в .env!")
        sys.exit(1)

    return wallets


def filter_wallets(wallets, wallet_name):
    if not wallet_name:
        return wallets
    filtered = [(l, kp) for l, kp in wallets if l == wallet_name]
    if not filtered:
        available = ", ".join(l for l, _ in wallets)
        print(f"❌ Гаманець '{wallet_name}' не знайдено. Доступні: {available}")
        sys.exit(1)
    return filtered


def select_wallets(wallets):
    if len(wallets) == 1:
        return wallets
    print()
    for i, (label, keypair) in enumerate(wallets, 1):
        addr = str(keypair.pubkey())
        print(f"   {i} — {label} ({addr[:6]}...{addr[-4:]})")
    print(f"   {len(wallets) + 1} — Всі")
    print()
    choice = input("   Вибери гаманець: ").strip()
    try:
        idx = int(choice)
        if idx == len(wallets) + 1:
            return wallets
        if 1 <= idx <= len(wallets):
            return [wallets[idx - 1]]
    except ValueError:
        pass
    print("   ❌ Невірний вибір, використовую всі")
    return wallets


# ─── Helpers ──────────────────────────────────────────────────────────────────

def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def sign_message(keypair, message: str) -> str:
    signature = keypair.sign_message(message.encode("utf-8"))
    return base64.b64encode(bytes(signature)).decode("utf-8")


def make_signed_payload(keypair, message_template: str) -> dict:
    timestamp = int(time.time())
    message = f"{message_template} | {timestamp}"
    return {
        "walletAddress": str(keypair.pubkey()),
        "signature": sign_message(keypair, message),
        "signMethod": "message",
        "signTimestamp": timestamp,
    }


def api_request_once(method: str, url: str, payload: dict = None):
    try:
        if method == "POST":
            resp = SESSION.post(url, json=payload, timeout=TIMEOUT)
        elif method == "PUT":
            resp = SESSION.put(url, json=payload, timeout=TIMEOUT)
        else:
            resp = SESSION.get(url, timeout=TIMEOUT)

        if resp.status_code == 200:
            data = resp.json()
            if data.get("success"):
                return True, data
            return False, "success=false"
        elif resp.status_code == 500:
            try:
                msg = resp.json().get("message", "")
            except Exception:
                msg = resp.text[:100]
            return False, f"500: {msg}"
        elif resp.status_code == 429:
            return False, "Rate limited"
        else:
            try:
                msg = resp.json()
            except Exception:
                msg = resp.text[:100]
            return False, f"HTTP {resp.status_code}: {msg}"
    except requests.exceptions.Timeout:
        return False, f"Timeout ({TIMEOUT}с)"
    except requests.exceptions.ConnectionError:
        return False, "Connection error"
    except Exception as e:
        return False, str(e)


# ─── Core Action ──────────────────────────────────────────────────────────────

def do_gm_and_spin_single(label: str, keypair) -> dict:
    result = {
        "label": label,
        "gm_ok": False, "gm_pts": "?",
        "spin_ok": False, "spin_old": "?", "spin_new": "?", "spin_pts": "?",
        "errors": [],
    }

    # GM
    delay = INITIAL_DELAY
    for attempt in range(1, MAX_RETRIES + 1):
        payload = make_signed_payload(keypair, "Say GM")
        ok, data = api_request_once("POST", f"{API_BASE}/xdrop-user/say-gm", payload)
        if ok:
            result["gm_ok"] = True
            result["gm_pts"] = data["data"].get("pointsAdded", "?")
            log(f"   {label} ✅ GM! +{result['gm_pts']}")
            break
        elif "limit reached" in str(data).lower():
            result["gm_ok"] = True
            result["gm_pts"] = "вже"
            log(f"   {label} ⏭️  GM вже зроблено")
            break
        else:
            log(f"   {label} ⚠️  GM [{attempt}/{MAX_RETRIES}] {data}")
            if attempt < MAX_RETRIES:
                time.sleep(delay)
                delay = min(delay + 2, 30)
    else:
        result["errors"].append("GM failed")
        log(f"   {label} ❌ GM не вдалося")

    # Spin
    delay = INITIAL_DELAY
    for attempt in range(1, MAX_RETRIES + 1):
        payload = make_signed_payload(keypair, "Reveal daily spin multiplier")
        ok, data = api_request_once("PUT", f"{API_BASE}/xdrop-user/daily-spin-multiplier", payload)
        if ok:
            result["spin_ok"] = True
            result["spin_old"] = data["data"].get("oldDailySpinMultiplier", "?")
            result["spin_new"] = data["data"].get("newDailySpinMultiplier", "?")
            result["spin_pts"] = data["data"].get("pointsDifference", "?")
            log(f"   {label} ✅ Spin {result['spin_old']}x → {result['spin_new']}x (+{result['spin_pts']} pts)")
            break
        elif "limit reached" in str(data).lower():
            result["spin_ok"] = True
            result["spin_pts"] = "вже"
            log(f"   {label} ⏭️  Spin вже зроблено")
            break
        else:
            log(f"   {label} ⚠️  Spin [{attempt}/{MAX_RETRIES}] {data}")
            if attempt < MAX_RETRIES:
                time.sleep(delay)
                delay = min(delay + 2, 30)
    else:
        result["errors"].append("Spin failed")
        log(f"   {label} ❌ Spin не вдалося")

    return result


# ─── Interactive Actions ───────────────────────────────────────────────────────

def do_gm(wallets):
    log("🌅 Say GM")
    print("-" * 40)
    for label, keypair in wallets:
        delay = INITIAL_DELAY
        for attempt in range(1, MAX_RETRIES + 1):
            payload = make_signed_payload(keypair, "Say GM")
            ok, result = api_request_once("POST", f"{API_BASE}/xdrop-user/say-gm", payload)
            if ok:
                d = result["data"]
                log(f"   {label} ✅ GM! +{d.get('pointsAdded', '?')} (сьогодні: {d.get('totalDailyPoints', '?')})")
                break
            elif "limit reached" in str(result).lower():
                log(f"   {label} ⏭️  GM вже зроблено сьогодні")
                break
            else:
                log(f"   {label} ⚠️  [{attempt}/{MAX_RETRIES}] {result}")
                if attempt < MAX_RETRIES:
                    time.sleep(delay)
                    delay = min(delay + 2, 30)
        else:
            log(f"   {label} ❌ Не вдалося після {MAX_RETRIES} спроб")


def do_spin(wallets):
    log("🎰 Spin Roulette")
    print("-" * 40)
    pending = {label: keypair for label, keypair in wallets}
    attempts = {label: 0 for label, _ in wallets}
    delays = {label: INITIAL_DELAY for label, _ in wallets}
    while pending:
        for label in list(pending.keys()):
            keypair = pending[label]
            attempts[label] += 1
            payload = make_signed_payload(keypair, "Reveal daily spin multiplier")
            ok, result = api_request_once("PUT", f"{API_BASE}/xdrop-user/daily-spin-multiplier", payload)
            if ok:
                d = result["data"]
                log(f"   {label} ✅ {d.get('oldDailySpinMultiplier')}x → {d.get('newDailySpinMultiplier')}x (+{d.get('pointsDifference')} pts)")
                del pending[label]
            elif "limit reached" in str(result).lower():
                log(f"   {label} ⏭️  Спін вже зроблено")
                del pending[label]
            else:
                log(f"   {label} ⚠️  [{attempts[label]}] {result}")
        if pending:
            wait = min(delays.values())
            log(f"   ⏳ {wait}с...")
            time.sleep(wait)
            for label in pending:
                delays[label] = min(delays[label] + 2, 30)


def do_check_points(wallets):
    log("📊 Points")
    print("-" * 40)
    for label, keypair in wallets:
        wallet = str(keypair.pubkey())
        delay = INITIAL_DELAY
        for attempt in range(1, MAX_RETRIES + 1):
            ok, result = api_request_once("GET", f"{API_BASE}/xdrop-user/{wallet}/dashboard")
            if ok:
                d = result["data"]
                print(f"   {label} ({wallet[:6]}...{wallet[-4:]})")
                print(f"      💰 Всього:    {d.get('totalPoints', '?')}")
                print(f"      📅 Сьогодні:  {d.get('todayPoints', '?')}")
                print(f"      🎰 Множник:   {d.get('dailySpinMultiplier', '?')}x")
                print(f"      🔥 xBoost:    {d.get('xboostMultiplier', '?')}x")
                print(f"      👥 Реферали:  {d.get('referralCount', '?')}")
                print()
                break
            else:
                log(f"   {label} ⚠️  [{attempt}/{MAX_RETRIES}] {result}")
                if attempt < MAX_RETRIES:
                    time.sleep(delay)
                    delay = min(delay + 2, 30)
        else:
            log(f"   {label} ❌ Не вдалося отримати дані")


# ─── Daemon ───────────────────────────────────────────────────────────────────

def run_daemon(wallets):
    wallet_labels = ", ".join(label for label, _ in wallets)
    tg_status = "✅" if TG_BOT_TOKEN and TG_CHAT_ID else "❌ не налаштовано"
    log(f"🤖 Daemon запущено | Гаманці: {wallet_labels}")
    log(f"   Telegram: {tg_status}")
    log(f"   Цикл: {DAEMON_BASE_HOURS}год + рандом 0-{DAEMON_RANDOM_MINUTES}хв")
    log(f"   Зупинити: Ctrl+C")
    print()

    cycle = 1
    while True:
        log(f"══ Цикл #{cycle} ══════════════════════════")
        results = []
        for label, keypair in wallets:
            r = do_gm_and_spin_single(label, keypair)
            results.append(r)

        random_minutes = random.randint(0, DAEMON_RANDOM_MINUTES)
        total_seconds = DAEMON_BASE_HOURS * 3600 + random_minutes * 60
        next_run = datetime.now() + timedelta(seconds=total_seconds)

        log(f"✅ Цикл #{cycle} завершено")
        log(f"⏰ Наступний: {next_run.strftime('%Y-%m-%d %H:%M:%S')} (через {DAEMON_BASE_HOURS}год {random_minutes}хв)")
        print()

        tg_msg = build_tg_message(results, next_run)
        tg_send(tg_msg)

        cycle += 1
        time.sleep(total_seconds)


# ─── Menu ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="xStocks Daily Boost")
    parser.add_argument("--auto", action="store_true", help="GM + Spin один раз без меню")
    parser.add_argument("--daemon", action="store_true", help="Нескінченно кожні 24год")
    parser.add_argument("--wallet", type=str, default=None, help="Назва гаманця (WALLET_1 / WALLET_2)")
    args = parser.parse_args()

    wallets = load_wallets()
    wallets = filter_wallets(wallets, args.wallet)

    if args.daemon:
        try:
            run_daemon(wallets)
        except KeyboardInterrupt:
            log("🛑 Daemon зупинено")
        return

    if args.auto:
        log(f"🤖 Auto режим | Гаманці: {', '.join(l for l, _ in wallets)}")
        results = []
        for label, keypair in wallets:
            r = do_gm_and_spin_single(label, keypair)
            results.append(r)
        next_run = datetime.now() + timedelta(hours=DAEMON_BASE_HOURS)
        tg_send(build_tg_message(results, next_run))
        log("✅ Готово")
        return

    # Інтерактивний режим
    print("=" * 40)
    print("  xStocks Daily Boost")
    print("=" * 40)
    for label, keypair in wallets:
        addr = str(keypair.pubkey())
        print(f"  🔑 {label}: {addr[:6]}...{addr[-4:]}")
    print("=" * 40)
    print()
    print("  1 — Say GM")
    print("  2 — Spin Roulette")
    print("  3 — GM + Spin")
    print("  4 — Check Points")
    print()
    choice = input("Вибери (1-4): ").strip()
    if choice in ("1", "2", "3", "4"):
        selected = select_wallets(wallets)
        if choice == "1":
            do_gm(selected)
        elif choice == "2":
            do_spin(selected)
        elif choice == "3":
            do_gm(selected)
            do_spin(selected)
        elif choice == "4":
            do_check_points(selected)
    else:
        print("❌ Невірний вибір")
    print()


if __name__ == "__main__":
    main()
