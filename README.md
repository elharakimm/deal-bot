# Deal Bot (Telegram wishlist price tracker)

> A Telegram bot that watches your Steam wishlist and pings you when a game is
> free, hits a **new all-time low**, or drops below your discount threshold.

:robot: **Try it:** [@elharakimm_bot](https://t.me/elharakimm_bot) on Telegram

:rocket: **Landing page:** [deal-bot-irgy97s6gvudrdl29xd8ty.streamlit.app](https://deal-bot-irgy97s6gvudrdl29xd8ty.streamlit.app/)

Built on the same public APIs as the [game-deals](../game-deals) project:

- Steam prices: `https://store.steampowered.com/api/appdetails`
- Steam search: `https://store.steampowered.com/api/storesearch`
- Epic giveaways: `https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions`

## Features

- `/add <game>` - search Steam and add a game (inline picker if ambiguous)
- `/list` - your wishlist with current prices and all-time-low badges
- `/remove` - remove a game
- `/check` - force an instant price check
- `/min_discount <pct>` - only alert about drops at/above this % (default 20)
- **Automatic checks at 09:00 and 18:00** + a check shortly after startup

Alerts:

- :trophy: new all-time-low price
- :gift: wishlisted game is free on Steam or Epic Games Store
- :moneybag: price dropped since the last check (at/above your threshold)

## Setup (one time)

1. **Create the bot** - open Telegram, message [@BotFather](https://t.me/BotFather):
   - `/newbot` -> pick a name and username -> copy the **token** it gives you.
2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
3. **Add the token**:
   ```bash
   copy config.example.json config.json
   ```
   then edit `config.json` and paste your token in `"bot_token"`.

## Run

```bash
python bot.py
```

Leave the terminal open (the bot keeps running and checking twice a day).
Open Telegram, find your bot by its username and send `/start`.

## How data is stored

- `data/wishlists.json` - created automatically. One wishlist per chat with
  last-seen prices, all-time lows and which Epic giveaways were already reported.
- `config.json` - your bot token (`store_path` is optional; leave it empty).

## Deploy on AWS Free Tier (12 months free, 24/7)

The bot must run on a machine that is always on. AWS Free Tier gives you a
`t3.micro`/`t2.micro` server for **12 months** (set a reminder to delete it
after ~11 months, or it costs ~$8-9/month).

### 1. Create the server (browser, ~10 min)

1. Sign in at <https://console.aws.amazon.com>.
2. Top right, pick a region near you (e.g. **EU Central / Frankfurt**).
3. **EC2 -> Launch instance**:
   - Name: `deal-bot`
   - AMI: **Ubuntu Server 24.04 LTS** (x86 / 64-bit)
   - Instance type: **t3.micro** (must say *Free tier eligible*)
   - Key pair: **Create new key pair** -> RSA -> `.pem` -> download
   - Networking: defaults. If SSH becomes unreachable after your IP changes,
     edit the security group and set SSH source to **Anywhere-IPv4**.
   - **Launch instance**, wait for *Running*, copy the **Public IPv4 address**.

### 2. From your PC - put the token in and upload

Add your @BotFather token to the local `config.json` first, so it goes along:

```json
{ "bot_token": "123456:ABC...", "store_path": "" }
```

Fix Windows private-key permissions (only needed once):

```powershell
icacls "C:\Users\elhar\Downloads\deal-bot-key.pem" /inheritance:r /grant:r "$($env:USERNAME):R"
```

Upload the folder and log in:

```powershell
scp -i "C:\Users\elhar\Downloads\deal-bot-key.pem" -r "deal-bot" ubuntu@<PUBLIC_IP>:~/deal-bot
ssh -i "C:\Users\elhar\Downloads\deal-bot-key.pem" ubuntu@<PUBLIC_IP>
```

### 3. On the server - one command

```bash
cd ~/deal-bot
sudo bash deploy/setup.sh
```

That installs everything and starts the bot as a service. Useful commands:

```bash
sudo systemctl status dealbot     # running?
sudo journalctl -u dealbot -f     # live logs
sudo systemctl restart dealbot    # restart
```

Then open Telegram on your phone, find your bot and send `/start`.

> **Known gotchas (both hit in testing):**
> - The bot needs `python-telegram-bot[job-queue]` (the daily schedule). The
>   setup script installs it; if you only run the base package, the bot stops
>   with `AttributeError: 'NoneType' object has no attribute 'run_daily'`.
> - Keep `store_path` empty in `config.json` - an empty string makes the bot
>   fall back to its default data folder. A non-empty value must be a
>   writeable path.

The bot needs **no open inbound ports** - it only connects out to the
Telegram API, so the default firewall works as-is.

### Hosting alternatives

- **Oracle Cloud Always Free** - the `setup.sh` works there too (Ubuntu).
- **Railway / Render / Fly.io** - push this folder, they run it in the cloud.
- **Raspberry Pi / old laptop** - same `setup.sh` works (Ubuntu).
- **Your own PC** - `py -3 bot.py`, but it must be on at 09:00 and 18:00.
