# Money Machine Bot — Operation, Strategy & Risk Description

> **This is the authoritative reference for how the bot scans, qualifies signals, manages risk, and executes trades.**
>
> **Last updated:** 2026-12-01
> **Mode:** Paper trading by default (`LIVE_TRADING_ALLOWED=false`)
> **Symbols:** BTC/USDT, ETH/USDT, SOL/USDT, NAS100/USDT, XAU/USDT, XRP/USDT, JPY/USDT, USOIL/USDT
> **Scan interval:** Every 20 seconds (configurable via `SCAN_INTERVAL_SECONDS`)

---

## 1. How the Bot Works

### 1.1 Architecture Overview

```
┌──────────────────────────────────────────────────────────────┐
│                   TradingEngine (single process)           │
│  APScheduler → scan every N seconds → candles → confluence   │
│  risk engine → paper broker / MEXC broker → SQLite journal   │
└───────▲───────────────────────┬───────────────────────▲───────┘
        │                       │                       │
        ▼                       ▼                       ▼
MEXC public market data     MEXC futures orders (live only)
(ccxt + REST fallback)      (ccxt, live only)
```

### 1.2 Scan Loop (every `SCAN_INTERVAL_SECONDS`)

For each configured symbol, the engine performs:

1. **Fetch the latest closed 15M (or `entry_timeframe`) candle** from MEXC
2. **Update open positions** — check stop-loss and take-profit against current price and candle high/low
3. **If a new 15M candle has arrived** (or the scan is forced):
   - Fetch 4H and 1H candles
   - Run the **confluence multi-timeframe analyzer** (trend → structure → trigger → score)
   - Write a `scan_result` row to SQLite
   - If the signal qualifies (score ≥ `min_score`, risk checks pass), write a `signal` row
   - Run the **risk engine** (position sizing, guardrails, daily loss check)
   - If all checks pass, open a **paper** or **live** position
4. **Snapshot equity** every 5 minutes
5. **Send Telegram notifications** for fills, closes, rejections, and errors

### 1.3 Multi-Timeframe Confluence Strategy

The strategy operates in three logical layers:

| Layer | Timeframe | Purpose | Key Indicators |
|------|-----------|---------|----------------|
| **L1 — Trend** | 4H (configurable: `trend_timeframe`) | Establish long-term bias | EMA Fast (20), EMA Slow (50), EMA Trend (200) |
| **L2 — Structure** | 1H (configurable: `structure_timeframe`) | Detect market structure | Swings, BOS/CHoCH, Order Blocks, FVGs |
| **L3 — Execution** | 15M (configurable: `entry_timeframe`) | Precise entry trigger | 15M BOS/CHoCH, pullback zones, EMA20, volume |

#### Layer 1 — 4H Trend Filter
- **Bullish:** `EMA20 > EMA50 > EMA200` and price above EMA50
- **Bearish:** `EMA20 < EMA50 < EMA200` and price below EMA50
- **No trade:** if EMA alignment is not present

> ⚠️ **Important:** The original code required `price > EMA50` as a hard gate, which blocks pullback entries. The diagnosis recommends entering longs even during pullbacks below EMA50 as long as the higher-timeframe trend (EMA20 > EMA200) is intact.

#### Layer 2 — 1H Market Structure
The engine detects swing highs/lows using confirmed fractals, then tracks:
- **BOS** — break of structure in the current direction
- **CHoCH** — change of character (first break against the prior direction)
- **Order blocks** — the last opposing candle before the break
- **Fair value gaps (FVGs)** — 3-candle imbalances

A setup requires the latest confirmed 1H structure to:
- Agree with the 4H trend
- Be no older than 30 bars (`structure_max_age_bars`)

> ⚠️ **Key insight:** A counter-trend CHoCH/BOS during a pullback is treated as **pullback context** (10-point confluence penalty) rather than an automatic `structure-misaligned` veto. The bot now finds the newest **aligned** 1H event within 30 bars and only vetoes on a fresh opposite CHoCH that invalidates the higher-timeframe thesis.

#### Layer 3 — 15M Execution Trigger
- Fresh 15M BOS/CHoCH in the trend direction (within `trigger_max_age_bars` = 10 bars)
- Pullback into a 15M order block/FVG or the 15M EMA20
- Price not extended more than 2.8 ATR from EMA20
- Volume above the 20-bar average

### 1.4 Confluence Scoring (0–100 points)

