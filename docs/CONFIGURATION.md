# Configuration Architecture

This document explains the three configuration layers of **Money Machine** and how to
customize them for different deployment environments.

---

## 1. Code defaults (`app/trading_config.py`)

This is the **single source of truth** for every default, limit, and strategy
constant used by the bot. It is pure Python — no framework imports — so it can be
imported by models, services, brokers, the strategy engine, and the API without
circular dependencies.

### Sub-modules

| Module | Purpose |
|---|---|
| `TRADING_DEFAULTS` | All values written to a new ``bot_settings`` DB row on first start. Also the fallback for the Settings UI, REST API and Telegram. |
| `TRADING_LIMITS` | Validation bounds (`min`/`max`/`step`) shared by the HTML form, React UI, REST API and Telegram. |
| `BOOTSTRAP_FIELDS` | The subset of `TRADING_DEFAULTS` that can be overridden via ``.env`` at first start. |
| `VALID_TIMEFRAMES` | The complete list of allowed timeframes (`1m`, `5m`, `15m`, `30m`, `1h`, `4h`, `8h`, `1d`). |
| `TIMEFRAME_OPTIONS` | Shorter lists used by the UI for each strategy role (`trend`, `structure`, `entry`). |
| `STRATEGY` | All indicator periods, score weights, stop-model parameters, and trade‑management constants shared by the live engine (`confluence.py`) and the backtester (`backtest.py`). |
| `BACKTEST_DEFAULTS` | Backtest “days”, `min_days`, `max_days` used by the daily‑validation gate and the UI. |
| `RISK_GUARDRAILS` | Loss‑streak limits, cooldown hours, minimum notional, sizing factor, and qty precision used by `risk.py`. |
| `settings_metadata()` | Serializes the above into a dict that the UI (both Jinja and React) can consume, guaranteeing every frontend uses the same defaults/limits. |

### Changing a default permanently

Edit the relevant entry in `app/trading_config.py`. The change applies to every
environment on the next restart.

### Overriding for one deployment

Set the matching ``TRADING_*`` variable in ``.env`` **before the first start**.
The bootstrap code in `app/config.py` reads these variables and writes them into
the database only when the ``bot_settings`` row does not yet exist. After the
first start, the Settings UI / REST API / Telegram are the source of truth.

---

## 2. Environment bootstrap (``.env``)

Add ``TRADING_*`` variables to ``.env`` to control the *initial* configuration of
a fresh deployment (local, Docker, VPS, cPanel). Example excerpt (see ``.env.example``):

```env
# Trading bootstrap (optional)
TRADING_SYMBOLS=BTC/USDT:USDT,ETH/USDT:USDT,SOL/USDT:USDT,NAS100/USDT:USDT,XAU/USDT:USDT,XRP/USDT:USDT,JPY/USDT:USDT,USOIL/USDT:USDT
TRADING_TREND_TIMEFRAME=1d
TRADING_STRUCTURE_TIMEFRAME=1h
TRADING_ENTRY_TIMEFRAME=5m
TRADING_RISK_PCT=0.5
TRADING_MAX_DAILY_LOSS_PCT=2
TRADING_MAX_OPEN_POSITIONS=2
TRADING_MIN_SCORE=70
TRADING_LEVERAGE=3
TRADING_STARTING_BALANCE=1000
TRADING_TAKER_FEE_PCT=0.05
TRADING_SLIPPAGE_PCT=0.02
TRADING_SESSION_FILTER=false
TRADING_SESSION_START_UTC=7
TRADING_SESSION_END_UTC=21
```

* These values are **only** applied when the `bot_settings` row is created.
* After the first start, changing a value in ``.env`` has **no effect** until the
  database row is deleted or the `TRADING_CONFIG_SYNC=true` flag is used (not
  recommended for persistent deployments).
* Secrets (API keys, passwords, tokens) still belong in ``.env`` as always.

---

## 3. Runtime settings (SQLite `bot_settings` + Settings UI)

After the first start, every trading parameter lives in the SQLite `bot_settings`
row and can be edited from:

* The **Settings UI** (`/` or `/settings`).
* `PUT /api/v1/settings` (JSON payload).
* Telegram commands (`/risk 0.5`, `/mode paper`, etc.).

These values override the code defaults immediately, without a restart (except
for some scheduler/interval settings that require a restart).

### Hard safety limits enforced in code

Some limits are intentionally **not** configurable from the UI, so a stale or
manually edited row cannot re-create a dangerous book:

| Limit | Value | Behaviour |
|---|---:|---|
| Max open positions | 4 | Hard cap regardless of the database setting. |
| Risk per trade | 2.0% | The Settings UI and runtime clamp reject larger values. |
| Portfolio heat | 2.0% | Sum of open initial risk plus the new trade's planned risk. |
| Same-direction positions | 3 | Prevents one-sided correlated books. |
| Correlation group | 2 | Crypto majors, metals, indices, energy and FX are grouped. |
| Daily loss stop | Configured % | Includes realized **and open** PnL, flattens all positions and pauses new entries for the rest of the UTC day. |

The daily validation gate is per pair. A pair must pass both data coverage and
quality (minimum trades, positive return, profit factor ≥ 1.0 and bounded
drawdown). Failed pairs are excluded from new entries; their open positions are
still managed. A run with zero eligible pairs blocks all new entries.

