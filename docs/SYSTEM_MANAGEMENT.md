Below are a set of focused Markdown files you can create in your project repository.  
Each file covers a specific area (service management, Python venv, SQLite, process/port checks, firewall, backup, troubleshooting).  
Save each snippet into its own .md file (e.g. SYSTEM_MANAGEMENT.md, PYTHON_VENV_MANAGEMENT.md, etc.) and keep them under version control.
1️⃣ SYSTEM_MANAGEMENT.md – Systemd service commands
Save as SYSTEM_MANAGEMENT.md.
# Server & Service Management (systemd)

| Action | Command | Description |
|--------|---------|-------------|
| **Enable at boot** | `sudo systemctl enable money-machine` | Starts the service automatically on reboot |
| **Start now** | `sudo systemctl start money-machine` | Launch the service immediately |
| **Stop** | `sudo systemctl stop money-machine` | Gracefully stop the process |
| **Restart** (after code change) | `sudo systemctl restart money-machine` | Stop + start (uses `Restart=always` from the unit file) |
| **Disable auto‑start** | `sudo systemctl disable money-machine` | Remove the symlink, service won’t start on boot |
| **Show status** | `sudo systemctl status money-machine` | PID, memory, last log lines, “active (running)” / “inactive” / “failed” |
| **View live logs** | `sudo journalctl -u money-machine -f` | Tail the journal; press **Ctrl‑C** to exit |
| **Show last N logs** | `sudo journalctl -u money-machine -n 50` | Last 50 journal entries |
| **List all enabled services** | `systemctl list-units --type=service --state=enabled` | See what else auto‑starts |

### Customise the service

Edit `/etc/systemd/system/money-machine.service` (as root) and adjust:

| Directive | What it does | Typical value |
|-----------|--------------|---------------|
| `WorkingDirectory` | Folder where the app lives | `/home/youruser/money_machine` |
| `EnvironmentFile` | Path to `.env` so systemd exports those vars | `/home/youruser/money_machine/.env` |
| `ExecStart` | Command that actually starts the app | `/home/youruser/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| `User` / `Group` | Run as a non‑root user for security | `administrator` or a dedicated `money-machine` user |
| `Restart` / `RestartSec` | How the service recovers from crashes | `always` / `10` (seconds) |

After any change:

```bash
sudo systemctl daemon-reload   # reload unit files
sudo systemctl restart money-machine   # apply changes

---

## 2️⃣ `PYTHON_VENV_MANAGEMENT.md` – Python & virtual‑environment care
Save as **`PYTHON_VENV_MANAGEMENT.md`**.

```markdown
# Python & Virtual‑Environment Management

| Task | Command | Notes |
|------|---------|-------|
| **Create / recreate a venv** | `python3 -m venv .venv` | Then `source .venv/bin/activate` |
| **Activate the venv** | `source .venv/bin/activate` | Needed for the commands below |
| **Install / update deps** | `pip install -r requirements.txt` | Keep `requirements.txt` in sync |
| **Upgrade pip** | `pip install --upgrade pip` | Prevents compatibility issues |
| **List installed packages** | `pip list` | Helpful for auditing |
| **Run the app manually** | `source .venv/bin/activate && uvicorn app.main:app --host 0.0.0.0 --port 8000` | Use for quick tests or if you *don’t* use systemd |
| **Check Python version** | `python --version` | Ensure it matches what the app expects (e.g., `3.12`) |
| **Run a one‑off script** | `source .venv/bin/activate && python script/backup_db.py` | Useful for ad‑hoc tasks |

### Quick cheat‑sheet (add to `~/.bash_aliases`)

```bash
alias venv='source .venv/bin/activate'
alias pipup='pip install --upgrade pip'
alias req='pip install -r requirements.txt'
alias runuv='source .venv/bin/activate && uvicorn app.main:app --host 0.0.0.0 --port 8000'

---

## 3️⃣ `SQLITE_DB_MANAGEMENT.md` – SQLite database care
Save as **`SQLITE_DB_MANAGEMENT.md`**.

```markdown
# SQLite Database Management (Money Machine)

| Task | Command | Why |
|------|---------|-----|
| **Integrity check** | `sqlite3 money_machine.db "PRAGMA integrity_check;"` | Returns `ok` if the file is healthy |
| **Quick check** | `sqlite3 money_machine.db "PRAGMA quick_check;"` | Faster, catches major page corruption |
| **Enable WAL mode** (highly recommended) | `sqlite3 money_machine.db "PRAGMA journal_mode=WAL;"` | Reduces corruption risk from concurrent writes / unclean shutdowns |
| **Set synchronous mode** | `sqlite3 money_machine.db "PRAGMA synchronous=NORMAL;"` | Balances speed & safety |
| **Checkpoint WAL** | `sqlite3 money_machine.db "PRAGMA wal_checkpoint(TRUNCATE);"` | Frees the WAL file, keeps DB size small |
| **Recover corrupted data** (if `integrity_check` fails) | `sqlite3 money_machine.db ".recover"` | Writes a `recovered.db` with readable records; then `mv recovered.db money_machine.db` |
| **Backup the DB** | `cp money_machine.db money_machine.db.backup` | Keep a snapshot before upgrades or restarts |
| **Restore from backup** | `mv money_machine.db.backup money_machine.db` | Use after a failed recovery |
| **Vacuum / optimize** | `sqlite3 money_machine.db "VACUUM;"` | Defragments the file, can shrink size (stop the service first) |

### Recommended one‑liner sequence (run **while the service is stopped**)

```bash
sudo systemctl stop money-machine
sqlite3 money_machine.db "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; VACUUM;"
sudo systemctl start money-machine