| Component | Points | Weight |
|-----------|--------|--------|
| 4H trend alignment | 25 | 25% |
| 1H EMA20/50 momentum | 10 | 10% |
| 1H structure aligned | 20 | 20% |
| Price near a 1H zone | 15 | 15% |
| Fresh 15M trigger | 15 | 15% |
| Price near a 15M zone | 10 | 10% |
| Volume confirmation | 5 | 5% |
| **Total** | **100** | **100%** |

**Default minimum score: 70** (configurable via `min_score`)

Signals below 70 are recorded as `below-threshold` and are **not executed**.

### 1.5 Risk Model

| Risk Parameter | Default | Description |
|---|---|---|
| **Risk per trade** | 0.5% of equity | Amount at risk per individual trade |
| **Daily loss stop** | 2% of equity | Total realized + open PnL stop for the UTC day |
| **Max open positions** | 2 | Maximum concurrent positions |
| **Max positions per group** | 2 | Correlation group limit (see below) |
| **Loss streak cooldown** | 3 losses → 6 hours | After 3 consecutive losing trades |
| **Stop distance** | Swing/OB + 0.35 ATR buffer | Stop placed beyond recent swing or order block |
| **Target** | 2R by default | Take-profit at 2× the initial risk |
| **Leverage cap** | 3x | Notional cap; risk per trade stays constant |
| **Min notional** | $5 USDT | Position size below this is rejected |
| **Max spread** | 0.15% | Abort if MEXC spread exceeds this |

#### Position Sizing Formula

```
risk_amount = equity × risk_pct
position_size = risk_amount ÷ stop_distance
position_size = min(position_size, (equity × leverage × 0.95) ÷ entry_price)
```

- Stop distance is the distance from entry to the structural stop (swing low/high or order block)
- The `0.95` factor is a notional cap applied across all open positions
- If the calculated size is below the exchange minimum contract size, the signal is rejected

#### Correlation Groups

The bot enforces `max_positions_per_group` within defined correlation groups:

| Group | Symbols |
|------|---------|
| `crypto_majors` | BTC, ETH, SOL, XRP |
| `metals` | XAU, XAG |
| `indices` | NAS100, SPY, SPX, US30, US500 |
| `energy` | USOIL, WTI, BRENT |
| `fx` | JPY, EUR, GBP, AUD, CAD, CHF |

**Example:** With BTC, ETH, and SOL configured, `max_positions_per_group = 2` means at most 2 of these 3 can be open simultaneously.

### 1.6 Daily Quality Gate (90-day backtest)

Every UTC day, the engine runs a 90-day quality gate on each symbol:

- Fetches 90 days of MEXC history
- Runs the **live confluence analyzer** on every bar
- Calculates: total trades, return %, profit factor, max drawdown %
- A symbol is **eligible** only if it meets minimum thresholds:
  - `min_trades` (default 20)
  - `min_return_pct` (default 0.0)
  - `min_profit_factor` (default 1.0)
  - `max_drawdown_pct` (default 20.0)

**Current gate results (90-day):**

| Symbol | Return | Profit Factor | Eligible |
|--------|--------|---------------|----------|
| BTC | -6.16% | 0.80 | **No** |
| ETH | — | — | Yes |
| SOL | — | — | Yes |
| **NAS100** | **-13.93%** | **0.47** | **No** |
| **XAU** | **-13.86%** | **0.57** | **No** |

> ⚠️ **This is the primary reason NAS100/USDT and XAU/USDT are not trading.** The gate excludes any symbol with a negative edge over the lookback period.

> **Fix:** The `.env` already has `DAILY_BACKTEST_ENABLED=false`, which disables the gate entirely and makes all symbols eligible. Restart the bot after ensuring this setting is active.

> **Alternative:** To keep the gate active but include NAS100/XAU, the lookback could be shortened (30–45 days) or the policy could use reduced size instead of a hard exclusion. See the diagnosis report for full discussion.

---

## 2. How the Bot Trades

### 2.1 Order Execution

#### Paper Mode (default)
- No MEXC orders are placed
- Fills are simulated with:
  - Taker fee: `0.05%` per side (configurable)
  - Slippage: `0.02%` per fill (configurable)
  - Stop/target checked against current price and latest candle high/low
  - PnL recorded net of fees

#### Live Mode (requires explicit arming)
Both conditions must be true:
1. `.env`: `LIVE_TRADING_ALLOWED=true`
2. **Dashboard or Telegram:** `/mode live` → bot arms; starts in **paused** state

