"""Prefetch MEXC history once, so dd/ and current app/ backtests use identical data."""
import json
import os
import sys
import time

os.chdir(r'D:\Development\money_making_machine')
sys.path.insert(0, r'D:\Development\money_making_machine')

from app.services.market import get_market, normalize_symbol

CACHE = r'D:\Development\money_making_machine\data\bt_cache'
os.makedirs(CACHE, exist_ok=True)

SYMBOLS = [
    'BTC/USDT:USDT',
    'ETH/USDT:USDT',
    'SOL/USDT:USDT',
    'NAS100/USDT:USDT',
    'XAU/USDT:USDT',
]

# Apples-to-apples set (dd strategy is hardcoded to 4h/1h/15m)
CORE = [('15m', 90), ('1h', 100), ('4h', 140)]
# Live settings set (current app: 1d/1h/5m)
LIVE = [('5m', 90), ('1h', 100), ('1d', 300)]

which = sys.argv[1] if len(sys.argv) > 1 else 'core'
plan = CORE if which == 'core' else LIVE

market = get_market()
total = len(SYMBOLS) * len(plan)
done = 0
for symbol in SYMBOLS:
    for tf, days in plan:
        done += 1
        safe = symbol.replace('/', '_').replace(':', '_')
        path = os.path.join(CACHE, f'{safe}__{tf}__{days}d.json')
        if os.path.exists(path):
            print(f'[{done}/{total}] cached {symbol} {tf} {days}d')
            continue
        t0 = time.time()
        try:
            candles = market.fetch_history(symbol, tf, days)
        except Exception as exc:
            print(f'[{done}/{total}] FAILED {symbol} {tf} {days}d: {exc}')
            continue
        payload = {
            'symbol': symbol,
            'timeframe': tf,
            'days': days,
            'candles': [[c.ts, c.open, c.high, c.low, c.close, c.volume] for c in candles],
        }
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(payload, fh)
        print(f'[{done}/{total}] {symbol} {tf} {days}d -> {len(candles)} candles '
              f'in {time.time()-t0:.1f}s')
print('DONE')
