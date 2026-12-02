# Premium Shop Telegram Bot

A sanitized template for a Telegram shop bot and its companion Telethon user client. The repository contains starter source code, not a ready-to-run production service. It includes no working bot credentials, private account identifiers, Telegram session, payment details, wallet seed phrase, or populated runtime data.

> **Important:** Configure and review every placeholder before running either script. The code handles payments and can initiate Telegram gift transactions; test it with a non-production setup first.

## What is included

- **`Star.py`** — Telegram Bot API application with shop and admin workflows for Telegram Stars, Premium, gifts, TON-related operations, order reporting, and local state persistence.
- **`Self.py`** — Telethon client for editing report-message formatting and processing the hidden-gift request queue. It logs in as a real Telegram account and may spend that account's Stars when sending a hidden gift.
- **`.env.example`** — names of the environment settings used by the scripts. All values are placeholders.
- **`.gitignore`** — excludes local secrets, Telethon session files, JSON runtime data, and queue directories from Git.
- **`requirements.txt`** — Python dependencies used by the scripts.

## Requirements

- Python 3.10 or later.
- A Telegram bot token and the Telegram account/API credentials required by the features you enable.
- Access and valid credentials for any external services you configure (for example, TON or marketplace APIs).
- A Telegram account for `Self.py` if you use the user-client features. Keep its generated session file private.

Check the terms and permissions of Telegram and every third-party service before enabling payment or automated transaction features.

## Installation

```bash
git clone https://github.com/PedramNoSkill/Premium-Shop-telegram-Bot.git
cd Premium-Shop-telegram-Bot
python -m venv .venv
```

Activate the virtual environment, then install dependencies:

```bash
# Linux or macOS
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Configuration

Copy `.env.example` to `.env`, then replace each `Paste Here` value with your own configuration. Both scripts load `.env` when they start. Do not commit `.env` or send its contents to anyone.

| Variable | Purpose |
| --- | --- |
| `BOT_TOKEN` | Telegram Bot API token for `Star.py`. |
| `ADMIN_CHAT_IDS` | Comma-separated numeric Telegram user IDs allowed to use admin features. |
| `ORDERS_GROUP_ID` | Telegram group/chat identifier used for order notifications. |
| `REQUIRED_CHANNEL` | Channel configured for the required-membership flow. |
| `REPORTS_CHANNEL` | Reports channel used by the bot and companion client. |
| `BOT_USERNAME` | Username of the bot. |
| `CARD_NUMBER`, `CARD_HOLDER` | Payment details displayed by the bot; use only information you are authorized to publish to users. |
| `PREMIUM_INLINE_PHOTO_ID` | Telegram file ID used by the Premium inline result. |
| `MARKETAPP_API_TOKEN` | Credential for the configured marketplace API. |
| `TONCENTER_API_KEY` | API key used for TON transaction lookups. |
| `WALLET_MNEMONIC` | Wallet seed phrase used by automated TON signing. Treat it as a high-impact secret; never use a wallet containing funds you cannot risk. |
| `ADMIN_TON_WALLET_ADDRESS` | TON wallet address used by the bot's balance and transaction features. |
| `TON_PRICE_API_URL` | Price-service endpoint used by the pricing code. |
| `TON_BALANCE_API_URL` | TON balance-service endpoint. Use a newly issued endpoint/key; do not reuse any credential that was previously exposed. |
| `SUPPORT_USERNAME` | Support account displayed by the bot. |
| `TRUST_CHANNEL` | Trust/verification channel displayed by the bot. |
| `CHARG_ASK_EMOJI_ID` | Custom emoji identifier used in a charge-related message. |
| `API_ID`, `API_HASH` | Telegram client API credentials for `Self.py`. Keep `API_HASH` private. |
| `SESSION_NAME` | Local Telethon session basename. The generated session file is equivalent to an account login; protect it. |

The source files also contain `Paste Here` placeholders for Telegram custom-emoji IDs, gift identifiers, and other values that were removed during sanitization. Review them before enabling the related features. Leaving these placeholders in place may disable those features or cause an operation to fail; do not replace them with values you do not own or understand.

## Running

Open separate terminals in the project directory and start only the components you need:

```bash
python Star.py
```

```bash
python Self.py
```

`Self.py` may prompt you to authenticate the Telegram account on first use and creates a local session file. Run it only on a trusted machine. Never upload the session file, `.env`, wallet seed phrase, or runtime data.

## Basic checks

Compile the scripts without starting the bot or logging in to Telegram:

```bash
python -m py_compile Star.py Self.py
```

This checks Python syntax only. It does not verify credentials, API access, payment flows, channel permissions, or transaction behavior. No production or live-payment test is implied by a successful compile.

## Security checklist

- Replace exposed or previously shared tokens, API keys, wallet credentials, and session credentials; removing them from the current source does not invalidate them.
- Keep `.env`, `*.session`, `*.session-journal`, JSON state files, and queue contents private. The repository's `.gitignore` excludes these common local files, but always review `git status` before committing.
- Use a dedicated test bot and an empty/test wallet while configuring. Do not run real payment or wallet flows until you have reviewed the code and confirmed every destination and amount.
- Limit admin IDs and channel permissions to accounts you control.
- Review all `Paste Here` occurrences before using the bot. This sanitized copy has not been validated as a production deployment.

## Repository

[PedramNoSkill/Premium-Shop-telegram-Bot](https://github.com/PedramNoSkill/Premium-Shop-telegram-Bot)
