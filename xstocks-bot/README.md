# xStocks Daily Boost Bot

Automated daily **Say GM** + **Spin Roulette** for [xStocks](https://defi.xstocks.fi) xDrop points farming.

Supports multiple Solana wallets simultaneously. Runs as a daemon with 24h + random delay cycle to simulate human behavior.

---

## Features

- ✅ Say GM daily click (Solana wallet signature)
- ✅ Spin Roulette daily (multiplier reveal)
- ✅ Multi-wallet support (run all or specific wallet)
- ✅ Daemon mode — runs every 24h + random 0–60 min offset
- ✅ Telegram notifications after each cycle
- ✅ Auto-retry with backoff on API errors
- ✅ systemd service ready (survives VPS reboots)

---

## Stack

| Component | Tech |
|---|---|
| Language | Python 3.10+ |
| Solana signing | `solders` |
| HTTP | `requests` |
| Infrastructure | Ubuntu VPS, systemd |
| Notifications | Telegram Bot API |

---

## Setup

**1. Install dependencies**
```bash
pip3 install requests solders
```

**2. Create `.env` file**
```bash
cp .env.example .env
nano .env  # fill in your keys
```

**3. Test run (one-time)**
```bash
python3 main.py --auto
python3 main.py --auto --wallet WALLET_1
```

**4. Run as daemon**
```bash
python3 main.py --daemon
python3 main.py --daemon --wallet WALLET_1
```

---

## systemd (recommended for VPS)

Create `/etc/systemd/system/xstocks1.service`:

```ini
[Unit]
Description=xStocks Daily Boost WALLET_1
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/xstocks
ExecStart=/root/xstocks/venv/bin/python3 main.py --daemon --wallet WALLET_1
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
```

```bash
systemctl daemon-reload
systemctl enable xstocks1
systemctl start xstocks1
journalctl -u xstocks1 -f
```

Repeat for `xstocks2.service` with `--wallet WALLET_2`.

---

## CLI Reference

| Command | Description |
|---|---|
| `python3 main.py` | Interactive menu |
| `python3 main.py --auto` | GM + Spin once, all wallets |
| `python3 main.py --auto --wallet WALLET_1` | GM + Spin once, specific wallet |
| `python3 main.py --daemon` | Run forever, all wallets |
| `python3 main.py --daemon --wallet WALLET_1` | Run forever, specific wallet |

---

## Telegram Notifications

After each cycle you receive:

```
🎰 xStocks Daily Boost

✅ WALLET_1
   GM: +1 pt
   Spin: 1x → 2.3x (+1200 pts)

⏰ Наступний: 07.04 15:22
```

Configure `TG_BOT_TOKEN` and `TG_CHAT_ID` in `.env`. If not set — notifications are silently skipped.

---

## .env Reference

See `.env.example` for all available options.

| Variable | Description |
|---|---|
| `WALLET_1` | Solana private key (base58) for wallet 1 |
| `WALLET_2` | Solana private key (base58) for wallet 2 |
| `TG_BOT_TOKEN` | Telegram bot token |
| `TG_CHAT_ID` | Telegram chat ID |

---

## Notes

- Private keys stay in `.env` which is excluded from git via `.gitignore`
- Wallet keys: export from Phantom → Settings → Export Private Key (base58 format)
- The random delay (0–60 min) per cycle prevents bot detection by varying request times
- `Restart=always` in systemd ensures the daemon recovers from crashes automatically
