# Crypto Automation

Personal collection of automation tools for crypto trading and DeFi strategies.

Built and running on Ubuntu 22.04 VPS with Python + systemd.

---

## Projects

### [01xyz-bot](https://github.com/leobayker/crypto-automation/blob/master/01xyz-bot)

Automated hedging bots for **01.xyz** perpetuals platform (N1 blockchain).

**Strategy:** Long on main account + offsetting shorts on two hedge accounts → net-neutral market exposure while accumulating platform points.

* `bot_guardian.py` — monitors mark price 24/7, closes all positions on trigger (systemd service)
* `bot_opener.py` — opens positions across 3 accounts in parallel (manual, one-shot)

**Stack:** Python · protobuf · Ed25519 · Phantom wallets · systemd

---

### [xstocks-bot](https://github.com/leobayker/crypto-automation/blob/master/xstocks-bot)

Automated daily **Say GM** + **Spin Roulette** for [xStocks](https://defi.xstocks.fi) xDrop points farming.

**Strategy:** Runs as a daemon every 24h + random 0–60 min offset across multiple Solana wallets → accumulates xDrop points passively without manual interaction.

* `main.py` — multi-wallet GM + Spin daemon with auto-retry and Telegram notifications (systemd service)

**Stack:** Python · solders · Solana · Phantom wallets · Telegram Bot API · systemd

---

## Infrastructure

* **VPS:** Ubuntu 22.04
* **Isolation:** each project in its own directory with dedicated Python venv
* **Services:** systemd for persistent bots, manual execution for one-shot scripts
* **Notifications:** Telegram alerts on trigger events

---

## Security Notes

* Private keys stored only in `.env` files (never committed)
* `.env` permissions: `chmod 600`
* `schema_pb2.py` generated locally via `setup.sh`, not stored in repo
