# Server & Python Management Handbook
For the Money Machine (and similar Python services) on a Linux host
Tip: Save this file as SERVER_MANUAL.md in your project root and keep it under version control.

## 📁 Project Layout (example)

```
/home/youruser/money_machine/
├── .venv                      # Python virtual environment
├── app/                       # Python package
│   ├── __init__.py
│   ├── main.py                # entry point: uvicorn app.main:app
│   ├── config.py
│   ├── models.py
│   ├── services/              # business logic
│   ├── routers/               # FastAPI routes
│   └── ...
├── data/                      # SQLite database + journals
│   └── money_machine.db
├── .env                       # environment variables (never commit!)
├── scripts/                   # optional helper scripts
│   └── backup_db.py
├── scripts/systemd/           # systemd unit files
│   └── money-machine.service
├── README.md
└── SERVER_MANUAL.md           # ← this file
```

## 🛠️ 1.  Service Management (systemd)

| Action | Command | Description |
|--------|---------|-------------|
| Enable at boot | `sudo systemctl enable money-machine` | Starts the service automatically on reboot |
| Start now | `sudo systemctl start money-machine` | Launch the service immediately |
| Stop | `sudo systemctl stop money-machine` | Gracefully stop the process |
| Restart (after code change) | `sudo systemctl restart money-machine` | Stop + start (uses `Restart=always` from the unit file) |
| Disable auto‑start | `sudo systemctl disable money-machine` | Remove the symlink, service won't start on boot |
| Show status | `sudo systemctl status money-machine` | PID, memory, last log lines, "active (running)" / "inactive" / "failed" |
| View live logs | `sudo journalctl -u money-machine -f` | Tail the journal; press `Ctrl‑C` to exit |
| Show last N logs | `sudo journalctl -u money-machine -n 50` | Last 50 journal entries |
| List all enabled services | `systemctl list-units --type=service --state=enabled` | See what else auto-starts |

### Customise the service

Edit `/etc/systemd/system/money-machine.service` (as root) and adjust:

| Directive | What it does | Typical value |
|-----------|-------------|---------------|
| `WorkingDirectory` | Folder where the app lives | `/home/youruser/money_machine` |
| `EnvironmentFile` | Path to .env so systemd exports those vars | `/home/youruser/money_machine/.env` |
| `ExecStart` | Command that actually starts the app | `/home/youruser/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| `User / Group` | Run as a non‑root user for security | `administrator` or a dedicated `money-machine` user |
| `Restart / RestartSec` | How the service recovers from crashes | `always` / `10` (seconds) |

**After any change:**
```bash
sudo systemctl daemon-reload   # reload unit files
sudo systemctl restart money-machine   # apply changes
```

## 🐍 2.  Python / Virtual‑Environment Care

| Task | Command | Notes |
|------|---------|-------|
| Create / recreate a venv | `python3 -m venv .venv` | Then `source .venv/bin/activate` |
| Activate the venv | `source .venv/bin/activate` | Needed for the commands below |
| Install / update deps | `pip install -r requirements.txt` | Keep `requirements.txt` in sync |
| Upgrade pip | `pip install --upgrade pip` | Prevents compatibility issues |
| List installed packages | `pip list` | Helpful for auditing |
| Run the app manually | `source .venv/bin/activate && uvicorn app.main:app --host 0.0.0.0 --port 8000` | Use for quick tests or if you don't use systemd |
| Check Python version | `python --version` | Ensure it matches what the app expects (e.g., 3.12) |
| Run a one‑off script | `source .venv/bin/activate && python script/backup_db.py` | Useful for ad‑hoc tasks |

## 🗄️ 3.  SQLite Database Care (Money Machine)

The app uses SQLite; the following commands keep it healthy.

| Task | Command | Why |
|------|---------|-----|
| Integrity check | `sqlite3 money_machine.db "PRAGMA integrity_check;"` | Returns `ok` if the file is healthy |
| Quick check | `sqlite3 money_machine.db "PRAGMA quick_check;"` | Faster, catches major page corruption |
| Enable WAL mode (highly recommended) | `sqlite3 money_machine.db "PRAGMA journal_mode=WAL;"` | Reduces corruption risk from concurrent writes / unclean shutdowns |
| Set synchronous mode | `sqlite3 money_machine.db "PRAGMA synchronous=NORMAL;"` | Balances speed & safety |
| Checkpoint WAL | `sqlite3 money_machine.db "PRAGMA wal_checkpoint(TRUNCATE);"` | Frees the WAL file, keeps DB size small |
| Recover corrupted data (if `integrity_check` fails) | `sqlite3 money_machine.db ".recover"` | Writes a `recovered.db` with readable records; then `mv recovered.db money_machine.db` |
| Backup the DB | `cp money_machine.db money_machine.db.backup` | Keep a snapshot before upgrades or restores |
| Restore from backup | `mv money_machine.db.backup money_machine.db` | Use after a failed recovery |
| Vacuum / optimize | `sqlite3 money_machine.db "VACUUM;"` | Defragments the file, can shrink size (takes a lock, so stop the service first) |

### Recommended one‑liner sequence (run while the service is stopped)

```bash
sudo systemctl stop money-machine
sqlite3 money_machine.db "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; VACUUM;"
sudo systemctl start money-machine
```

## 🔍 4.  Process & Port Diagnostics

| Goal | Command | Output you expect |
|------|---------|-------------------|
| Show all Python processes | `ps aux | grep python` | List of Python processes |
| Find which PID owns a port | `ss -tlnp | grep :8000` | PID and connection details |
| Kill a specific PID | `kill -9 12345` | Force‑kill (use `kill -15` for graceful shutdown first) |
| Kill all Python processes for this project | `pkill -f "python your_script.py"` | Convenient if you have several workers |
| Check port is free after kill | `ss -tlnp | grep :8000` | Should return nothing |
| Test the listening port | `curl -s http://127.0.0.1:8000/health` | Should JSON‑ify `{"ok":true,...}` if the app is up |

