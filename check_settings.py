import sqlite3
conn = sqlite3.connect(r'D:\Development\money_making_machine\data\money_machine.db')
c = conn.cursor()
c.execute('SELECT id, symbols, trend_timeframe, structure_timeframe, entry_timeframe, risk_pct, min_score, leverage, max_open_positions, paper_mode FROM bot_settings')
for r in c.fetchall():
    print(r)
conn.close()
