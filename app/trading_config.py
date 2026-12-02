"""Single source of truth for trading defaults, limits and strategy constants.

This module deliberately has **no application imports** so it can be used by
models, services, brokers, the strategy engine and the API without circular
imports.

There are three configuration layers:

1. **Code defaults** (this file) — used when a database is created and as the
   fallback for every validation rule.
2. **Environment bootstrap** (``TRADING_*`` variables in ``.env``) — applied
   only when the ``bot_settings`` row is created for the first time. This lets
   a fresh local, Docker, VPS or cPanel deployment start with the right values
   without editing code.
3. **Runtime settings** (SQLite ``bot_settings`` + the Settings UI / REST API /
   Telegram) — the source of truth after the first start.

To change a default permanently, edit this file. To change one deployment, set
the matching ``TRADING_*`` variable in ``.env`` before the first start, or use
the Settings UI at any time.
"""

from __future__ import annotations

from typing import Any, Final

# ---------------------------------------------------------------------------
# Timeframes
# ---------------------------------------------------------------------------

VALID_TIMEFRAMES: Final[tuple[str, ...]] = (
    "1m",
    "5m",
    "15m",
    "30m",
    "1h",
    "4h",
    "8h",
    "1d",
)

# The dashboard uses these shorter lists for each strategy role. The API still
# accepts every entry in VALID_TIMEFRAMES for custom deployments.
TIMEFRAME_OPTIONS: Final[dict[str, tuple[str, ...]]] = {
    "trend": ("1h", "4h", "8h", "1d"),
    "structure": ("15m", "30m", "1h", "4h"),
    "entry": ("1m", "5m", "15m", "30m"),
}

# ---------------------------------------------------------------------------
# Editable trading settings
# ---------------------------------------------------------------------------

# These are the values written to a new ``bot_settings`` row. They are also the
# fallback defaults for the Settings UI, the REST API and Telegram.
TRADING_DEFAULTS: Final[dict[str, Any]] = {
    "symbols": "BTC/USDT:USDT,ETH/USDT:USDT,SOL/USDT:USDT,NAS100/USDT:USDT,XAU/USDT:USDT,XRP/USDT:USDT,JPY/USDT:USDT,USOIL/USDT:USDT",
    # Main strategy timeframes: daily bias, hourly structure, 5-minute entry.
    "trend_timeframe": "1d",
    "structure_timeframe": "1h",
    "entry_timeframe": "5m",
    "risk_pct": 0.5,
    "max_daily_loss_pct": 2.0,
    "max_open_positions": 2,
    "min_score": 70.0,
    "leverage": 3,
    "starting_balance": 1000.0,
    "taker_fee_pct": 0.05,
    "slippage_pct": 0.02,
    # Off by default: the scanner runs 24/7 unless the operator opts in.
    "session_filter": False,
    "session_start_utc": 7,
    "session_end_utc": 21,
    # Operational defaults. They are not bootstraped from the environment.
    "paper_mode": True,
    "paused": False,
}

# Validation bounds shared by the HTML form, the React UI, the REST API and
# Telegram. ``step`` is only used by the UI.
TRADING_LIMITS: Final[dict[str, dict[str, Any]]] = {
    # A single trade must never be able to consume the whole daily loss
    # budget.  The portfolio heat cap below enforces the same rule at runtime.
    "risk_pct": {"min": 0.05, "max": 2.0, "step": 0.01, "label": "Risk per trade %"},
    "max_daily_loss_pct": {
        "min": 0.1,
        "max": 20.0,
        "step": 0.1,
        "label": "Daily loss stop %",
    },
    "max_open_positions": {
        "min": 1,
        "max": 4,
        "step": 1,
        "label": "Max open positions",
        "integer": True,
    },
    "min_score": {"min": 0.0, "max": 100.0, "step": 1, "label": "Minimum confluence score"},
    "leverage": {"min": 1, "max": 50, "step": 1, "label": "Leverage cap", "integer": True},
    "starting_balance": {
        "min": 10.0,
        "max": 10_000_000.0,
        "step": 10,
        "label": "Paper starting balance",
    },
    "taker_fee_pct": {"min": 0.0, "max": 1.0, "step": 0.01, "label": "Taker fee % / side"},
    "slippage_pct": {"min": 0.0, "max": 1.0, "step": 0.01, "label": "Slippage % / fill"},
    "session_start_utc": {
        "min": 0,
        "max": 23,
        "step": 1,
        "label": "Session start hour (UTC)",
        "integer": True,
    },
    "session_end_utc": {
        "min": 0,
        "max": 23,
        "step": 1,
        "label": "Session end hour (UTC)",
        "integer": True,
    },
}

