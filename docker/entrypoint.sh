#!/bin/bash
set -e
if [ "${#API_TOKEN}" -lt 16 ]; then
  echo "ERROR: set API_TOKEN (16+ chars) in .env" >&2; exit 1
fi
: "${VNC_PASSWORD:?set VNC_PASSWORD in .env}"
mkdir -p /home/viber/.vnc /home/viber/.ViberPC
x11vnc -storepasswd "$VNC_PASSWORD" /home/viber/.vnc/passwd >/dev/null
chown -R viber:viber /home/viber
rm -f /tmp/.X99-lock
exec /usr/bin/supervisord -n -c /etc/supervisor/supervisord.conf
