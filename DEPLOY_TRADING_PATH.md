# Deploy the trading dashboard at `ids.diredawa.et/trading`

One VPS, one nginx, all existing systems untouched. The trading UI is a
separate frontend (Vite/React) that talks to a separate backend (Python
FastAPI) over REST + WebSocket/SSE.

## Final URL map

| Public URL | Goes to | What it is |
|---|---|---|
| `https://ids.diredawa.et/` | `127.0.0.1:3000` | Your main website (**unchanged**) |
| `https://ids.diredawa.et/api/` | `127.0.0.1:5000` | Existing Python API (**unchanged**) |
| `https://ids.diredawa.et/nodeapi/` | `127.0.0.1:5002` | Existing Node API (**unchanged**) |
| `https://ids.diredawa.et/fayda_id/` | `127.0.0.1:4000` | Existing Fayda system (**unchanged**) |
| `https://ids.diredawa.et/id-search/` | `127.0.0.1:3001` | Existing ID search (**unchanged**) |
| `https://ids.diredawa.et/trading/` | `/var/www/trading` | **React dashboard (static)** |
| `https://ids.diredawa.et/trading/api/*` | `127.0.0.1:8000/*` | **FastAPI backend (prefix stripped)** |
| `wss://ids.diredawa.et/trading/api/ws/prices` | `127.0.0.1:8000/ws/prices` | **Live prices WebSocket** |

## Why the old config failed

1. `location /trading { proxy_pass http://0.0.0.0:8000; }` sent the dashboard
   URL to the Python app, but FastAPI serves the React build at `/ui/`, not at
   `/trading`. The SPA is a static build; nginx should serve it.
2. `location /trading/api { proxy_pass http://localhost:8000; }` forwarded the
   path **unchanged** (`/trading/api/health`), while FastAPI expects `/health`.
   There was no trailing `/` on the location/proxy_pass, so the prefix was not
   stripped.
3. The React app called absolute paths (`/auth/providers`, `/api/v1/me`). On
   `ids.diredawa.et` those hit `location /api/` → **your other Python system on
   port 5000**, so login and dashboard data always failed.

The fix has three parts: build the SPA with base `/trading/`, point its API
base at `/trading/api`, and strip that prefix in nginx.

## What changed in this repo

Frontend:

- `web/vite.config.ts` – build base `/trading/`; dev proxy
  `/trading/api/*` → `127.0.0.1:8000/*`.
- `web/src/lib/config.ts` (new) – `APP_BASE`, `API_BASE`, `apiUrl()`,
  `wsUrl()`, `assetUrl()`.
- `web/src/lib/api.ts` – every REST call now goes through `apiUrl()`.
- `web/src/lib/hooks.ts` – WebSocket token + `/ws/prices` use `apiUrl()` /
  `wsUrl()`.
- `web/src/App.tsx` – router basename follows the deployment path.
- `web/src/pages/CommandCenterPage.tsx` – SSE uses `apiUrl()`.
- `web/src/components/TradingViewChart.tsx` – SSE uses `apiUrl()`.
- `web/src/components/shell.tsx`, `LoginPage.tsx`, `DiagnosticsPage.tsx` –
  icons and legacy/API links use the same helpers.
- `web/index.html`, `web/public/site.webmanifest` – assets relative to
  `/trading/`.

Backend:

- `app/config.py` – new `ROOT_PATH` and `UI_BASE_PATH` settings.
- `run.py` – passes `ROOT_PATH` to uvicorn (`--root-path` when run as a
  service) so `/trading/api/docs` and `/openapi.json` resolve correctly.
- `app/routers/auth.py` – login redirects and Google callback honour
  `UI_BASE_PATH` / `ROOT_PATH`.

Nginx:

- `nginx-reverse-proxy.conf` – your original locations are preserved; the
  broken `/trading` blocks were replaced by the static + API pair.

## Step 1 – Build the frontend

On your PC (or on the VPS):

```bash
cd web
npm ci
npm run build
```

`web/dist/index.html` must reference `/trading/assets/...`. Verify:

```bash
grep -o '/trading/assets/[^"]*' web/dist/index.html
```

## Step 2 – Upload the static build

```bash
sudo mkdir -p /var/www/trading
sudo rsync -a --delete web/dist/ /var/www/trading/
sudo chown -R www-data:www-data /var/www/trading    # Debian/Ubuntu nginx user
```

With `scp` instead of `rsync`:

```bash
scp -r web/dist/* root@38.247.141.187:/var/www/trading/
```

Check: `/var/www/trading/index.html` exists.

## Step 3 – Backend environment (`.env`)

Add/update these values in the backend `.env`:

```env
HOST=127.0.0.1
PORT=8000
ROOT_PATH=/trading/api
UI_BASE_PATH=/trading
TRUST_PROXY_HEADERS=true
PUBLIC_BASE_URL=https://ids.diredawa.et/trading/api

# Only if you use Google login:
GOOGLE_REDIRECT_URI=https://ids.diredawa.et/trading/api/auth/google/callback
```

- `ROOT_PATH` is public-URL metadata for FastAPI docs/OpenAPI. `run.py` passes
  it to uvicorn; when you launch uvicorn directly, pass
  `--root-path /trading/api` (the service below does). nginx strips the prefix,
  so routing keeps working either way.
