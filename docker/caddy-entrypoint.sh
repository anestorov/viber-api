#!/bin/sh
# Starts Caddy for the "https" compose profile.
set -e

if [ -z "$DOMAIN" ]; then
  echo "set DOMAIN in .env" >&2
  exit 1
fi

export VNC_WEB_USER="${VNC_WEB_USER:-viber}"
if [ -n "$VNC_WEB_PASSWORD" ]; then
  if [ "${#VNC_WEB_PASSWORD}" -lt 12 ]; then
    echo "VNC_WEB_PASSWORD must be at least 12 characters" >&2
    exit 1
  fi
  VNC_WEB_HASH="$(caddy hash-password --plaintext "$VNC_WEB_PASSWORD")"
  echo "Browser VNC: https://$DOMAIN/vnc (user: $VNC_WEB_USER)"
else
  # No password set: lock /vnc/ with a random password nobody knows.
  VNC_WEB_HASH="$(caddy hash-password --plaintext "$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')")"
  echo "Browser VNC is off (set VNC_WEB_PASSWORD in .env to turn it on)"
fi
export VNC_WEB_HASH
unset VNC_WEB_PASSWORD

exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
