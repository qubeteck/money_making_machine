import sqlite3

conn = sqlite3.connect(r'D:\Development\money_making_machine\data\money_machine.db')
c = conn.cursor()

c.execute("SELECT date(closed_at), round(sum(pnl), 2) FROM trades WHERE status='closed' GROUP BY date(closed_at) ORDER BY 1")
print('DAILY PNL:')
for row in c.fetchall():
    print('  ', row)

c.execute("SELECT exit_reason, count(*), round(sum(pnl), 2), round(avg(pnl), 2) FROM trades WHERE status='closed' GROUP BY exit_reason ORDER BY 3 DESC")
print('EXIT REASONS:')
for row in c.fetchall():
    print('  ', row)

conn.close()
