# 01 - YouTube Long-Form Walkthrough

## Video metadata

| Field | Value |
|---|---|
| Platform | YouTube |
| Format | 16:9, 1920x1080 |
| Length | 7-9 minutes |
| Goal | Full system walkthrough, credibility, subscribers |
| Audience | Traders, Python developers, automation builders |
| Music | Minimal tech pulse, low volume |
| Disclaimer | Yes, in the video and description |
| Signature line | Full version |

## Title options

1. I Built a Fully Automated Trading System with a Dashboard & Telegram Bot (Full Walkthrough)
2. Inside My Fully Automated Trading System - Dashboard, Telegram Bot, Risk Engine
3. I Built a Trading Bot That Runs Itself - Here's the Full System

## Hook

**Visual:** Fast three-way split: dashboard equity curve, Telegram phone, Python code. Cut on the beat.

**On-screen text:** `NOT A SIGNAL GROUP`

**Voiceover:**

> This is not a signal group. This is a full trading operating system. Dashboard, Telegram control, risk engine, backtests, and a kill switch - all in one place.

## Scene-by-scene script

| Time | Visual / screen action | On-screen text | Voiceover |
|---|---|---|---|
| 0:00-0:08 | Three-way split: dashboard, phone, code. Hard cuts. | NOT A SIGNAL GROUP | This is not a signal group. This is a full trading operating system. Dashboard, Telegram control, risk engine, backtests, and a kill switch - all in one place. |
| 0:08-0:25 | Quick montage of chart tabs, alerts, missed entries. | 5 TABS. 1 MISSED SETUP. | Most traders run their day across five tabs. One chart for trend, another for structure, a third for entries. Then they miss the setup, or they chase it, or they move the stop. The problem isn't just the strategy. It's the process. |
| 0:25-0:45 | Slow push-in on the Overview dashboard. | MONEY MACHINE / FULL AUTOMATION | Money Machine is a fully automated multi-timeframe system. Every scan, it reads the 4-hour trend, the 1-hour market structure, and the 15-minute execution trigger. It grades the setup from 0 to 100. If the score is below the threshold, it does nothing. If the setup qualifies, the risk engine takes over. |
| 0:45-1:05 | Face camera or branded logo with subtle grid. | THE SYSTEM I BUILT | I develop fully automated systems - including a full dashboard and Telegram bots - using AI-assisted development. This is my Money Machine, and it's one of the most useful systems I've built. |
| 1:05-1:35 | Architecture diagram: FastAPI, React, APScheduler, aiogram, SQLite, ccxt, MEXC. | ONE PYTHON PROCESS | Under the hood, it's one Python process. FastAPI serves the dashboard and API. A React frontend gives you the command center. APScheduler runs the scan loop. aiogram powers the Telegram bot. SQLite keeps the journal. And ccxt connects to MEXC for market data and, only when enabled, live orders. |
| 1:35-2:10 | Chart sequence: 4H trend, 1H structure, 15M trigger. Zoom into score breakdown. | 4H -> 1H -> 15M | The strategy has three layers. Layer one is the 4-hour trend filter: EMA 20, 50, and 200. If the trend isn't clear, there is no trade. Layer two is 1-hour market structure: break of structure, change of character, order blocks, and fair value gaps. The latest structure has to agree with the higher-timeframe trend. Layer three is the 15-minute trigger: a fresh break, a pullback into a zone or the EMA20, volume confirmation, and price not overextended from the mean. Each component adds points. Trend alignment, momentum, structure, zone proximity, trigger freshness, volume. The default minimum is 70 out of 100. That threshold is deliberate. A bot that trades everything isn't a system. It's noise. |
| 2:10-2:40 | Risk guardrails panel. Highlight risk %, daily loss, max positions, cooldown. | RISK FIRST | Then comes the part most videos skip: risk. The default risk is 0.5% of equity per trade. The stop goes beyond the recent swing or order block, plus an ATR buffer. The target is 2R by default. One position per market. Maximum two open positions by default. A 2% daily loss stop. Three consecutive losses trigger a six-hour cooldown. And leverage is treated as a notional cap, not a risk multiplier. A tighter stop creates a larger position; a wider stop creates a smaller one. The risk stays the same. |
| 2:40-3:10 | Terminal, `.env` editor, run command, dashboard login. Blur secrets. | SETUP STEP BY STEP | Here's the full setup, step by step. Install Python 3.12 or newer, create a virtual environment, and install the requirements. Copy the example environment file and fill in your Telegram bot token, your chat ID, and, only if you plan to trade live, your MEXC API key. The key needs read and futures trade permission. Never enable withdrawals. Start the app with `python run.py`. FastAPI, the scheduler, and the Telegram bot start together. |
| 3:10-3:35 | Settings page, backtest form, paper-trading journal. | CONFIGURE -> BACKTEST -> PAPER | Open the dashboard. The default is paper mode. Go to Settings and set your symbols, timeframes, risk per trade, max open positions, daily loss limit, and minimum confluence score. Run a backtest on 90 to 180 days. Then paper trade for at least four weeks without changing the rules. Only then consider live mode. Set the environment switch, restart, arm live mode, and remember it starts paused. Start with 0.1 to 0.25% risk and the smallest exchange size. |
| 3:35-3:55 | Scan loop animation: candles, score, risk, order, journal. | EVERY SCAN, SAME SEQUENCE | Every scan follows the same sequence: fetch closed candles, calculate the 4-hour trend, map 1-hour structure, check the 15-minute trigger, score the setup, run the risk checks, size the position, open or reject, then manage open positions and write everything to the journal. |
| 3:55-4:35 | Dashboard tour: Overview, Command Center, Trades, Signals, Live Prices, Backtest, Settings, Diagnostics. | THE COMMAND CENTER | The dashboard is the command center. Overview gives you equity, daily P&L, open P&L, win rate, signals today, the equity curve, open positions, and risk guardrails. Command Center is the live operations view: SSE streaming, market scans, positions, signals, recent jobs, and runtime counters. Trades is the full journal. Signals shows the confluence breakdown and why a setup was executed or rejected. Live Prices is a WebSocket ticker. Backtest lets you run the strategy on MEXC history. Settings is where you control symbols, timeframes, risk, sessions, mode, and the emergency stop. Diagnostics shows the system health. |
| 4:35-5:10 | Telegram phone: /status, /positions, /signals, /risk, /mode, /kill. | CONTROL FROM YOUR PHONE | And because you're not always at your desk, the Telegram bot gives you the same control from your phone. Status, positions, signals, price checks, pause, resume, risk changes, reports, mode switching, and a kill switch with confirmation. Only whitelisted chat IDs can use it. |
| 5:10-5:40 | Paper-mode badge, settings, live arming, kill-switch confirmation. | PAPER DEFAULT / LIVE REQUIRES ARMING | Safety is built in. Paper mode is the default. Live trading requires two separate decisions: the environment switch, and arming live mode in the dashboard or Telegram. Live mode always starts paused, so you can verify everything before you resume. The kill switch closes every open position and pauses the engine. And before any new entries, the daily validation gate backtests every configured pair over 90 days. If coverage fails, signals stay blocked. |
| 5:40-6:10 | Backtest page, results table, paper-trading checklist. | BACKTEST -> PAPER -> SMALL LIVE | One honest note: automation does not remove risk. My own 90-day BTC sample was not automatically profitable - it produced a mid-30s win rate and a negative net return after costs. That's exactly why the workflow is backtest, paper trade, then start small. No profit guarantees. No magic. Just a process you can inspect. |
| 6:10-6:35 | B-roll: keyboard, phone, monitor, calm desk. | BUILT FOR PROCESS | If you're a trader tired of tab chaos, or a developer who wants to see how a real automation stack fits together, this is the build. |
| 6:35-7:00 | Dashboard hero shot, then logo and CTA. | FOLLOW THE BUILD | Follow for the full series. Comment SYSTEM if you want the breakdown. And remember: this is not financial advice. Trade safe. |

