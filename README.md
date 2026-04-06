# Crypto Automation

Personal collection of automation tools for crypto trading and DeFi strategies.

Built and running on Ubuntu 22.04 VPS with Python + systemd.

---

## Projects

### [01xyz-bot](./01xyz-bot/)

Automated hedging bots for **01.xyz** perpetuals platform (N1 blockchain).

**Strategy:** Long on main account + offsetting shorts on two hedge accounts → net-neutral market exposure while accumulating platform points.

- `bot_guardian.py` — monitors mark price 24/7, closes all positions on trigger (systemd service)
- `bot_opener.py` — opens positions across 3 accounts in parallel (manual, one-shot)

**Stack:** Python · protobuf · Ed25519 · Phantom wallets · systemd

---

## Infrastructure

- **VPS:** Ubuntu 22.04
- **Isolation:** each project in its own directory with dedicated Python venv
- **Services:** systemd for persistent bots, manual execution for one-shot scripts
- **Notifications:** Telegram alerts on trigger events

---

## Security Notes

- Private keys stored only in `.env` files (never committed)
- `.env` permissions: `chmod 600`
- `schema_pb2.py` generated locally via `setup.sh`, not stored in repo