Live execution uses the MEXC ccxt adapter:
- `set_leverage` (3x default)
- Base quantity converted to MEXC contract counts (rounded down to contract step)
- Market order with `openType=1` (isolated, one-way)
- Close with `reduceOnly=true`
- Order fetched after submission for actual fill/fee data
- Live equity read from futures wallet for position sizing

**Stops and targets are managed in software**, not resting exchange orders. If the process/VPS dies, stops are not active on the exchange.

### 2.2 Position Lifecycle

1. **Entry** — Market order at next 15M open after qualified signal
2. **Mark** — Entry price + mark price for unrealized PnL
3. **Stop-loss** — Structural stop (swing/OB + buffer), monitored by engine
4. **Take-profit** – Fixed 2R target, monitored by engine
5. **Exit** — Either stop or target hit, or 96 bars (24h) elapsed without hit
6. **Close** — Engine closes position at market; fill price recorded
7. **PnL calculation** – `net PnL ÷ initial stop risk` = R multiple

### 2.3 Telegram Notifications

The bot pushes alerts for:
- Trade opened (market, side, score, entry, stop, target, qty, risk)
- Trade closed (exit, reason, PnL, R multiple)
- Signal skipped (risk reason)
- Order failure
- Kill switch confirmation
- Daily report at 23:55 UTC

---

## 3. Current Configuration (from `.env`)

| Setting | Value | Description |
|---------|-------|-------------|
| `LIVE_TRADING_ALLOWED` | `false` | Master live/execution switch |
| `DAILY_BACKTEST_ENABLED` | `false` | Daily quality gate (excludes weak symbols) |
| `SCAN_INTERVAL_SECONDS` | `20` | Scheduler cadence |
| `TRADING_SYMBOLS` | `BTC/USDT:USDT,ETH/USDT:USDT,SOL/USDT:USDT,NAS100/USDT:USDT,XAU/USDT:USDT,XRP/USDT:USDT,JPY/USDT:USDT,USOIL/USDT:USDT` | All 8 configured symbols |
| `TRADING_TREND_TIMEFRAME` | `1d` | 4H trend filter |
| `TRADING_STRUCTURE_TIMEFRAME` | `1h` | 1H structure analysis |
| `TRADING_ENTRY_TIMEFRAME` | `5m` | 15M execution trigger (note: config says 5m but code defaults to 15m logic) |
| `TRADING_RISK_PCT` | `0.5` | Risk per trade % |
| `TRADING_MAX_DAILY_LOSS_PCT` | `2` | Daily loss stop % |
| `TRADING_MAX_OPEN_POSITIONS` | `2` | Max concurrent positions |
| `TRADING_MIN_SCORE` | `70` | Minimum confluence score |
| `TRADING_LEVERAGE` | `3` | Leverage cap |
| `TRADING_SESSION_FILTER` | `false` | 24/7 scanning (no session window) |
| `DAILY_BACKTEST_DAYS` | `90` | Quality gate lookback |

### Symbol Groups & Correlation

| Group | Symbols | Max open |
|------|---------|----------|
| `crypto_majors` | BTC, ETH, SOL, XRP | 2 (via `max_positions_per_group`) |
| `metals` | XAU, XAG | 2 |
| `indices` | NAS100 | 2 (part of group) |
| `energy` | USOIL | 2 |
| `fx` | JPY | 2 |

With the current configuration (BTC, ETH, SOL, NAS100, XAU, XRP, JPY, USOIL), the correlation cap means:
- At most 2 of {BTC, ETH, SOL, XRP} can be open simultaneously
- At most 2 of {XAU, XAG} can be open (XAG not configured, so effectively XAU is unconstrained by this rule unless XAG is added)
- NAS100 shares the `indices` group with SPY, SPX, etc. (not all configured)

---

## 4. Why NAS100/USDT and XAU/USDT Are Not Trading

### 4.1 Primary Reason: Daily Quality Gate

As shown in the gate results table above, the 90-day quality gate has **excluded** both NAS100 and XAU because their historical returns and profit factors fall below the minimum thresholds:

- **NAS100:** -13.93% return, 0.47 profit factor → **ineligible**
- **XAU:** -13.86% return, 0.57 profit factor → **ineligible**

The gate code in `app/services/daily_backtest.py` explicitly checks these conditions and sets `eligible_symbols` accordingly. When `gate_ready=True`, the engine skips any symbol not in the eligible set.

