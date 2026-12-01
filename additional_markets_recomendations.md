# Additional Markets Recommendations

## Purpose

MONey Machine is a self‑hosted algorithmic trading bot whose current
execution layer is **crypto‑derivatives‑only** — it connects to MEXC (and
optionally Binance/Bybit/Pepperstone/cTrader via ccxt) for perpetual‑futures
markets.  All market‑data fetching and order routing go through that
single‑exchange connector stack.  The system does **not** ship native adapters
for equities, ETFs, or traditional FX spot/futures.

The goal of this document is to:

* make the current market scope explicit,
* catalog the additional market families that could be added in a phased
  manner, and
* provide a concrete, non‑breaking roadmap that re‑uses the existing
  architecture wherever possible.

> **Important:** Do not make breaking changes to currently working markets.
> Any new market class must be introduced behind its own adapter, its own
> broker configuration, and its own UI / risk settings — all behind a
> “paper‑only” flag until a dedicated backtest gate validates the strategy
> on that instrument class.

---

## 1. Current market scope

| Asset class | Exchange / data source | Execution adapter | Notes |
|------------|----------------------|-------------------|-------|
| Crypto perpetual futures (USDT‑M) | MEXC (primary) via ccxt | `app/brokers/mexc.py` | Live & paper; core of the system |
| Spot BTC/ETH/alt‑coin price data | Binance, Bybit (via `app/services/market.py`) | read‑only market data | Used for scanner price feeds only |
| Forex / CFD rate data | Pepperstone / cTrader (via ccxt) | read‑only market data | No execution adapter |
| Stocks / ETFs | None (planned) | **None** | Will require a new broker adapter (e.g. Interactive Brokers, Alpaca, Polygon) |

The system therefore supports **paper‑trading and live‑trading of crypto
perpetuals** on MEXC (and any other ccxt‑compatible exchange configured).  All
existing scans, signals, and trades operate on those symbols.

---

## 2. Recommended additions – phased plan

### Phase 1 – ETFs and Funds (highest priority)

Add exchange‑traded funds that are available on stock‑exchange brokers.

* **Examples:** SPY, QQQ, VOO; sector ETFs (technology, energy, healthcare);
  international ETFs (IEFA, VXUS).
* **Implementation:** create a new broker adapter (e.g. `alpaca` or
  `interactivebrokers`) that exposes `open_position`, `close_position`,
  `fetch_positions`, and `cancel_protective_orders`.  The adapter should
  operate in **paper mode** by default; live keys must be approved by the
  operator.
* **UI impact:** extend the existing scanner / signal UI to recognise an
  `instrument_type == "etf"` flag, display the fund name, and expose the
  existing risk knobs (risk %, max position, stop / TP) unchanged.
* **Risk / portfolio:** the existing risk engine already enforces
  `max_open_positions`, `max_daily_loss_pct`, and notional caps — reuse
  those for ETFs.  Add a new `RISK_GUARDRAILS["max_etf_exposure_pct"]`
  default of 20% of equity if the operator wishes to limit sector
  concentration.
* **Backtest:** the daily backtest gate already runs on every configured
  symbol; when a new broker is added, `run_backtest` will automatically
  include those symbols.  No code change required beyond the adapter.

### Phase 2 – Forex and CFD brokers

Add traditional FX majors and CFDs (EUR/USD, GBP/USD, USD/JPY, etc.) as
well as index CFDs (US500, DE40).

* **Implementation:** another broker adapter (e.g. `pepperstone` or
  `fxcm`).  The adapter re‑uses the same `Analysis` dataclass; stop /
  take‑profit logic is identical.  Configure the same ATR‑based trailing
  stop and the same risk multipliers.
* **Regime impact:** Forex sessions (London, New York) add a time‑filter
  that can be added to the existing session gate without changing the
  strategy core.
* **UI impact:** the dashboard already shows `symbol`, `price`, `side`,
  `stop`, `take_profit`.  Add a `session_filter` toggle for FX.

### Phase 3 – Spot crypto & options (future)

* **Spot crypto** – already have market data feeds; execution would need
  a separate “spot” broker (different order type: market, limit, post‑only).
* **Options** – a completely different exercise/assignment model.  Keep as
  a separate adapter class; do not share the same stop‑loss logic because
  options have distinct greeks‑based risk.

---

## 3. Architecture checklist for any new market

| Checklist item | Description |
|----------------|-------------|
| **Broker adapter** | New class under `app/brokers/` implementing `open_position`, `close_position`, `fetch_positions`, `cancel_protective_orders`. |
| **Instrument classification** | Add `instrument_type` column (or tag) to `BotSetting` / `Trade` / `ScanResult` so the UI can show “ETF / Forex / Crypto”. |
| **Market data** | Extend `app/services/market.py` `fetch_ticker_metrics` if bid/ask spreads are needed for the new venue; keep the existing price feed for scanner display. |
| **Risk guards** | Add any new guardrails to `app/trading_config.py` (e.g. `max_forex_exposure_pct`).  Existing guards (`max_open_positions`, `max_daily_trades`) apply automatically. |
| **Dashboard / API** | Update `SignalItem`, `ScanResult`, `Trade` models (columns) and the JSON serialisers in `ui_api.py` and `advanced_dashboard.py` so the new instrument type appears in tables and charts. |
| **Backtest** | The daily backtest gate (`daily_backtest.py`) uses `run_backtest` from `app/strategy/backtest.py` which already iterates over configured symbols.  No change required beyond the adapter. |
| **Paper‑only gate** | Until a dedicated backtest suite exists for the new market, set the broker's `paper_mode = True` by default.  The adaptive engine already disables breakout/mean‑reversion alternatives in live mode (`allow_alternatives = settings.paper_mode`). |
| **Telegram docs** | Update `telegram_bot.py` menu if a new doc (`docs.html`) is added for the new market class. |

---

## 4. TL;DR – What to do today

1. **Read the existing docs** – the three markdown files in the repo
   (`adaptive_trading_strategy.md`, `Additional_Markets_Recommendations.md`,
   `FULL_SYSTEM_UPDATE_PLAN.md`) describe the current state and the
   prioritised remediation plan.
2. **Run the daily backtest gate** (`python -m pytest` or the `/daily_backtest`
   endpoint) to confirm the core SMC strategy is healthy on the existing
   crypto symbols.
3. **If you want to add ETFs** – spin up a new broker adapter (e.g. Alpaca)
   following the pattern of `app/brokers/mexc.py`.  Set
   `instrument_type = "etf"` on the bot‑settings row.  No other code changes
   are needed; the existing risk, scan, and dashboard layers will pick up the
   new symbols automatically.
4. **Do not enable live execution** for any new market until the operator
   has:
   * approved API keys,
   * run a paper‑trading period of at least two weeks,
   * verified that the daily backtest gate produces stable results,
   * and committed the adapter to the repository with proper tests.

---

## 5. Acknowledgments

This guidance follows the same conservative principles that govern the rest
of MONey Machine:

* **No breaking changes** to existing markets.
* **Paper‑only by default** for any new entry engine (breakout, mean‑reversion,
  volatility‑scaled).
* **Regime‑aware** – any new market must respect the same regime detection
  (`app/strategy/regime.py`) and the same confidence / risk‑multiplier
  mechanisms.
* **Full‑stack visibility** – model changes flow through to UI, API,
  Telegram, and risk engine in a single coordinated update.

--- 

*End of document.*