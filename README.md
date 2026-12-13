# Viber personal-account API

Runs **Viber Desktop** on a headless Linux server (virtual display), logged in
with your own account, and exposes an HTTP API that sends messages from it.

Viber has no official API for personal accounts (the official Bot API only
sends as a bot). This project drives the desktop app instead:
it opens `viber://chat?number=+...`, pastes the text, and presses Enter.

```
HTTP client ──► FastAPI (127.0.0.1:8000) ──► xdotool/xclip ──► Viber Desktop on Xvfb :99
                                                               ▲
                                      you, via VNC over SSH ───┘ (only for login)
```

## Run with Docker (recommended)

Needs Docker Desktop (Windows/Mac) or Docker Engine (Linux).

```bash
cp .env.example .env      # then edit .env: set API_TOKEN and VNC_PASSWORD
docker compose up -d --build
```

### Log Viber in (one time)

1. Open http://localhost:6080/vnc.html in your browser, click **Connect**, enter `VNC_PASSWORD`.
2. Click through the Viber welcome screen until it shows a QR code.
3. On your phone: Viber → More → QR scanner → scan it. Accept the history sync.

The login is kept in the `viber-data` Docker volume, so it survives restarts and rebuilds.

## Run on a plain Linux server (no Docker)

`./install.sh` as root (Ubuntu 22.04/24.04, Debian 12) sets up the same stack with
systemd. To log in, tunnel with `ssh -L 5900:localhost:5900 -L 8000:localhost:8000 root@SERVER`
and use a VNC viewer on `localhost:5900`. Logs: `journalctl -u viber-api -u viber-desktop -f`.

## Step 3 – Send messages

```bash
curl -X POST http://localhost:8000/send \
  -H "Authorization: Bearer YOUR_TOKEN" -H "Content-Type: application/json" \
  -d '{"phone": "+359888123456", "text": "Здравей! 👋"}'
```

| Endpoint | Auth | Purpose |
|---|---|---|
| `POST /send` `{phone, text}` | yes | Send a text message. Phone in international format. |
| `GET /screenshot` | yes | PNG of the virtual screen (login / debugging). |
| `GET /health` | no | `{"viber_window": true}` when Viber is running. |

Messages are sent one at a time, at least `SEND_MIN_INTERVAL` seconds apart.

## Exposing the API

Ports are bound to `127.0.0.1` only. To call it from elsewhere, put it behind a
reverse proxy with HTTPS (e.g. Caddy: `reverse_proxy 127.0.0.1:8000`) or use an
SSH tunnel / VPN. Keep the token secret: it lets anyone message as you.

## Limitations & caveats

- **Not tested against a live Viber yet.** The first time, send to yourself and
  watch with VNC. If the message doesn't go out, raise `CHAT_OPEN_DELAY` in
  `.env` and run `docker compose up -d`.
- Recipients must be Viber users; you address them by phone number.
- On Apple Silicon Macs Viber runs under x86 emulation: slower, and may be unstable.
- Text only (no images/files yet).
- Automating a personal account is against Viber's Terms of Service. Mass or
  fast sending can get the account restricted — keep volumes personal-scale.
- Your phone must stay registered; if you reinstall Viber on the phone, redo Step 2.

## Logs

```bash
docker compose logs -f
```