### Quick one‑liner to kill anything on port 8000 and restart

```bash
# 1. Kill anything on 8000
fuser -k 8000/tcp
# 2. Wait a moment
sleep 1
# 3. Restart via systemd (or manually)
sudo systemctl restart money-machine
# 4. Verify
curl -s http://127.0.0.1:8000/health
```

## 🛡️ 5.  Firewall & Security Basics

| Task | Command | Purpose |
|------|---------|---------|
| Allow HTTP (80) & HTTPS (443) | `sudo ufw allow 80/tcp; sudo ufw allow 443/tcp` | If you use a reverse proxy (nginx/caddy) |
| Allow the app port (8000) | `sudo ufw allow 8000/tcp` | If you expose the app directly (not recommended for prod) |
| Deny everything else | `sudo ufw default deny incoming` | Lock‑down the server |
| Enable UFW | `sudo ufw enable` | Activate the firewall |
| Check status | `sudo ufw status numbered` | List rules with numbers for easy removal |

**Best practice:** Put the app behind a reverse proxy (nginx or Caddy) and only open ports 80/443. Keep port 8000 inaccessible from the outside.

## 📦 6.  Backup & Restore Procedure

1. **Stop the service** (prevents writes while copying)
   ```bash
   sudo systemctl stop money-machine
   ```
2. **Copy the database**
   ```bash
   cp /home/youruser/money_machine/data/money_machine.db /home/youruser/backups/money_machine_$(date +%F).db
   ```
3. **(Optional) Compress**
   ```bash
   gzip /home/youruser/backups/money_machine_$(date +%F).db
   ```
4. **Start the service again**
   ```bash
   sudo systemctl start money-machine
   ```
5. **Retention** – keep at least the last 7 daily backups, rotate weekly/monthly.

**Automation tip:** Add a cron job or systemd timer that runs the three commands above daily/weekly.

## 🆘 7.  Troubleshooting Quick‑Reference

| Symptom | Likely cause | Fix |
|---------|-------------|-----|
| `journalctl` shows **Failed to start money-machine** | ExecStart path wrong, venv missing, or `.env` has bad syntax | Verify `WorkingDirectory`, `EnvironmentFile`, `ExecStart`; `systemctl status` gives detailed error |
| `curl -s http://127.0.0.1:8000/health` returns **502 Bad Gateway** (behind nginx) | nginx not running or mis‑configured | `sudo systemctl status nginx`; check `/etc/nginx/sites-enabled/money-machine` |
| `sqlite3 …​ "database disk image is malformed"` | DB corruption (see §3) | Run the integrity check + recovery steps |
| Service repeatedly crashes (restarts every 10 s) | Unhandled exception in code, missing deps, or memory leak | `sudo journalctl -u money-machine -e` to see the last error; update code, `pip install -r requirements.txt` |
| Service won't start on boot | `systemctl is-enabled money-machine` returns `disabled` | `sudo systemctl enable money-machine` |
| High CPU / memory usage | Possible infinite loop or memory‑leaking library | Check recent code changes, `top` or `htop`, restart after fix |

## 📌 8.  Quick Copy‑Paste Cheat‑Sheet (save as `~/.bash_aliases` or keep in the manual)