---

## Migration from the old scattered configuration

| Old location | New centralized location | Notes |
|---|---|---|
| `app/models.py` column defaults | `app/trading_config.py` → `TRADING_DEFAULTS` | All `default=` now reference the central dict. |
| `app/services/settings.py` bounds & validation | `app/trading_config.py` → `TRADING_LIMITS` + `settings_metadata()` | UI min/max/step now come from this shared source. |
| `app/strategy/confluence.py` strategy constants | `app/trading_config.py` → `STRATEGY` | All EMA periods, ATR distances, score weights, stop-model params live here. |
| `app/strategy/backtest.py` backtest periods/weights | `app/trading_config.py` → `STRATEGY` + `BACKTEST_DEFAULTS` | Timeframe arguments now use settings; all hardcoded numbers replaced. |
| `app/services/risk.py` guardrails | `app/trading_config.py` → `RISK_GUARDRAILS` | Loss‑streak limits, cooldown, sizing factor, qty precision. |
| `app/brokers/paper.py` fee/slippage/leverage | `app/trading_config.py` → `TRADING_DEFAULTS` | Defaults read from config at instantiation. |
| `app/brokers/mexc.py` leverage default | `app/trading_config.py` → `TRADING_DEFAULTS` | Same as paper broker. |
| `app/routers/ui_api.py` / `dashboard.py` backtest defaults | `get_bot_settings()` + `BACKTEST_DEFAULTS` | Endpoints resolve `None` payload fields against the DB settings. |
| `app/services/daily_backtest.py` signature hash | `STRATEGY`, `ADAPTIVE`, `BACKTEST_DEFAULTS`, session and paper/live mode | Fingerprint covers every input that can change a historical result. |
| `app/services/daily_backtest.py` result storage | `DailyBacktestResult` table | Per-pair eligibility, quality metrics and errors are no longer truncated in `job_runs.message`. |
| `app/web.py` `base_context` | `settings_metadata()` | Jinja templates receive `config` dict with limits/timeframe options. |
| `templates/settings.html` & `templates/backtest.html` | `config.limits.*`, `config.timeframe_options.*` | Min/max/step and select options driven by backend metadata. |
| `.env` hardcoded trading values | `TRADING_*` env vars (optional) | Only seed a fresh DB; UI remains source of truth thereafter. |
| `docs/SYSTEMS_DOCUMENTATION.md` config section | Updated to reference the new layers | See the “Configuration layers” section (10.1). |

---

## How to configure in any environment

| Target | What to edit | When it takes effect |
|---|---|---|
| **Change a default for *all* deployments** | Edit `app/trading_config.py` | Next process restart |
| **Configure a *single* fresh deployment (Docker, VPS, cPanel)** | Add ``TRADING_*`` vars to ``.env`` **before** `docker compose up` / first run | Applied only on first DB creation |
| **Change a setting while running** | Use the Settings UI, `PUT /api/v1/settings`, or Telegram `/risk` | Immediate effect (some scheduler settings need restart) |
| **Expose new limits to the UI** | Add entries to `TRADING_LIMITS` in `app/trading_config.py`; the Jinja `{{ config.limits.xxx.min }}` and React `config.limits.xxx.min` will automatically pick them up (no frontend change needed beyond using the `config` object) | Next restart |
| **Add a new strategy constant** | Add to `STRATEGY` dict in `app/trading_config.py`; then update `confluence.py` and `backtest.py` to reference it | Next restart; also update `docs/CONFIGURATION.md` if you want to document it |

---

## Frequently asked questions

**Q:** I set ``TRADING_RISK_PCT=1.0`` in ``.env`` but the bot still uses 0.5%.
**A:** Bootstrap values are applied only when the ``bot_settings`` row is *created*.
If the row already exists (existing DB), the UI or API must be used to change it.

**Q:** I want the backtest to use the *current* timeframes from settings instead of hardcoded "15m/1h/4h".
**A:** The backtest endpoints (`/api/v1/backtest` and `/api/advanced/candles`) now read
``settings.entry_timeframe``, ``settings.structure_timeframe``, ``settings.trend_timeframe``
from the database and pass them to the runner. The UI already sends those values;
if you change them in Settings, the backtest will use the new timeframes.

**Q:** Can I expose a new trading parameter to the React SettingsPage without a frontend change?
**A:** Yes — add the parameter to `TRADING_DEFAULTS` and `TRADING_LIMITS` in
``app/trading_config.py``. The `settings_metadata()` function will include it,
and both the Jinja templates (`{{ config.limits.xxx.min }}`) and the React
SettingsPage (via `system?.config`) will pick it up automatically. You only need
to add a form field if you want users to edit it; the backend validation and
defaults will already be in place.

**Q:** I accidentally set ``TRADING_CONFIG_SYNC=true`` and now my UI changes are
overwritten on every restart. How do I recover?
**A:** Set ``TRADING_CONFIG_SYNC=false`` in ``.env`` and either (a) delete the
``bot_settings`` row so the bootstrap can re‑seed from ``.env``, or (b) use the
Settings UI to re‑apply your desired values. The `TRADING_CONFIG_SYNC` flag is
**disabled by default** and not recommended for persistent deployments.

---
*For a high‑level overview of all configuration layers, see
`docs/SYSTEMS_DOCUMENTATION.md` section "10.1 Configuration layers".*