## Full voiceover

This is not a signal group. This is a full trading operating system. Dashboard, Telegram control, risk engine, backtests, and a kill switch - all in one place.

Most traders run their day across five tabs. One chart for trend, another for structure, a third for entries. Then they miss the setup, or they chase it, or they move the stop. The problem isn't just the strategy. It's the process.

Money Machine is a fully automated multi-timeframe system. Every scan, it reads the 4-hour trend, the 1-hour market structure, and the 15-minute execution trigger. It grades the setup from 0 to 100. If the score is below the threshold, it does nothing. If the setup qualifies, the risk engine takes over.

I develop fully automated systems - including a full dashboard and Telegram bots - using AI-assisted development. This is my Money Machine, and it's one of the most useful systems I've built.

Under the hood, it's one Python process. FastAPI serves the dashboard and API. A React frontend gives you the command center. APScheduler runs the scan loop. aiogram powers the Telegram bot. SQLite keeps the journal. And ccxt connects to MEXC for market data and, only when enabled, live orders.

The strategy has three layers. Layer one is the 4-hour trend filter: EMA 20, 50, and 200. If the trend isn't clear, there is no trade. Layer two is 1-hour market structure: break of structure, change of character, order blocks, and fair value gaps. The latest structure has to agree with the higher-timeframe trend. Layer three is the 15-minute trigger: a fresh break, a pullback into a zone or the EMA20, volume confirmation, and price not overextended from the mean.

