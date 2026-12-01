# MONey Machine — Telegram Bot UI Specification

## 1. Purpose
Telegram is the mobile monitoring, alerting, and operational-control interface for MONey Machine. It must use the existing backend/trading engine and share state with the web dashboard. Do not implement duplicate trading logic.

Existing markets: Forex, Crypto, Stocks. Do not rebuild integrations for this UI task.

## 2. UI Principles
- Compact, readable messages and consistent emojis.
- Persistent reply keyboard for main navigation; inline keyboards for contextual actions.
- Paginate long lists and provide Refresh buttons.
- Edit messages when navigating where practical; avoid chat spam.
- Use configured timezone and show timestamps.
- Distinguish signal, risk-approved signal, submitted order, filled order, and open position.
- Show stale/unavailable data explicitly; never fabricate values.
- Run long jobs asynchronously and notify on completion.
- Return clear success, failure, or pending status for every action.

## 3. Main Menu
`📊 Dashboard | 📈 Signals | 💼 Positions | 💰 Portfolio | 🧠 Strategies | 🌍 Markets | 🛡️ Risk | 🎮 Controls | 📊 Reports | 🔔 Notifications | ⚙️ Settings`

`/start` shows welcome, current status, and menu.

Dashboard summary:
- Engine: Running / Paused / Stopped / Error
- Mode: Paper / Live
- Broker/exchange connection
- Balance, equity, available balance
- Today's realized P/L and percentage; unrealized P/L
- Open positions and pending orders
- Active strategies, risk-engine state
- Last market-data update

## 4. Dashboard
Show system status, mode, provider/account connection, balance/equity/available funds, daily/total/weekly/monthly P/L, trades today, wins/losses, win rate, profit factor (if reliable), drawdown, open positions, pending orders, active strategies, risk status, and data freshness.

Buttons: Refresh, Performance, Positions, Recent Trades, Controls, Main Menu.

Only show metrics reliably calculated by the backend. Mark unavailable metrics as unavailable.

## 5. Signals
Filters: All, BUY, SELL, Strong, Forex, Crypto, Stocks, Strategy, Timeframe, Active, Expired. Paginate.

Signal detail:
- Symbol/market/direction/status
- Strategy, score (if available), timeframes
- Entry zone/price, stop loss, take-profit levels
- Risk/reward, proposed risk/size (if calculated)
- Market regime and indicator values
- Timestamp/expiry and data freshness
- Reasons, warnings, or rejection explanation

Buttons: Chart, Details, Watch, Approve/Reject (only if an authorized approval workflow exists), Back.

Signal states must be explicit: generated → risk validation → approved/rejected → order submitted → filled/partially filled/rejected/cancelled → position opened/closed. Never represent a signal as an executed trade.

## 6. Positions and Orders
Position details: symbol, market/provider, side, entry/current price, quantity, leverage where applicable, unrealized P/L, SL/TP, strategy, open time, identifier.

Buttons: Refresh, Details, Modify SL/TP (if supported), Close Position, Back.

Closing requires confirmation showing symbol, side, size, order method and risks. Prevent duplicate requests and report verified execution.

Close-all is dangerous: show affected count, explain configured method/slippage, require confirmation, re-check state and authorization, prevent duplicates, report per-position outcomes. Do not claim closure without backend confirmation.

Pending orders: ID, symbol, side, type, quantity, price, status, time; actions View, Cancel (confirmation), Refresh.

## 7. Portfolio
Show balance, equity, available funds, used capital/margin (provider-defined), realized/unrealized P/L, exposure, and allocation by market/asset/strategy where supported.

Menus: Allocation, Drawdown, Trade History, Performance, Back.

## 8. Strategies
Show only registered strategies. Each: name, enabled state, supported markets/timeframes, regime compatibility (if available), signals, executed trades, win rate, net P/L, profit factor, max drawdown, status/errors.

Actions: Enable/Disable, Configuration, Performance, Backtest Results, Paper-Test. Audit changes. Never auto-enable live trading based on backtest performance.

## 9. Market Scanner
Supported categories: Forex, Crypto, Stocks. Do not expose unsupported instruments for trading.

Filters: Bullish, Bearish, Momentum, Breakout, Overbought/Oversold, High Volume, High Volatility, Trending, Possible Reversal.

Results: symbol, market, bias, score (if available), price/change, volume/volatility (if available), regime, strategy match, updated time.

Actions: Details, View Signal, Watchlist, Scan Again, Category Filter. Scanner results are analysis, not orders.

## 10. Risk Management
Show risk per trade, daily loss limit/current loss, drawdown, max/current positions, exposure limit/current exposure, leverage cap/current leverage, consecutive losses, cooldown, risk engine status, risk blocks/events.

Settings (only if backend supports): risk per trade, daily loss limit, max positions, exposure, leverage cap, cooldown, spread/slippage limits, volatility filters. Require confirmation for safety-critical changes and validate server-side. Telegram must not bypass risk rejections.

## 11. Trading Controls
- **Start:** Validate backend health/configuration; show mode and config.
- **Pause Entries:** Block new entries while continuing to monitor/manage existing positions and protective orders per policy.
- **Resume:** Verify engine, provider, risk configuration, and current state.
- **Stop:** Stop automated activity and clearly describe existing-position/order handling policy.
- **Emergency Stop:** Immediately block new order submissions and initiate the configured emergency policy. Do not assume closing all positions is always safest.
- **Restart:** Use supported service-control mechanism; verify state.

All controls require authorization, server-side validation, duplicate protection/idempotency, audit records, verified status, and confirmations for consequential actions.

