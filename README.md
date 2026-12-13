# Viber personal-account API

Runs **Viber Desktop** on a headless Linux server (virtual display), logged in
with your own account, and exposes an HTTP API that sends messages from it.

Viber has no official API for personal accounts (the official Bot API only
sends as a bot). This project drives the desktop app instead:
it opens `viber://chat?number=+...`, pastes the text, and presses Enter.

```
HTTPS client ──► Caddy (:443, optional) ──► FastAPI (:8000) ──► xdotool/xclip ──► Viber Desktop on Xvfb :99
                                                                                   ▲
                                                          you, via VNC over SSH ───┘ (only for login)
```

## Run with Docker (recommended)

Needs Docker Desktop (Windows/Mac) or Docker Engine (Linux).

```bash
cp .env.example .env      # then edit .env: set API_TOKEN and VNC_PASSWORD
docker compose up -d --build
```

Generate a strong token with `openssl rand -hex 32`.

### Log Viber in (one time)

1. Open http://localhost:6080/vnc.html in your browser, click **Connect**, enter `VNC_PASSWORD`.
   On a remote server, tunnel first: `ssh -L 6080:127.0.0.1:6080 user@server`.
2. Click through the Viber welcome screen until it shows a QR code.
3. On your phone: Viber → More → QR scanner → scan it. Accept the history sync.

The login is kept in the `viber-data` Docker volume, so it survives restarts and rebuilds.
Check it with `GET /status`: `"state": "connected"` means it's ready to send.

## HTTPS on a public server

All ports are bound to `127.0.0.1`. To call the API from other machines, turn on
the bundled HTTPS proxy: [Caddy](https://caddyserver.com), which gets and renews
a Let's Encrypt certificate by itself.

1. Point a DNS name (e.g. `viber-api.example.com`) at the server.
2. Open ports **80** and **443** in the server's firewall (80 is needed for the
   certificate challenge and redirects to HTTPS).
3. Add the name to `.env`:
   ```
   DOMAIN=viber-api.example.com
   ```
4. Start with the `https` profile:
   ```bash
   docker compose --profile https up -d --build
   ```
5. Test it:
   ```bash
   curl https://viber-api.example.com/status -H "Authorization: Bearer YOUR_TOKEN"
   ```

Without `--profile https` Caddy isn't started, so local use is unchanged.
Certificates are kept in the `caddy-data` volume. Caddy logs:
`docker compose logs -f caddy`.

**Only the API is published.** The VNC screen stays on localhost, because whoever
reaches it with the VNC password controls your Viber. Log in over an SSH tunnel
as shown above.

**Security:** over HTTPS the token is the only thing protecting your account.
Anyone who has it can message as you. Use a long random token, send it in the
`Authorization` header rather than `?token=` (query strings end up in logs and
browser history), and rotate it if it leaks: change `API_TOKEN` in `.env` and
run `docker compose up -d`.

## Run on a plain Linux server (no Docker)

`./install.sh` as root (Ubuntu 22.04/24.04, Debian 12) sets up the same stack with
systemd. To log in, tunnel with `ssh -L 5900:localhost:5900 -L 8000:localhost:8000 root@SERVER`
and use a VNC viewer on `localhost:5900`. Logs: `journalctl -u viber-api -u viber-desktop -f`.

For HTTPS without Docker, install Caddy from your distro and use this
`/etc/caddy/Caddyfile`:

```
viber-api.example.com {
	reverse_proxy 127.0.0.1:8000
}
```

## Send messages

```bash
curl -X POST https://viber-api.example.com/send \
  -H "Authorization: Bearer YOUR_TOKEN" -H "Content-Type: application/json" \
  -d '{"phone": "+359888123456", "text": "Здравей! 👋"}'
```

Locally (or through an SSH tunnel) use `http://localhost:8000` instead.

| Endpoint | Auth | Purpose |
|---|---|---|
| `POST /send` `{phone, text}` | yes | Send a text message. Phone in international format. |
| `GET /status` | yes | Connection status: `state` (`connected`, `offline`, `not_logged_in`, `not_running`), `logged_in`, `account`, `server_connections`. |
| `GET /screenshot` | yes | PNG of the virtual screen (login / debugging). |

Example `/status` response:

```json
{
  "state": "connected",
  "connected": true,
  "process_running": true,
  "window": true,
  "logged_in": true,
  "account": "+359888123456",
  "server_connections": 4
}
```

Messages are sent one at a time, at least `SEND_MIN_INTERVAL` seconds apart.

## Limitations & caveats

- **Not tested against a live Viber yet.** The first time, send to yourself and
  watch with VNC. If the message doesn't go out, raise `CHAT_OPEN_DELAY` in
  `.env` and run `docker compose up -d`.
- Recipients must be Viber users; you address them by phone number. `/send`
  can't yet tell when a number isn't on Viber, so check with `/screenshot`.
- Viber Desktop is x86_64-only. On ARM (Apple Silicon, Graviton) it runs
  emulated: slower, and may be unstable. On a Mac, turn on Docker Desktop's
  "Use Rosetta for x86_64/amd64 emulation".
- Text only (no images/files yet).
- Automating a personal account is against Viber's Terms of Service. Mass or
  fast sending can get the account restricted — keep volumes personal-scale.
- Your phone must stay registered; if you reinstall Viber on the phone, log in
  again (see "Log Viber in").

## Logs

```bash
docker compose logs -f            # everything
docker compose logs -f caddy      # HTTPS proxy only
```
