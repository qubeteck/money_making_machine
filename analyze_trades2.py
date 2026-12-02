import sqlite3
import os

os.chdir(r'D:\Development\money_making_machine')
conn = sqlite3.connect('data/money_machine.db')
cursor = conn.cursor()

print('=' * 100)
print('CLOSED TRADES (status=closed) — the 15 trades in the snapshot')
print('=' * 100)
cursor.execute("""
    SELECT id, opened_at, closed_at, symbol, side, entry, exit_price, pnl,
           r_multiple, exit_reason
    FROM trades
    WHERE status='closed'
    ORDER BY opened_at ASC
""")
rows = cursor.fetchall()
total = 0.0
for r in rows:
    total += r[7]
    print(f"#{r[0]:>2} {r[1][:16]} -> {r[2][:16] if r[2] else 'open':<16} "
          f"{r[3]:<18} {r[4]:<5} entry={r[5]:<12.4f} exit={r[6]:<12.4f} "
          f"pnl={r[7]:>9.2f} R={r[8]:>6.2f} reason={r[9]}")
print(f"\nTOTAL CLOSED PnL: {total:+.2f}")

print()
print('=' * 100)
print('OPEN TRADES')
print('=' * 100)
cursor.execute("SELECT id, opened_at, symbol, side, entry, stop, take_profit FROM trades WHERE status='open'")
for r in cursor.fetchall():
    print(r)

print()
print('=' * 100)
print('PER-SYMBOL CLOSED')
print('=' * 100)
cursor.execute("""
    SELECT symbol, COUNT(*), ROUND(SUM(pnl),2), ROUND(AVG(pnl),2),
           SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END),
           SUM(CASE WHEN pnl<=0 THEN 1 ELSE 0 END)
    FROM trades WHERE status='closed' GROUP BY symbol ORDER BY SUM(pnl) DESC
""")
for r in cursor.fetchall():
    print(f"{r[0]:<18} trades={r[1]:<3} total={r[2]:>8} avg={r[3]:>7} wins={r[4]} losses={r[5]}")

print()
print('=' * 100)
print('PER-EXIT-REASON')
print('=' * 100)
cursor.execute("""
    SELECT exit_reason, COUNT(*), ROUND(SUM(pnl),2), ROUND(AVG(pnl),2)
    FROM trades WHERE status='closed' GROUP BY exit_reason ORDER BY SUM(pnl) DESC
""")
for r in cursor.fetchall():
    print(f"{str(r[0] or '(none)'):<16} count={r[1]:<3} total={r[2]:>8} avg={r[3]:>7}")

print()
print('=' * 100)
print('TIMELINE: BEFORE vs AFTER the P0/P1 update (commit 4e62c3d = 2026-12-01 23:01:59)')
print('=' * 100)
for label, cond in [
    ('BEFORE update (opened_at < 2026-12-01 23:01)', "opened_at < '2026-12-01 23:01:59'"),
    ('AFTER  update (opened_at >= 2026-12-01 23:01)', "opened_at >= '2026-12-01 23:01:59'"),
]:
    cursor.execute(f"""
        SELECT COUNT(*), ROUND(SUM(pnl),2), ROUND(AVG(pnl),2),
               SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END)
        FROM trades WHERE status='closed' AND {cond}
    """)
    r = cursor.fetchone()
    print(f"{label}: trades={r[0]} total={r[1]} avg={r[2]} wins={r[3]}")

print()
print('=' * 100)
print('DAILY BREAKDOWN')
print('=' * 100)
cursor.execute("""
    SELECT substr(opened_at,1,10) as day, COUNT(*), ROUND(SUM(pnl),2),
           SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END),
           SUM(CASE WHEN pnl<=0 THEN 1 ELSE 0 END)
    FROM trades WHERE status='closed' GROUP BY day ORDER BY day
""")
for r in cursor.fetchall():
    print(f"{r[0]}  trades={r[1]:<3} pnl={r[2]:>8} wins={r[3]} losses={r[4]}")

conn.close()