```bash
# ---- Service -------------------------------------------------
alias msstart='sudo systemctl start money-machine'
alias msstop='sudo systemctl stop money-machine'
alias msrestart='sudo systemctl restart money-machine'
alias msenable='sudo systemctl enable money-machine'
alias msstatus='sudo systemctl status money-machine'
alias mjs='sudo journalctl -u money-machine -f'

# ---- Python / venv -------------------------------------------
alias venv='source .venv/bin/activate'
alias pipup='pip install --upgrade pip'
alias req='pip install -r requirements.txt'

# ---- SQLite ---------------------------------------------------
alias sqcheck='sqlite3 money_machine.db "PRAGMA integrity_check;"'
alias sqwal='sqlite3 money_machine.db "PRAGMA journal_mode=WAL;"'
alias sqvacuum='sudo systemctl stop money-machine && sqlite3 money_machine.db "VACUUM;" && sudo systemctl start money-machine'

# ---- Port & process -------------------------------------------
alias ports8000='ss -tlnp | grep :8000'
alias curlhealth='curl -s http://127.0.0.1:8000/health'
alias killport8000='fuser -k 8000/tcp'

# ---- Backup ---------------------------------------------------
alias mabackup='sudo systemctl stop money-machine && cp data/money_machine.db backups/money_machine_$(date +%F).db && sudo systemctl start money-machine'
```

*(Add these lines to `~/.bash_aliases` and source `~/.bash_aliases` in your `~/.bashrc.)*

## 🎯  Quick “Copy‑Paste” Installation (one‑liner)

# 1. Drop the service file

```bash
sudo tee /etc/systemd/system/money-machine.service > /dev/null <<'EOF'
[Unit]
Description=Money Machine — Python trading bot (FastAPI + APScheduler)
After=network.target

[Service]
WorkingDirectory=/home/youruser/money_machine
Environment=PATH=/home/youruser/.venv/bin:$PATH
EnvironmentFile=/home/youruser/money_machine/.env
ExecStart=/home/youruser/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=10
User=youruser
Group=youruser
StandardOutput=journal
StandardError=journal
TimeoutStartSec=30

[Install]
WantedBy=multi-user.target
EOF

# 2. Enable + start
sudo systemctl daemon-reload
sudo systemctl enable money-machine
sudo systemctl start money-machine

# 3. Verify
curl -s http://127.0.0.1:8000/health

Replace youruser with the actual system user, adjust the WorkingDirectory / EnvironmentFile if your folder layout differs, and you're ready to go.

## 10. Upload & Configure on a New VPS

After obtaining a new server, follow these steps to get the Money Machine running:

### 1. Upload project files

```bash
# From your development machine via SCP
scp -r /local/path/to/money_machine user@your_vps_ip:/home/youruser/

# Or clone via Git
git clone https://github.com/yourorg/money-machine.git /home/youruser/money_machine
```

### 2. Set up directory permissions

```bash
sudo chown -R youruser:youruser /home/youruser/money_machine
sudo chmod -R 755 /home/youruser/money_machine
```

### 3. Configure environment variables

```bash
cp /home/youruser/money_machine/.env.example /home/youruser/money_machine/.env
nano /home/youruser/money_machine/.env
# Set DATABASE_URL, SECRET_KEY, and other required variables
```

### 4. Install Python dependencies

```bash
# Using the system venv
sudo -u youruser bash -c 'source /home/youruser/.venv/bin/activate && pip install -r /home/youruser/money_machine/requirements.txt'

# Or create a fresh venv
python3 -m venv /home/youruser/.venv
source /home/youruser/.venv/bin/activate
pip install -r /home/youruser/money_machine/requirements.txt
```

### 5. Adjust the systemd service file

Edit `/etc/systemd/system/money-machine.service` to match your paths:

```ini
[Unit]
Description=Money Machine — Python trading bot (FastAPI + APScheduler)
After=network.target

[Service]
WorkingDirectory=/home/youruser/money_machine
Environment=PATH=/home/youruser/.venv/bin:$PATH
EnvironmentFile=/home/youruser/money_machine/.env
ExecStart=/home/youruser/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=10
User=youruser
Group=youruser
StandardOutput=journal
StandardError=journal
TimeoutStartSec=30

[Install]
WantedBy=multi-user.target
```

Then reload and enable the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable money-machine
```

### 6. Start the service and verify

```bash
sudo systemctl start money-machine
curl -s http://127.0.0.1:8000/health
# Should return OK if the app is running
```

### 7. Firewall configuration (if not already set)

```bash
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
# Uncomment if you need to expose the app port directly (not recommended for prod)
# sudo ufw allow 8000/tcp
sudo ufw enable
```

### 8. Final checks

- `systemctl status money-machine` should show **active (running)**
- Health endpoint returns `{"ok": true, ...}`
- Run a database integrity check: `sqlite3 money_machine.db "PRAGMA integrity_check;"`
- View recent logs: `sudo journalctl -u money-machine -n 20`