# Fields accepted from the environment bootstrap and the settings API. Paper
# mode and paused are operational actions, not startup configuration.
BOOTSTRAP_FIELDS: Final[tuple[str, ...]] = (
    "symbols",
    "trend_timeframe",
    "structure_timeframe",
    "entry_timeframe",
    "risk_pct",
    "max_daily_loss_pct",
    "max_open_positions",
    "min_score",
    "leverage",
    "starting_balance",
    "taker_fee_pct",
    "slippage_pct",
    "session_filter",
    "session_start_utc",
    "session_end_utc",
)

# ---------------------------------------------------------------------------
# Backtest defaults
# ---------------------------------------------------------------------------

BACKTEST_DEFAULTS: Final[dict[str, Any]] = {
    "days": 90,
    "min_days": 5,
    "max_days": 180,
    # Quality gates applied after coverage validation.  A pair is eligible for
    # new entries only when it has a positive, sufficiently sampled edge.
    "min_trades": 20,
    "min_return_pct": 0.0,
    "min_profit_factor": 1.0,
    "max_drawdown_pct": 20.0,
}

# ---------------------------------------------------------------------------
# Strategy constants
# ---------------------------------------------------------------------------

# Shared by app/strategy/confluence.py (live scans) and
# app/strategy/backtest.py (historical simulation). Keeping them together
# guarantees that a backtest uses the same rules as the live engine.
STRATEGY: Final[dict[str, Any]] = {
    # Indicator periods and warm-up requirements.
    "ema_fast": 20,
    "ema_slow": 50,
    "ema_trend": 200,
    "atr_period": 14,
    "volume_lookback": 20,
    "min_trend_candles": 205,
    "min_structure_candles": 60,
    "min_entry_candles": 60,
    # Higher-timeframe structure.
    "structure_max_age_bars": 30,
    # A counter-trend CHoCH/BOS after the aligned event is normal during a
    # pullback.  It reduces confluence instead of vetoing the setup.
    "structure_conflict_penalty": 10,
    "structure_zone_distance_atr": 2.0,
    "structure_zone_max_age_bars": 500,
    "fvg_gap_structure_atr": 0.12,
    # Entry-timeframe trigger and zones.
    "trigger_max_age_bars": 10,
    "entry_zone_distance_atr": 1.2,
    "entry_zone_max_age_bars": 200,
    "fvg_gap_entry_atr": 0.08,
    "max_ema_distance_atr": 2.8,
    "pullback_lookback": 8,
    "pullback_buffer_atr": 0.35,
    "volume_multiplier": 1.1,
    # Stop model.
    "stop_buffer_atr": 0.35,
    "stop_min_atr": 0.6,
    "stop_max_atr": 4.0,
    "stop_fallback_atr": 3.0,
    "stop_swing_atr": 0.8,
    "stop_recent_bars": 6,
    # Confluence score weights (must total 100).
    "score_trend": 25,
    "score_momentum": 10,
    "score_structure": 20,
    "score_structure_zone": 15,
    "score_trigger": 15,
    "score_entry_zone": 10,
    "score_volume": 5,
    # Trade management.
    "rr_target": 2.0,
    "max_hold_bars": 96,
    # Live scan history windows.  The backtester uses the same windows so the
    # regime detector sees the same amount of context in both modes.
    "live_trend_candles": 320,
    "live_structure_candles": 320,
    "live_entry_candles": 240,
    # Backtest warm-up indexes and sizing floor.
    "backtest_min_entry_candles": 100,
    "backtest_min_trend_index": 200,
    "backtest_min_structure_index": 50,
    "backtest_min_entry_index": 59,
    "backtest_entry_warmup_bars": 60,
    "backtest_min_notional_usdt": 5.0,
}

