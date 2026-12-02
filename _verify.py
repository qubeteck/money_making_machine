import sys
sys.path.insert(0, r"D:\Development\money_making_machine")
import sqlite3

# First verify the current state
con = sqlite3.connect("D:/Development/money_making_machine/data/money_machine.db")
cols = [r[1] for r in con.execute('pragma table_info(scan_results)')]
print("scan_results columns:", cols)
print("Has confidence:", "confidence" in cols)
print("Has strategy:", "strategy" in cols)
print("Has regime:", "regime" in cols)
con.close()

# Check if app imports work
from app.services import telegram_bot
print("Telegram bot imports OK")

# Check health
from app.main import app
from starlette.testclient import TestClient
client = TestClient(app)
resp = client.get('/health')
print(f"Health: {resp.status_code} - {resp.json()}")
" 2>&1