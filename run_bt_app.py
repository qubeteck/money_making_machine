"""Run the current app/ strategy backtest on cached candles. Outputs JSON.

Usage: python run_bt_app.py <variant> <symbol> [symbol...]
variant: trailing_on | trailing_off
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

from app.strategy.backtest import run_backtest
from app.strategy.types import Candle
from app.trading_config import ADAPTIVE

CACHE = r'D:\Development\money_making_machine\data\bt_cache'


def load(symbol, tf, days):
    safe = symbol.replace('/', '_').replace(':', '_')
    path = os.path.join(CACHE, f'{safe}__{tf}__{days}d.json')
    with open(path, encoding='utf-8') as fh:
        payload = json.load(fh)
    return [
        Candle(ts=int(r[0]), open=float(r[1]), high=float(r[2]),
               low=float(r[3]), close=float(r[4]), volume=float(r[5]))
        for r in payload['candles']
    ]


def summarize(result, variant, elapsed):
    sides = {}
    reasons = {}
    for t in result.trade_list:
        sides[t.side] = sides.get(t.side, 0) + 1
        reasons[t.reason] = reasons.get(t.reason, 0) + 1
    return {
        'engine': f'current_{variant}',
        'symbol': result.symbol,
        'trades': result.trades,
        'wins': result.wins,
        'losses': result.losses,
        'win_rate': round(result.win_rate, 2),
        'return_pct': round(result.return_pct, 2),
        'profit_factor': round(result.profit_factor, 2),
        'max_drawdown_pct': round(result.max_drawdown_pct, 2),
        'avg_r': round(result.avg_r, 2),
        'expectancy': round(result.expectancy, 4),
        'net_pnl': round(result.net_pnl, 2),
        'longs': sides.get('long', 0),
        'shorts': sides.get('short', 0),
        'exits': reasons,
        'data_start': result.data_start.isoformat() if result.data_start else None,
        'data_end': result.data_end.isoformat() if result.data_end else None,
        'warnings': result.warnings,
        'elapsed_s': round(elapsed, 1),
    }


def main():
    variant = sys.argv[1]
    symbols = sys.argv[2:]
    if variant == 'trailing_off':
        ADAPTIVE['trailing_stop_enabled'] = False
    out = []
    for symbol in symbols:
        entry = load(symbol, '15m', 90)
        structure = load(symbol, '1h', 100)
        trend = load(symbol, '4h', 140)
        t0 = time.time()
        result = run_backtest(
            symbol, entry, structure, trend,
            trend_timeframe='4h',
            structure_timeframe='1h',
            entry_timeframe='15m',
            starting_balance=1000.0,
            risk_pct=0.5,
            leverage=3,
            min_score=70.0,
            fee_pct=0.05,
            slippage_pct=0.02,
            rr_target=2.0,
            max_hold_bars=96,
            session_filter=False,
            allow_alternatives=False,
        )
        item = summarize(result, variant, time.time() - t0)
        out.append(item)
        print(json.dumps(item), flush=True)
    dest = rf'D:\Development\money_making_machine\data\bt_cache\result_app_{variant}.json'
    with open(dest, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, indent=2)
    print('WROTE', dest)


if __name__ == '__main__':
    main()
