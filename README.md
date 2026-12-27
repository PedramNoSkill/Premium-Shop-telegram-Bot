# Premium Shop Telegram Bot

A sanitized Python reference template for a Telegram Stars, Premium, Gifts, and TON shop bot (`python-telegram-bot`) paired with a Telethon companion user client (`Self.py`).

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/downloads/)
[![Telegram Bot API + Telethon](https://img.shields.io/badge/telegram-PTB%20%2B%20Telethon-26A5E4)](requirements.txt)
[![License: MIT](https://img.shields.io/badge/license-MIT-3ccfa0)](LICENSE)

> **Scope & safety notice:** This repository is a **sanitized starter/reference codebase**, not a turnkey production service. All bot tokens, API keys, TON wallet mnemonics, custom emoji IDs, and channel identifiers have been replaced with `Paste Here` placeholders, and all end-user bot messages are written in **Persian**. Always audit the payment and wallet logic and test with a dummy bot and empty wallet before enabling live transactions.

## Overview

| Component | Role |
| --- | --- |
| **`Star.py`** | Main Telegram Bot API application handling Stars, Premium, gift catalog, TON pricing/balance/signing (`tonutils` W5), card-to-card checkout, referral rewards, giveaways, forced-join checks, admin panel, and local JSON persistence (`giftix_data.json`). |
| **`Self.py`** | Companion Telethon user client that formats order reports with custom emojis in `REPORTS_CHANNEL` and processes hidden-gift orders passed via the local file queue (`hidden_gift_queue/` → `hidden_gift_results/`). |
| **`.env.example`** | Environment variable template consumed by both scripts via `python-dotenv`. |
| **`requirements.txt`** | Python dependencies (`python-telegram-bot[job-queue]`, `telethon`, `httpx`, `tonutils`, `ton-core`, `pytoniq-core`, `jdatetime`, `python-dotenv`). |

```text
User ──► Star.py (Telegram Bot API + TON / MarketApp APIs)
            │
            ├── writes local state ──► giftix_data.json
            ├── posts order report ──► REPORTS_CHANNEL ──► Self.py (custom emoji formatting)
            └── queues hidden gift ──► hidden_gift_queue/ ──► Self.py (Telethon) ──► hidden_gift_results/
```

## Quickstart

Requires **Python 3.10+**.

```bash
git clone https://github.com/PedramNoSkill/Premium-Shop-telegram-Bot.git
cd Premium-Shop-telegram-Bot
python -m venv .venv
```

Activate the virtual environment and install dependencies:

```bash
# macOS / Linux
source .venv/bin/activate
python -m pip install -r requirements.txt
```

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Configuration

1. Copy `.env.example` to `.env` and fill in your own credentials:

| Variable | Description |
| --- | --- |
| `BOT_TOKEN` | Telegram Bot API token for `Star.py`. |
| `ADMIN_CHAT_IDS` | Comma-separated numeric Telegram user IDs with admin access. |
| `ORDERS_GROUP_ID` | Group/chat ID for incoming order alerts. |
| `REQUIRED_CHANNEL` | Channel required for force-join verification. |
| `REPORTS_CHANNEL` | Channel where completed purchase reports are posted and formatted. |
| `BOT_USERNAME` | Bot username without `@`. |
| `CARD_NUMBER`, `CARD_HOLDER` | Card-to-card payment details shown during manual top-up flows. |
| `PREMIUM_INLINE_PHOTO_ID` | Cached Telegram file ID used in inline Premium results. |
| `MARKETAPP_API_TOKEN` | API token for Fragment/MarketApp Star, Premium, and Giveaway endpoints. |
| `TONCENTER_API_KEY` | Toncenter API key for TON wallet lookups. |
| `WALLET_MNEMONIC` | TON wallet seed phrase for automated W5 signing (**high-impact secret** — use a dedicated test wallet only). |
| `ADMIN_TON_WALLET_ADDRESS` | TON wallet address used for balance/transaction queries. |
| `TON_PRICE_API_URL`, `TON_BALANCE_API_URL` | External endpoints used for TON price and balance checks. |
| `SUPPORT_USERNAME`, `TRUST_CHANNEL` | Support contact and trust/vouch channel displayed in bot menus. |
| `CHARG_ASK_EMOJI_ID` | Custom emoji ID used in balance-charge prompts. |
| `API_ID`, `API_HASH`, `SESSION_NAME` | Telethon client credentials and local session filename for `Self.py`. |

2. **Review in-code placeholders:** Sanitization replaced private custom-emoji IDs and gift identifiers inside `Star.py` and `Self.py` with `Paste Here`. Inspect them before enabling those features:

```bash
# macOS / Linux
grep -n "Paste Here" Star.py Self.py

# Windows PowerShell
Select-String -Path Star.py, Self.py -Pattern "Paste Here"
```

## Running

Start the bot and (optionally) the companion Telethon client in separate terminals:

```bash
python Star.py
python Self.py
```

Verify Python syntax without starting the bot or logging into Telegram:

```bash
python -m py_compile Star.py Self.py
```

## Security & Known Limitations

- **Never commit secrets:** Keep `.env`, `*.session`, `*.session-journal`, `giftix_data.json`, and `hidden_gift_queue/` strictly local (already excluded in `.gitignore`).
- **Real funds risk:** `Self.py` logs into a real Telegram account and can spend Stars when fulfilling hidden gifts; `Star.py` can sign TON transactions when `WALLET_MNEMONIC` is configured. Review all amounts and destinations before live use.
- **Architectural note:** This codebase was published directly from a single-file working bot (`Star.py`) using JSON file storage and Persian UI strings. Before running at production scale, consider migrating state to SQLite/PostgreSQL, splitting handlers into modules, and adding automated tests.

## License

MIT License — see [LICENSE](LICENSE). Built by [PedramNoSkill](https://github.com/PedramNoSkill).