# ---------------------------------------------------------------------------
# Market-regime detection
# ---------------------------------------------------------------------------

# These constants drive ``app/strategy/regime.py``.  They are intentionally
# conservative: a "trending" label requires both EMA alignment and an ADX
# reading above the weak/strong boundary.  Volatility is classified by the
# percentile of recent ATR%, not by a single hard-coded percentage, so the
# same rules work across BTC, ETH, gold and index CFDs.
REGIME: Final[dict[str, Any]] = {
    "adx_period": 14,
    "adx_weak": 18.0,
    "adx_trend": 25.0,
    "rsi_period": 14,
    "bollinger_period": 20,
    "bollinger_std": 2.0,
    "breakout_lookback": 20,
    "breakout_volume_multiplier": 1.2,
    "atr_percentile_lookback": 120,
    "high_vol_percentile": 0.85,
    "low_vol_percentile": 0.25,
    "extreme_vol_percentile": 0.97,
    "min_trend_candles": 60,
    "min_structure_candles": 30,
    "min_entry_candles": 30,
}

# ---------------------------------------------------------------------------
# Adaptive strategy layer
# ---------------------------------------------------------------------------

# The adaptive layer keeps the proven multi-timeframe SMC strategy as the
# primary entry engine.  Regime detection decides whether the environment is
# suitable, scales risk, and can hand control to the breakout / mean-reversion
# candidates.  Alternative entries are disabled by default: the live engine
# and backtests trade the primary trend-pullback strategy only.
ADAPTIVE: Final[dict[str, Any]] = {
    "enabled": True,
    # A signal must clear both the confluence score and this confidence floor.
    "min_confidence": 55.0,
    # Risk is multiplied by these factors when volatility is elevated.
    "high_vol_risk_multiplier": 0.5,
    "extreme_vol_risk_multiplier": 0.25,
    # Alternative entry engines remain available for explicit experiments,
    # but callers must opt in; live scans and backtests pass False.
    "breakout_stop_atr": 1.0,
    "breakout_min_adx": 18.0,
    "mean_reversion_stop_atr": 0.9,
    "mean_reversion_rr": 1.5,
    "mean_reversion_max_adx": 22.0,
    # Exit management.
    "trailing_stop_enabled": True,
    "trailing_trigger_r": 1.0,
    "trailing_atr_mult": 1.5,
    # Execution-quality guards.
    "max_spread_pct": 0.15,
    "min_quote_volume_usdt": 5_000_000.0,
    "max_daily_trades": 12,
}

# ---------------------------------------------------------------------------
# Risk guardrails
# ---------------------------------------------------------------------------

RISK_GUARDRAILS: Final[dict[str, Any]] = {
    "loss_streak_limit": 3,
    "loss_streak_lookback": 5,
    "loss_streak_cooldown_hours": 6,
    "min_notional_usdt": 5.0,
    "max_stop_pct": 4.0,
    "leverage_notional_factor": 0.95,
    "qty_precision": 6,
    # Hard portfolio limits.  These override a larger database setting so a
    # stale or manually edited row cannot re-create the one-sided 10-position
    # book that produced the November drawdown.
    "max_open_positions_hard_cap": 4,
    "max_portfolio_heat_pct": 2.0,
    "max_same_direction_positions": 3,
    "max_positions_per_group": 2,
    "correlation_groups": {
        "crypto_majors": ("BTC", "ETH", "SOL", "XRP"),
        "metals": ("XAU", "XAG"),
        "indices": ("NAS100", "SPY", "SPX", "US30", "US500"),
        "energy": ("USOIL", "WTI", "BRENT"),
        "fx": ("JPY", "EUR", "GBP", "AUD", "CAD", "CHF"),
    },
    "max_spread_pct": float(ADAPTIVE["max_spread_pct"]),
    "min_quote_volume_usdt": float(ADAPTIVE["min_quote_volume_usdt"]),
    "max_daily_trades": int(ADAPTIVE["max_daily_trades"]),
}
