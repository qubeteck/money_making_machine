"""Merge backtest result JSONs into a comparison table."""
import json
import os

CACHE = r'D:\Development\money_making_machine\data\bt_cache'
FILES = {
    'dd_old': 'result_dd.json',
    'current_trailing_on': 'result_app_trailing_on.json',
    'current_trailing_off': 'result_app_trailing_off.json',
}

data = {}
for label, name in FILES.items():
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        print(f'MISSING {path}')
        continue
    with open(path, encoding='utf-8') as fh:
        data[label] = {row['symbol'].split('/')[0]: row for row in json.load(fh)}

symbols = ['BTC', 'ETH', 'SOL', 'NAS100', 'XAU']
engines = [e for e in FILES if e in data]

print('=' * 110)
print('RETURN % BY SYMBOL AND ENGINE  (90 days, 4h trend / 1h structure / 15m entry, risk 0.5%, min score 70)')
print('=' * 110)
header = f"{'Symbol':<8}" + ''.join(f"{e:>24}" for e in engines)
print(header)
for sym in symbols:
    row = f"{sym:<8}"
    for e in engines:
        r = data[e].get(sym)
        row += f"{r['return_pct']:>10.2f}%  PF {r['profit_factor']:>5.2f}" if r else f"{'-':>24}"
    print(row)

print()
print('=' * 110)
print('FULL METRICS')
print('=' * 110)
for e in engines:
    print(f'\n--- {e} ---')
    print(f"{'Symbol':<8}{'Trades':>7}{'Win%':>7}{'PF':>7}{'Return%':>9}{'MaxDD%':>8}{'AvgR':>7}{'Longs':>7}{'Shorts':>7}")
    tot_pnl = 0.0
    tot_trades = 0
    tot_wins = 0
    for sym in symbols:
        r = data[e].get(sym)
        if not r:
            continue
        tot_pnl += r['net_pnl']
        tot_trades += r['trades']
        tot_wins += r['wins']
        print(f"{sym:<8}{r['trades']:>7}{r['win_rate']:>7.1f}{r['profit_factor']:>7.2f}"
              f"{r['return_pct']:>9.2f}{r['max_drawdown_pct']:>8.2f}{r['avg_r']:>7.2f}"
              f"{r['longs']:>7}{r['shorts']:>7}")
    print(f"{'TOTAL':<8}{tot_trades:>7}{(tot_wins/tot_trades*100 if tot_trades else 0):>7.1f}"
          f"{'':>7}{tot_pnl/50:>9.2f}{'':>8}{'':>7}   (net ${tot_pnl:+.2f} on 5x$1000)")

print()
print('=' * 110)
print('EXIT BREAKDOWN')
print('=' * 110)
for e in engines:
    print(f'\n{e}:')
    for sym in symbols:
        r = data[e].get(sym)
        if r:
            print(f"  {sym:<8} {r['exits']}")