- `UI_BASE_PATH=/trading` makes post-login/OAuth redirects land on the React
  app, not on `/ui/`.
- **Do not set `CORS_ORIGINS`** – the frontend and API share one origin.
- Keep `TRUST_PROXY_HEADERS=true` so rate limiting sees real client IPs.

## Step 4 – Run the backend as a service

Create `/etc/systemd/system/money-machine.service`:

```ini
[Unit]
Description=Money Machine FastAPI backend
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/administrator/test
EnvironmentFile=/administrator/test/.env
ExecStart=/administrator/test/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --root-path /trading/api
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Keep `--workers 1`: the app runs an in-process APScheduler; multiple workers
would duplicate scan/backtest/backup jobs.

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now money-machine
sudo systemctl status money-machine
```
To check if it's working after reboot
The service will automatically start on VPS boot. You can test immediately with the curl commands above. If the service isn't starting, check:
sudo journalctl -u money-machine -error
# for error logs 
Quick check before nginx:

```bash
curl -sS http://127.0.0.1:8000/health
```

## Step 5 – Replace the nginx config

**Important:** replace the file that already contains your
`ids.diredawa.et` server block. Adding a second enabled file with the same
`server_name` causes "conflicting server name" and random routing.

```bash
# 1. Back up the existing file (find it first)
ls /etc/nginx/sites-enabled/
sudo cp /etc/nginx/sites-available/<your-current-file> \
        /root/<your-current-file>.bak.$(date +%F)

# 2. Install the new config
sudo cp nginx-reverse-proxy.conf /etc/nginx/sites-available/ids.diredawa.et
sudo ln -sf /etc/nginx/sites-available/ids.diredawa.et \
            /etc/nginx/sites-enabled/ids.diredawa.et

# 3. Remove/disable any other enabled file that serves ids.diredawa.et
#    (keep this one)

# 4. Test and reload
sudo nginx -t
sudo systemctl reload nginx
```

The `map $http_upgrade $connection_upgrade` block works in
`sites-available` because that file is included inside nginx's `http {}`
context.

## Step 6 – Verify

```bash
# Backend through nginx (public endpoint)
curl -sS https://ids.diredawa.et/trading/api/health

# Dashboard HTML
curl -sS -o /dev/null -w '%{http_code}\n' https://ids.diredawa.et/trading/

# Authenticated API (note the doubled /api: public prefix + backend route)
curl -sS -u admin:'YOUR_PASSWORD' \
     https://ids.diredawa.et/trading/api/api/v1/me

# Existing systems must still answer
curl -sS -o /dev/null -w 'main=%{http_code}\n' https://ids.diredawa.et/
curl -sS -o /dev/null -w 'api5000=%{http_code}\n' https://ids.diredawa.et/api/
```

In a browser:

1. Open `https://ids.diredawa.et/trading/` – login page loads with no 404s in
   DevTools → Network.
2. Sign in. `GET /trading/api/auth/providers` and `/trading/api/api/v1/me`
   return 200.
3. Open **Live Prices** – DevTools → Network → WS shows
   `wss://ids.diredawa.et/trading/api/ws/prices` connected.
4. Open **Command Center** – `EventSource` to
   `/trading/api/api/advanced/stream` stays open and the status badge shows
   live.

## Local development

```bash
cd web
npm run dev
# open http://127.0.0.1:5173/trading/
```

Vite proxies `/trading/api/*` to `http://127.0.0.1:8000/*`, so the same code
works in dev and production. Start the backend first:

```bash
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `/trading/` returns 404 | `index.html` missing in `/var/www/trading/` or wrong `root`; run `nginx -t` and check the path |
| Blank page, `/trading/assets/*` 404 | Old build copied; rebuild with `npm run build` (base is `/trading/`) |
| `/trading/api/health` 502 | uvicorn not running or not on 127.0.0.1:8000 (`systemctl status money-machine`) |
| Login works but every call 401 | cookie not sent; confirm `X-Forwarded-Proto https` is set (it is) and you use `https://`, not `http://` |
| Requests hit the wrong backend | another enabled nginx file also declares `ids.diredawa.et`; disable it |
| WebSocket closes immediately | missing `Upgrade`/`Connection` headers (already in config) or expired token; reload after signing in |
| SSE reconnects constantly | `proxy_buffering off` + long `proxy_read_timeout` are already set; check that no other proxy sits in front |
| Google login redirects to `/ui/` | set `UI_BASE_PATH=/trading` and `GOOGLE_REDIRECT_URI=https://ids.diredawa.et/trading/api/auth/google/callback`, then restart |
| Telegram "Bot domain invalid" | register the domain with BotFather (`/setdomain`) and use `https://ids.diredawa.et` |

## Notes

- `https://ids.diredawa.et/trading/api/docs` is the API docs page; it loads
  `/trading/api/openapi.json` thanks to `ROOT_PATH`.
- The React app is fully independent of the Python process: nginx serves the
  files, and the browser talks to FastAPI only through `/trading/api/...`.
- If you later move the API to another hostname, set
  `VITE_API_BASE_URL=https://api.example.com` before `npm run build`; no code
  changes are needed.