## 12. Reports
Daily report (when available): starting/ending balance or equity, net P/L and %, realized/unrealized P/L, trades, wins/losses, win rate, profit factor, drawdown, best/worst trade and strategy, open positions, status.

Menus: Daily, Weekly, Monthly, Custom Period, Trade History, Strategy Comparison, Market Comparison, Risk Report, Drawdown, Export CSV / downloadable report (if implemented). Use authoritative backend calculations and clearly define period/timezone.

## 13. Backtesting and Paper Trading
Guided configuration: provider/market, symbol/universe, strategy, timeframe, dates, starting capital, risk settings, fees, slippage.

Results: return, net profit, win rate, profit factor, max drawdown, trades, average win/loss, expectancy, Sharpe (if correctly calculated), benchmark, equity curve, assumptions/warnings.

Run asynchronously. States: Queued / Running / Completed / Failed / Cancelled. Notify on completion. Paper trading is default for new/unvalidated strategies.

## 14. Notifications
Categories: new/expired signals, risk approval/rejection, order submitted/filled/partial/rejected/cancelled, position opened/closed, SL/TP, daily-loss warning, risk limit, cooldown, provider disconnect/reconnect, stale data, engine restart/error, backtest completion/failure, daily/weekly report.

Settings: categories, quiet hours, summary time, weekly summary, thresholds, timezone. Critical safety/execution/system-failure alerts must not be silently suppressed; define quiet-hour handling.

## 15. Settings
Trading: mode (live protected), default market/timeframes, session, strategies, risk.
Accounts/providers: connection status, account selection if supported, test connection, sync status; never show credentials.
Bot: language, timezone, notifications, reports.
System: engine/database/provider health, last sync, version, update status if supported.
Never display API keys, secrets, passwords, or private credentials in Telegram.

## 16. Security and Authorization
- Telegram user-ID allowlist or secure identity mapping.
- Roles (Admin/Trader/Viewer) if multi-user support exists.
- Authorization on every command and callback.
- Rate limits, callback expiry/validation, confirmations for dangerous actions.
- Audit log: user, action, timestamp, request, result.
- Duplicate/idempotency protection for trading actions.
- Safe error messages; no secrets or stack traces.
- Ability to revoke Telegram access.

Live activation requires protected confirmation and readiness checks: provider connection, account sync, risk limits, strategy configuration, and emergency controls. No casual one-button live activation.

## 17. Commands
`/start` welcome/menu; `/help` help; `/dashboard` overview; `/status` health; `/balance` account summary; `/positions` open positions; `/orders` pending orders; `/signals` recent signals; `/markets` overview; `/scan` scanner; `/strategies` strategy menu; `/risk` risk dashboard; `/performance` analytics; `/report` report menu; `/pause` pause entries; `/resume` resume after checks; `/stop` stop according to policy.

Commands must use the same authorization and confirmation flow as buttons and call the same backend services.

## 18. Menu Tree
- Dashboard: Account Overview, Performance, System Health, Daily P/L
- Signals: Latest, Strong, BUY, SELL, History
- Trading: Open Positions, Pending Orders, Trade History
- Portfolio: Balance/Equity, Allocation, Exposure, P/L
- Strategies: Active, Performance, Configuration, Backtest, Paper Test
- Markets: Forex, Crypto, Stocks, Scanner, Trending, Regime
- Risk: Dashboard, Settings, Events
- Controls: Start, Pause Entries, Resume, Stop, Emergency Stop
- Reports: Daily, Weekly, Monthly, Custom, Export
- Notifications
- Settings: Trading, Accounts/Providers, Bot, Security, System

## 19. Message Templates
**Signal:** direction/symbol/status, strategy/timeframe, entry/SL/TP, risk/reward, score if available, rationale/warnings, timestamp/freshness, buttons.

**Order:** ID, symbol/side/type, requested size/price, status, filled size/average price, safe provider response, timestamp.

**Position:** symbol/side, entry/current, size, P/L, SL/TP, strategy, status, actions.

**Error:** user-friendly description, component/provider, timestamp, whether trading is blocked, next step, reference ID. Never expose stack traces or secrets.

## 20. Implementation Phases
**Phase 1:** authorization, menu, dashboard, status, positions/orders, signals, basic alerts, pause/resume/stop with safe confirmations.

**Phase 2:** portfolio, position detail/close, order cancellation, risk dashboard, strategy menu.

**Phase 3:** reports, strategy performance, scanner, trade history/export.

**Phase 4:** backtests, paper-trading controls, notification preferences, advanced settings.

## 21. Acceptance Checklist
- [ ] Authorization on every command/callback
- [ ] Telegram and web dashboard share backend state
- [ ] No duplicate trading logic in handlers
- [ ] Values from authoritative backend services
- [ ] Data freshness visible
- [ ] Lists paginated
- [ ] Expired/stale callbacks handled
- [ ] Trading actions protected from duplicate execution
- [ ] Dangerous actions require confirmation
- [ ] All actions audited
- [ ] Failures reported truthfully
- [ ] Secrets never exposed
- [ ] Signal/order/position states distinguished
- [ ] Emergency policy defined, tested, and reported
- [ ] Paper mode remains default
- [ ] Live activation protected and readiness-checked
- [ ] Existing markets/features not broken
- [ ] Tests cover handlers, authorization, callbacks, state transitions, and errors

## 22. Coding Agent Instructions
First inspect the repository, Telegram framework, backend services/APIs, models, trading engine, authentication, and existing bot functionality. Do not assume paths, tables, or endpoints.

Reuse existing architecture and conventions. Implement incrementally, connect actions to backend services, add tests, and provide a report of screens, commands, callbacks, dependencies, tests, and remaining unavailable features.
