# How to run the Python FastAPI backend as an automatic service

This guide shows you how to set up the Money Machine backend as a systemd service
that starts automatically when your VPS boots.

## Option 1: Using the provided systemd unit (recommended)

### 1. Create the service file

```bash
sudo nano /etc/systemd/system/money-machine.service
```

Paste this content:

```ini
[Unit]
Description=Money Machine FastAPI Backend
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/money_machine
EnvironmentFile=/opt/money_machine/.env
ExecStart=/opt/money_machine/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --root-path /trading/api
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

**Important settings in this service:**
- `WorkingDirectory=/opt/money_machine` - your project directory
- `EnvironmentFile=/opt/money_machine/.env` - reads ROOT_PATH, UI_BASE_PATH, CORS, etc.
- `ExecStart` includes `--root-path /trading/api` - strips the prefix for nginx
- `Restart=always` - automatically restarts if the process crashes

### 2. Enable the service to start on boot

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now money-machine
```

### 3. Check the service status

```bash
sudo systemctl status money-machine
```

You should see something like:
```
● money-machine.service - Money Machine FastAPI Backend
   Active: active (running) since 2026-11-28 18:00:00 UTC; 5s ago
Main PID: 12345 (uvicorn)
   Tasks: 1 (limit: 4941)
   Memory: 55.2M
   CPU: 120ms
```

### 4. Test it works

```bash
# Health check (through nginx public URL)
curl -sS https://ids.diredawa.et/trading/api/health

# Should return JSON: {"ok": true, "database": true, ...}
```

### 5. View logs

```bash
# Real-time logs
sudo journalctl -u money-machine -f

# Recent logs only
sudo journalctl -u money-machine --no-pager -n 50
```

---

## Option 2: Manual uvicorn command (no systemd)

If you don't want to use systemd, you can run uvicorn directly:

```bash
cd /opt/money_machine
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --root-path /trading/api
```

**To make this persistent without systemd**, use a process manager like `pm2` or `supervisord`, or add it to your crontab `@reboot`:

```bash
# Add to crontab (runs at boot)
@reboot cd /opt/money_machine && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --root-path /trading/api >> /var/log/money-machine.log 2>&1
```

---

## Option 3: Using Docker (if you prefer containers)

If you have Docker installed, you can use the provided Docker files:

```bash
# Build and run with Docker Compose
cd /opt/money_machine
sudo docker compose -f docker-compose.prod.yml up -d --build
```

The `docker-compose.prod.yml` already includes:
- The FastAPI service with `--root-path /trading/api`
- Caddy for HTTPS/SSL (or you can use your existing nginx)
- Database, Telegram bot, and scheduler setup

---

## Verifying your deployment

After setting up the service, verify everything works:

```bash
# 1. Check the backend is running
sudo systemctl status money-machine

# 2. Test the health endpoint (via nginx)
curl -sS https://ids.diredawa.et/trading/api/health
# Expected: {"ok": true, "database": true, "scheduler": true,
#            "last_scan_at": "...", "scan_age_seconds": 12, ...}

# 3. Check the dashboard loads
curl -sS -o /dev/null -w "%{http_code}" https://ids.diredawa.et/trading/
# Expected: 200

# 4. Verify the main system still works
curl -sS -o /dev/null -w "main=%{http_code}\n" https://ids.diredawa.et/
# Expected: 200 (your port 3000 system)
```

---

## Heartbeat / watchdog

`Restart=always` only helps while the service manager is alive.  The health
endpoint now exposes `last_scan_at` and `scan_age_seconds`, and the repository
includes an external watchdog:

```bash
cd /opt/money_machine
.venv/bin/python scripts/watchdog.py \
  --url http://127.0.0.1:8000/health \
  --max-age 1800
```

Run it every five minutes with a systemd timer:

```ini
# /etc/systemd/system/money-machine-watchdog.service
[Unit]
Description=Money Machine scan heartbeat check

[Service]
Type=oneshot
WorkingDirectory=/opt/money_machine
ExecStart=/opt/money_machine/.venv/bin/python scripts/watchdog.py --max-age 1800
```

```ini
# /etc/systemd/system/money-machine-watchdog.timer
[Unit]
Description=Run the Money Machine watchdog every five minutes

[Timer]
OnBootSec=5min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now money-machine-watchdog.timer
```

The script exits non-zero when the API is unreachable, the scheduler is
stopped, or no scan has completed within the threshold.  Wire that exit code
into your existing alerting (for example, a systemd `OnFailure=` unit or your
monitoring agent).

---

## Common issues & fixes

| Problem | Fix |
|---|---|
| Service fails to start | Check `sudo systemctl status money-machine` for error details; ensure `/opt/money_machine/.env` exists and has correct values |
| 502 Bad Gateway from nginx | Ensure `ROOT_PATH=/trading/api` is set in `.env`; nginx config has the `/trading/api/` block; backend is running |
| Service restarts constantly | Check `sudo journalctl -u money-machine -error` for crash logs; ensure `.venv` path is correct |
| API returns 404 on `/trading/api/...` | Ensure `--root-path /trading/api` is in the ExecStart line; nginx config is correct |
| CORS errors from frontend | Add `http://127.0.0.1:5173` to `cors_origins` in `.env`; restart the service |

---

## Full service file example

Here's the complete service file content for `/etc/systemd/system/money-machine.service`:

```ini
[Unit]
Description=Money Machine FastAPI Backend
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/money_machine
EnvironmentFile=/opt/money_machine/.env
ExecStart=/opt/money_machine/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --root-path /trading/api
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

After creating this file:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now money-machine
sudo systemctl status money-machine
```

Your backend will now start automatically every time the VPS boots, and will restart automatically if it crashes.