---

## 4️⃣ `PROCESS_PORT_DIAGNOSTICS.md` – Process & port diagnostics
Save as **`PROCESS_PORT_DIAGNOSTICS.md`**.

```markdown
# Process & Port Diagnostics

| Goal | Command | Expected output |
|------|---------|-----------------|
| **Show all Python processes** | `ps aux | grep python` | Lists PIDs, CPU, memory, command line |
| **Find which PID owns a port** | `ss -tlnp | grep :8000` | `LISTEN 0 128 0.0.0.0:8000  * users:(("python",pid=12345,fd=...))` |
| **Kill a specific PID** | `kill -9 12345` | Force‑kill (use `kill -15` for graceful shutdown first) |
| **Kill all Python processes for this project** | `pkill -f "python your_script.py"` | Convenient if you have several workers |
| **Check port is free after kill** | `ss -tlnp | grep :8000` | Should return nothing (or only your monitor process) |
| **Test the listening port** | `curl -s http://127.0.0.1:8000/health` | Should JSON‑ify `{"ok":true,...}` if the app is up |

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

---

## 5️⃣ `FIREWALL_SECURITY.md` – Firewall & security basics
Save as **`FIREWALL_SECURITY.md`**.

```markdown
# Firewall & Security Basics (UFW)

| Task | Command | Purpose |
|------|---------|---------|
| **Allow HTTP (80) & HTTPS (443)** | `sudo ufw allow 80/tcp; sudo ufw allow 443/tcp` | If you use a reverse proxy (nginx/caddy) |
| **Allow the app port (8000)** | `sudo ufw allow 8000/tcp` | If you expose the app directly (not recommended for prod) |
| **Deny everything else** | `sudo ufw default deny incoming` | Lock‑down the server |
| **Enable UFW** | `sudo ufw enable` | Activate the firewall |
| **Check status** | `sudo ufw status numbered` | List rules with numbers for easy removal |

> **Best practice:** Put the app behind a reverse proxy (nginx or Caddy) and only open ports 80/443. Keep port 8000 inaccessible from the outside.
6️⃣ BACKUP_RESTORE.md – Backup & restore procedure
Save as BACKUP_RESTORE.md.
# Backup & Restore Procedure

1. **Stop the service** (prevents writes while copying)  
   ```bash
   sudo systemctl stop money-machine
2. Copy the database  
cp /home/youruser/money_machine/data/money_machine.db /home/youruser/backups/money_machine_$(date +%F).db
3. (Optional) Compress  
gzip /home/youruser/backups/money_machine_$(date +%F).db
4. Start the service again  
sudo systemctl start money-machine
5. Retention – keep at least the last 7 daily backups, rotate weekly/monthly.
Automation tip
Add a cron job or systemd timer that runs the three commands above daily/weekly.
# Example cron (run daily at 2 AM)
0 2 * * * /usr/local/bin/backup_money_machine.sh

---

## 7️⃣ `TROUBLESHOOTING_QUICK_REF.md` – Quick reference table
Save as **`TROUBLESHOOTING_QUICK_REF.md`**.

```markdown
# Troubleshooting Quick Reference

| Symptom | Likely cause | Fix |
|---------|------------|-----|
| `journalctl` shows `Failed to start money-machine` | `ExecStart` path wrong, venv missing, or `.env` has bad syntax | Verify `WorkingDirectory`, `EnvironmentFile`, `ExecStart`; `systemctl status` gives detailed error |
| `curl -s http://127.0.0.1:8000/health` returns `502 Bad Gateway` (behind nginx) | nginx not running or mis‑configured | `sudo systemctl status nginx`; check `/etc/nginx/sites-enabled/money-machine` |
| `sqlite3 …​ “database disk image is malformed”` | DB corruption (see `SQLITE_DB_MANAGEMENT.md`) | Run the integrity check + recovery steps |
| Service repeatedly crashes (restarts every 10 s) | Unhandled exception in code, missing deps, or memory leak | `sudo journalctl -u money-machine -e` to see the last error; update code, `pip install -r requirements.txt` |
| Service won’t start on boot | `systemctl is-enabled money-machine` returns `disabled` | `sudo systemctl enable money-machine` |
| High CPU / memory usage | Possible infinite loop or memory‑leaking library | Check recent code changes, `top` or `htop`, restart after fix |
How to use them
1. Create the files – copy each code block into a file with the suggested name (e.g. nano SYSTEM_MANAGEMENT.md).
2. Keep them under version control – git add SYSTEM_MANAGEMENT.md PYTHON_VENV_MANAGEMENT.md ….
3. Reference them in your project’s README.md or wiki for quick look‑ups.
If you need any of these files expanded (e.g., a systemd timer for automatic backups, a Dockerfile, or a more detailed firewall guide), just let me know!