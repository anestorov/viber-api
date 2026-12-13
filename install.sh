#!/usr/bin/env bash
# Installs Viber Desktop + the API on Ubuntu/Debian (22.04/24.04, Debian 12). Run as root.
set -euo pipefail

APP_USER=viber
APP_DIR=/opt/viber-api
SRC_DIR="$(cd "$(dirname "$0")" && pwd)"

apt-get update
apt-get install -y xvfb x11vnc openbox xdotool xclip imagemagick dbus-x11 \
  python3 python3-venv wget ca-certificates \
  libxcb-xinerama0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
  libxcb-render-util0 libxcb-xkb1 libxkbcommon-x11-0 libxcb-cursor0 libnss3 openssl
apt-get install -y libasound2t64 || apt-get install -y libasound2   # name differs by release

# Viber Desktop
wget -O /tmp/viber.deb https://download.cdn.viber.com/cdn/desktop/Linux/viber.deb
apt-get install -y /tmp/viber.deb

# Service user
id "$APP_USER" >/dev/null 2>&1 || useradd -m -s /bin/bash "$APP_USER"

# App + virtualenv
mkdir -p "$APP_DIR"
cp -r "$SRC_DIR/app" "$SRC_DIR/requirements.txt" "$APP_DIR/"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt"

if [ ! -f "$APP_DIR/.env" ]; then
  echo "API_TOKEN=$(openssl rand -hex 24)" > "$APP_DIR/.env"
  cat "$SRC_DIR/.env.example" | grep -v '^API_TOKEN' >> "$APP_DIR/.env"
fi
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
chmod 600 "$APP_DIR/.env"

# VNC password (VNC only listens on localhost; reach it through an SSH tunnel)
if [ ! -f /home/$APP_USER/.vnc/passwd ]; then
  sudo -u "$APP_USER" mkdir -p /home/$APP_USER/.vnc
  read -rsp "Choose a VNC password: " VNCPASS; echo
  sudo -u "$APP_USER" x11vnc -storepasswd "$VNCPASS" /home/$APP_USER/.vnc/passwd
fi

cp "$SRC_DIR"/systemd/*.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now viber-xvfb viber-wm viber-vnc viber-desktop viber-api

echo
echo "Done. API token: $(grep API_TOKEN $APP_DIR/.env | cut -d= -f2)"
echo "Next: log Viber in - see README (Step 2)."
