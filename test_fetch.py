import os, sys, json, time

os.chdir(r'D:\Development\money_making_machine')
sys.path.insert(0, r'D:\Development\money_making_machine')

from app.services.market import get_market

m = get_market()
t0 = time.time()
candles = m.fetch_history('BTC/USDT:USDT', '15m', 2)
print('fetched', len(candles), 'candles in', round(time.time()-t0, 1), 's')
if candles:
    c = candles[-1]
    print('last:', c.dt.isoformat(), 'close=', c.close)