Each component adds points. Trend alignment, momentum, structure, zone proximity, trigger freshness, volume. The default minimum is 70 out of 100. That threshold is deliberate. A bot that trades everything isn't a system. It's noise.

Then comes the part most videos skip: risk. The default risk is 0.5% of equity per trade. The stop goes beyond the recent swing or order block, plus an ATR buffer. The target is 2R by default. One position per market. Maximum two open positions by default. A 2% daily loss stop. Three consecutive losses trigger a six-hour cooldown. And leverage is treated as a notional cap, not a risk multiplier. A tighter stop creates a larger position; a wider stop creates a smaller one. The risk stays the same.

Here's the full setup, step by step. Install Python 3.12 or newer, create a virtual environment, and install the requirements. Copy the example environment file and fill in your Telegram bot token, your chat ID, and, only if you plan to trade live, your MEXC API key. The key needs read and futures trade permission. Never enable withdrawals. Start the app with `python run.py`. FastAPI, the scheduler, and the Telegram bot start together.

Open the dashboard. The default is paper mode. Go to Settings and set your symbols, timeframes, risk per trade, max open positions, daily loss limit, and minimum confluence score. Run a backtest on 90 to 180 days. Then paper trade for at least four weeks without changing the rules. Only then consider live mode. Set the environment switch, restart, arm live mode, and remember it starts paused. Start with 0.1 to 0.25% risk and the smallest exchange size.

Every scan follows the same sequence: fetch closed candles, calculate the 4-hour trend, map 1-hour structure, check the 15-minute trigger, score the setup, run the risk checks, size the position, open or reject, then manage open positions and write everything to the journal.

The dashboard is the command center. Overview gives you equity, daily P&L, open P&L, win rate, signals today, the equity curve, open positions, and risk guardrails. Command Center is the live operations view: SSE streaming, market scans, positions, signals, recent jobs, and runtime counters. Trades is the full journal. Signals shows the confluence breakdown and why a setup was executed or rejected. Live Prices is a WebSocket ticker. Backtest lets you run the strategy on MEXC history. Settings is where you control symbols, timeframes, risk, sessions, mode, and the emergency stop. Diagnostics shows the system health.

And because you're not always at your desk, the Telegram bot gives you the same control from your phone. Status, positions, signals, price checks, pause, resume, risk changes, reports, mode switching, and a kill switch with confirmation. Only whitelisted chat IDs can use it.

Safety is built in. Paper mode is the default. Live trading requires two separate decisions: the environment switch, and arming live mode in the dashboard or Telegram. Live mode always starts paused, so you can verify everything before you resume. The kill switch closes every open position and pauses the engine. And before any new entries, the daily validation gate backtests every configured pair over 90 days. If coverage fails, signals stay blocked.

One honest note: automation does not remove risk. My own 90-day BTC sample was not automatically profitable - it produced a mid-30s win rate and a negative net return after costs. That's exactly why the workflow is backtest, paper trade, then start small. No profit guarantees. No magic. Just a process you can inspect.

If you're a trader tired of tab chaos, or a developer who wants to see how a real automation stack fits together, this is the build. Follow for the full series. Comment SYSTEM if you want the breakdown. And remember: this is not financial advice. Trade safe.

## CTA

- Primary: "Follow for the full build series."
- Secondary: "Comment SYSTEM for the architecture breakdown."
- Description link: your dashboard/docs or waitlist.

## Editing notes

- Keep the first 8 seconds fast; no logo intro before the hook.
- Use hard cuts, not long transitions.
- Zoom into the risk panel when the numbers are mentioned.
- Show the paper-mode badge at least twice.
- Put the disclaimer in the description and as a 4-second lower third near the end.
- Blur API keys and account details in the setup section.
- Do not show real balances unless you intentionally want them public.

## B-roll checklist

- Dashboard overview push-in
- Risk guardrails panel
- Confluence score breakdown
- Telegram chat with commands
- Kill-switch confirmation
- Backtest results
- Terminal and code editor with no secrets
- Keyboard / phone / monitor
- Paper-mode badge

## Description and caption

Use `captions/youtube.md`.