### 4.2 How to Fix

**Option A — Disable the gate (recommended for immediate trading):**

Your `.env` already has:
```
DAILY_BACKTEST_ENABLED=false
```

When this is `false`, the daily gate returns `ready=True` and `eligible_symbols=list(symbols)` — **all symbols become eligible**. Simply restart the bot:

```powershell
# Stop the bot
# Then restart
python run.py
```

After restart, NAS100/USDT and XAU/USDT will be eligible for trading (subject to the normal confluence score and risk checks).

**Option B — Keep the gate but adjust thresholds:**

If you want to keep the quality gate active, you would need to:
- Lower `min_return_pct` or `min_profit_factor` in the gate config
- Reduce `DAILY_BACKTEST_DAYS` from 90 to 30–45 (the gate may pass with a shorter lookback)
- Accept reduced position sizes for weak symbols

However, **Option A is the simplest and already configured.**

### 4.3 Secondary Considerations

Once the gate is disabled, NAS100 and XAU will trade like the other symbols subject to:
- Confluence score ≥ 70
- Risk checks (position sizing, daily loss limit, correlation cap)
- Strategy logic (trend, structure, trigger alignment)

**Note:** The strategy logic issues described in the diagnosis (trend filter blocking pullback longs, structure veto, narrow trigger window) affect **all symbols** equally, not just NAS100/XAU. Fixing those would improve signal frequency across the board.

---

## 5. Risk Summary

| Risk Area | Level | Mitigation |
|-----------|-------|------------|
| **Daily loss stop** | High | 2% of equity hard stop; resets each UTC day |
| **Correlation cap** | Medium | Limits exposure within asset groups |
| **Leverage** | Medium | 3x notional cap; risk per trade is independent |
| **Confluence score threshold** | Low/High | 70/100 default; lower = more trades, lower edge |
| **Quality gate exclusion** | High (current) | Disabled via `DAILY_BACKTEST_ENABLED=false` |
| **Stop management** | High | Software stops only; no exchange-side resting orders |
| **API/live errors** | High | MEXC KYC, IP whitelist, withdrawal disabled |
| **Bot uptime** | Medium | Gaps of 17–95 hours observed; recommend 24/7 deployment |
| **Paper ≠ live** | Medium | Execution, fees, slippage, funding differ |

**Critical reminders:**
- ⚠️ **Never trade with money you cannot afford to lose**
- ⚠️ **Live stops are software-only; add exchange-side stops before increasing size**
- ⚠️ **Backtest and paper trade for at least 4 weeks before going live**
- ⚠️ **Monitor the dashboard `/status` and Telegram alerts regularly**
- ⚠️ **The journal is not reconciled against exchange positions on startup**

---

## 6. Recommended Next Steps

1. ✅ **Ensure `DAILY_BACKTEST_ENABLED=false` is set** (already in `.env`)
2. ✅ **Restart the bot** so the gate change takes effect
3. ✅ **Monitor the dashboard** — verify NAS100 and XAU appear in the scanner and are eligible
4. ✅ **Run 7 days of paper trading** with all 8 symbols to validate the strategy
5. ✅ **Review the daily report** Telegram receives at 23:55 UTC
6. ✅ **Consider strategy improvements** if long-signal frequency is too low (see diagnosis sections 4.1.1–4.1.5)
7. ✅ **When ready for live:** follow the "Going live" section in `readme.md`

---

## 7. Key Files Reference

| File | Purpose |
|------|---------|
| `app/services/engine.py` | Scan loop, gate enforcement, position management |
| `app/services/daily_backtest.py` | 90-day quality gate logic |
| `app/trading_config.py` | Strategy constants, risk limits, timeframes |
| `app/strategy/confluence.py` | Multi-timeframe confluence analyzer |
| `app/strategy/structure.py` | Swings, BOS/CHoCH, order blocks, FVGs |
| `app/services/risk.py` | Position sizing, guardrails, correlation caps |
| `.env` | Runtime configuration (gate, symbols, risk) |
| `data/money_machine.db` | SQLite journal (signals, trades, equity) |
| `BOT_DIAGNOSIS_AND_RECOMMENDATIONS.md` | Full diagnostic report (current state) |

---
*This document is generated from the codebase analysis on 2026-12-01. For the latest state, always check the `.env` file and the dashboard, as operator edits take effect on the next scan without restart (except the daily gate enable/disable flag, which requires a restart).*