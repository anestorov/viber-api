# Viber personal-account API

Runs **Viber Desktop** on a headless Linux machine (virtual display), logged in
with your own account, and exposes an HTTP API that sends messages from it.

Viber has no official API for personal accounts (the official Bot API only
sends as a bot). This project drives the desktop app instead:
it opens `viber://chat?number=+...`, pastes the text, and presses Enter.

```
API client ──HTTPS──► Caddy (:443) ──► FastAPI (:8000) ──► xdotool/xclip ──► Viber Desktop on Xvfb :99
                        │                                                     ▲
you, in a browser ──────┴── /vnc/ (2 passwords) ──► noVNC (:6080) ────────────┘ (only to log in)
```

## Ports

| Port | What | Reachable from |
|---|---|---|
| 443 | HTTPS: the API, and browser VNC at `/vnc` | the internet, server only (`--profile https`) |
| 80 | Let's Encrypt challenge, redirects to 443 | the internet, server only (`--profile https`) |
| 8000 | API over plain HTTP | `127.0.0.1` only |
| 6080 | VNC in the browser (noVNC): `/vnc.html` | `127.0.0.1` only (Caddy proxies it at `/vnc`) |
| 5900 | VNC for a VNC app (optional) | `127.0.0.1` only, use an SSH tunnel |

On a server, open only **22, 80 and 443** in the firewall. Never open 6080 or
5900 directly: VNC controls your logged-in Viber, and its password is only 8
characters long.

## Deploy to a server (Docker)

Any **x86_64** Linux VPS with at least **2 GB RAM** (Viber has no ARM build),
e.g. AWS Lightsail 2 GB, Ubuntu 24.04.

1. **Firewall:** allow 22, 80, 443. Give the server a static IP.
2. **Install Docker:**
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER    # then log out and back in
   ```
3. **Get the code and configure it:**
   ```bash
   git clone https://github.com/anestorov/viber-api.git && cd viber-api
   cp .env.example .env
   openssl rand -hex 32             # use this as API_TOKEN
   nano .env
   ```
   Set `API_TOKEN`, `VNC_PASSWORD`, `DOMAIN` and, for browser VNC over HTTPS,
   `VNC_WEB_PASSWORD` (12+ characters). With no domain of your own, use
   the free [sslip.io](https://sslip.io) name for the server's IP, e.g.
   `DOMAIN=13.53.122.34.sslip.io`. It resolves to that IP and gets a normal,
   trusted certificate. With your own domain, point an `A` record at the IP.
4. **Start it** (the `https` profile adds Caddy):
   ```bash
   docker compose --profile https up -d --build
   docker compose logs -f caddy     # wait for "certificate obtained successfully"
   ```
5. **Log Viber in (one time).**
   1. Open **https://DOMAIN/vnc**. Sign in with `VNC_WEB_USER` (default `viber`)
      and `VNC_WEB_PASSWORD`, then click **Connect** and enter `VNC_PASSWORD`.

      Without `VNC_WEB_PASSWORD`, `/vnc` stays locked; use an SSH tunnel
      instead: `ssh -L 6080:127.0.0.1:6080 user@SERVER_IP`, then
      http://localhost:6080/vnc.html.
   2. Click through the Viber welcome screen until it shows a QR code.
   3. On your phone: Viber → More → QR scanner → scan it. Accept the history sync.

   After logging in you can remove `VNC_WEB_PASSWORD` from `.env` and run
   `docker compose --profile https up -d` to lock `/vnc` again.

   Don't keep the same account logged in on another Viber Desktop (e.g. a local
   copy of this project) at the same time.
6. **Test:**
   ```bash
   curl https://DOMAIN/status -H "Authorization: Bearer YOUR_TOKEN"
   ```
   `"state": "connected"` means it's ready. Then send one message to yourself.

The Viber login is kept in the `viber-data` volume and certificates in
`caddy-data`, so both survive restarts and rebuilds.

To update later: `git pull && docker compose --profile https up -d --build`.

## Run locally (Docker Desktop, for testing)

```bash
cp .env.example .env      # set API_TOKEN and VNC_PASSWORD; leave DOMAIN out
docker compose up -d --build
```

Log in at http://localhost:6080/vnc.html (no tunnel needed), then call the API
at `http://localhost:8000`. On Apple Silicon, Viber runs under x86 emulation:
turn on Docker Desktop → Settings → General → "Use Rosetta for x86_64/amd64
emulation".

## Run on a plain Linux server (no Docker)

`./install.sh` as root (Ubuntu 22.04/24.04, Debian 12) sets up the same stack with
systemd. To log in, tunnel with `ssh -L 5900:127.0.0.1:5900 root@SERVER_IP` and
connect a VNC app to `localhost:5900`. Logs:
`journalctl -u viber-api -u viber-desktop -f`.

For HTTPS, install Caddy from your distro and use this `/etc/caddy/Caddyfile`:

```
viber-api.example.com {
	reverse_proxy 127.0.0.1:8000
}
```

## API

All endpoints need the token: `Authorization: Bearer YOUR_TOKEN`.

| Endpoint | Purpose |
|---|---|
| `POST /send` `{phone, text}` | Send a text message. Phone in international format. |
| `GET /status` | Whether Viber is running, logged in and connected. |
| `GET /screenshot` | PNG of the virtual screen (debugging). |

```bash
curl -X POST https://DOMAIN/send \
  -H "Authorization: Bearer YOUR_TOKEN" -H "Content-Type: application/json" \
  -d '{"phone": "+359888123456", "text": "Здравей! 👋"}'
```

Locally, use `http://localhost:8000` instead of `https://DOMAIN`.

`/status` response:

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

`state` is `connected`, `offline` (running and logged in, but no connection to
Viber's servers), `not_logged_in` or `not_running`.

Messages are sent one at a time, at least `SEND_MIN_INTERVAL` seconds apart.

## Security

- The token is the only thing protecting the API. Anyone who has it can message
  as you. Use a long random one and send it in the `Authorization` header, not
  as `?token=` (query strings end up in logs and browser history).
- To rotate it: change `API_TOKEN` in `.env`, then run
  `docker compose --profile https up -d`.
- Browser VNC at `/vnc` is behind two passwords (`VNC_WEB_PASSWORD`, then
  `VNC_PASSWORD`). Use a long, unique `VNC_WEB_PASSWORD`, and leave it empty
  when you don't need VNC.
- Expect requests from internet scanners in the Caddy log (WordPress paths,
  `/.env`, etc.) soon after the certificate is issued: new certificates are
  public. They get a redirect or a 401 and can be ignored.

## Limitations & caveats

- **Not tested much against a live Viber yet.** The first time, send to yourself
  and watch over VNC. If the message doesn't go out, raise `CHAT_OPEN_DELAY` in
  `.env` and restart.
- Recipients must be Viber users; you address them by phone number. `/send`
  can't yet tell when a number isn't on Viber, so check with `/screenshot`.
- Text only (no images, files, groups or polls yet).
- Automating a personal account is against Viber's Terms of Service. Mass or
  fast sending can get the account restricted — keep volumes personal-scale.
- Your phone must stay registered; if you reinstall Viber on the phone, log in
  again (step 5).

## Logs

```bash
docker compose logs -f viber      # Viber and the API
docker compose logs -f caddy      # HTTPS proxy
```
