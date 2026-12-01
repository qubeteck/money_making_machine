# Ready-to-Paste System Descriptions

Use these in video descriptions, your website, a press kit, a Telegram channel, or a proposal. Adjust the links and numbers to match your deployment.

## One sentence

Money Machine is a fully automated multi-timeframe trading system with a live dashboard, Telegram control, backtesting, and hard risk guardrails.

## 25 words

A fully automated multi-timeframe trading system with a React dashboard, Telegram bot, backtesting, paper/live safeguards, and a kill switch.

## 50 words

Money Machine is a fully automated trading system that combines a 4H trend filter, 1H market structure, and 15M execution trigger into one confluence score. It includes a React dashboard, Telegram control, risk guardrails, backtesting, paper mode by default, and a kill switch. Built with AI-assisted development.

## 100 words

Money Machine is a fully automated multi-timeframe trading system built as one Python process. FastAPI serves the dashboard and API, React provides the command center, APScheduler runs the scan loop, aiogram powers Telegram, and SQLite keeps the journal. The strategy combines a 4H trend filter, 1H market structure, and 15M execution trigger into a 0-100 confluence score. A risk engine handles position sizing, stops, targets, daily loss limits, and cooldowns. Paper mode is the default; live mode requires a deliberate arming step and starts paused. A kill switch closes open positions and pauses the engine.

## 200 words

Money Machine is a fully automated multi-timeframe trading system with a live dashboard, Telegram control plane, backtesting, and hard risk guardrails.

Every scan reads the 4-hour trend, the 1-hour market structure, and the 15-minute execution trigger. It grades the setup from 0 to 100 and only acts above the configured threshold. The risk engine sizes the position, places the stop beyond structure plus an ATR buffer, sets a 2R target by default, caps open positions, enforces a daily loss stop, and triggers a cooldown after three consecutive losses. Leverage is treated as a notional cap, not a risk multiplier.

The React dashboard includes Overview, Command Center, Trades, Signals, Live Prices, Backtest, Settings, and Diagnostics. The Telegram bot provides status, positions, signals, price checks, pause, resume, risk changes, reports, mode switching, and a kill switch with confirmation.

Paper mode is the default. Live trading requires two separate decisions and always starts paused. The system is built as one Python process with FastAPI, APScheduler, aiogram, SQLite, and ccxt, and it is built with AI-assisted development.

## Feature list

- 4H trend filter with EMA 20/50/200
- 1H BOS/CHoCH, order blocks, and fair value gaps
- 15M execution trigger with pullback, volume, and ATR extension checks
- 0-100 confluence score with a default minimum of 70
- Risk per trade, stop, target, max positions, daily loss stop, and cooldown
- Leverage as a notional cap
- Paper mode by default
- Live mode with a two-step arming process
- Kill switch
- Daily validation gate
- React dashboard with eight pages
- Telegram control and alerts
- Backtesting with fees and slippage
- SQLite journal for trades, signals, scans, jobs, and equity
- One Python process deployment

## Technical stack

- Python
- FastAPI
- React + Vite + TypeScript
- APScheduler
- aiogram
- SQLite + SQLAlchemy + Alembic
- ccxt
- MEXC market data and optional live orders
- SSE and WebSocket live feeds

## Safety statement

This is not financial advice. Trading involves risk, including the risk of loss. Past performance and backtests do not guarantee future results. Paper mode is the default. Live trading requires a deliberate arming step and can lose money. Always do your own research and never risk money you cannot afford to lose.

## Signature line

I develop fully automated systems - including a full dashboard and Telegram bots - using AI-assisted development. This is my Money Machine, and it's one of the most useful systems I've built.

## Short signature

I build fully automated systems with a full dashboard and Telegram bots, using AI. This is my Money Machine - a very useful system.
