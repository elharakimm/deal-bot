#!/usr/bin/env bash
#
# Deal Bot - one-shot install for Ubuntu 22.04 / 24.04
# (built for Oracle Cloud Free Tier, works on any Ubuntu VPS or Raspberry Pi)
#
# Run on the server:   sudo bash deploy/setup.sh
#
# What it does:
#   1. installs Python + pip
#   2. copies the bot to /opt/dealbot
#   3. creates a virtualenv and installs dependencies
#   4. prepares config.json (keeps your token if it was uploaded)
#   5. installs a systemd service so the bot runs 24/7 and auto-restarts
#
set -euo pipefail

APP_DIR="/opt/dealbot"
SERVICE="dealbot"

if [ "$(id -u)" -ne 0 ]; then
    echo "ERROR: run with sudo. Example:  sudo bash deploy/setup.sh"
    exit 1
fi

echo "==> [1/5] Installing Python packages"
apt-get update -y
apt-get install -y python3 python3-venv python3-pip

echo "==> [2/5] Copying bot files to $APP_DIR"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$SCRIPT_DIR/../bot.py" ]; then
    SRC="$SCRIPT_DIR/.."
else
    SRC="$SCRIPT_DIR"
fi

mkdir -p "$APP_DIR"
cp "$SRC"/bot.py "$SRC"/tracker.py "$SRC"/storage.py \
   "$SRC"/requirements.txt "$SRC"/config.example.json "$APP_DIR"/
# bring the real config.json along if you set your token locally first
if [ -f "$SRC/config.json" ]; then
    cp "$SRC/config.json" "$APP_DIR/config.json"
fi

echo "==> [3/5] Creating virtualenv + installing requirements"
cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -r requirements.txt -q

echo "==> [4/5] Preparing config.json"
if [ ! -f "$APP_DIR/config.json" ]; then
    cp "$APP_DIR/config.example.json" "$APP_DIR/config.json"
    echo "    -> config.json created, still has the placeholder token."
fi

echo "==> [5/5] Installing systemd service"
cat > /etc/systemd/system/$SERVICE.service <<'EOF'
[Unit]
Description=Deal Bot - Telegram wishlist price tracker
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/dealbot
ExecStart=/opt/dealbot/.venv/bin/python /opt/dealbot/bot.py
Restart=always
RestartSec=10
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable $SERVICE

if grep -q "PASTE_YOUR_BOT_TOKEN_HERE" "$APP_DIR/config.json" 2>/dev/null; then
    echo
    echo "=============================================================="
    echo "  Bot token is still missing. On the server run:"
    echo "    sudo nano $APP_DIR/config.json"
    echo "  paste the token from @BotFather, then:"
    echo "    sudo systemctl restart $SERVICE"
    echo "=============================================================="
else
    systemctl restart $SERVICE
fi

echo
systemctl --no-pager status $SERVICE || true
echo
echo "Done. Handy commands:"
echo "  status : sudo systemctl status dealbot"
echo "  logs   : sudo journalctl -u dealbot -f"
echo "  restart: sudo systemctl restart dealbot"
