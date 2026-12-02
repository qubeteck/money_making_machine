"""Regression tests for the P1 long-signal fixes.

These tests are intentionally synthetic and offline.  They lock in the two
behaviours that made the long side unreachable:

* a bullish trend may pull back below EMA20/EMA50 while price is still above
  the long-term EMA, and
* a counter-trend CHoCH during that pullback is context, not a hard veto.
"""

from __future__ import annotations

from app.strategy.confluence import _strategy_label, analyze
from app.strategy.regime import classify_regime
from app.strategy.structure import StructureEvent, last_aligned_event
from app.strategy.types import Candle, history_days
from app.trading_config import TRADING_DEFAULTS


def _candles(closes: list[float], tf_seconds: int, volumes: list[float] | None = None) -> list[Candle]:
    candles: list[Candle] = []
    for index, close in enumerate(closes):
        open_ = closes[index - 1] if index else close
        if close >= open_:
            high = close + 0.5
            low = open_ - 0.1
        else:
            high = open_ + 0.1
            low = close - 0.5
        volume = 1.0 if volumes is None else volumes[index]
        candles.append(
            Candle(
                ts=index * tf_seconds,
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=volume,
            )
        )
    return candles


def _segment(start: float, end: float, count: int) -> list[float]:
    step = (end - start) / count
    return [start + step * (index + 1) for index in range(count)]


def _synthetic_pullback() -> tuple[list[Candle], list[Candle], list[Candle]]:
    """A bullish 4h trend with a 1h counter-trend CHoCH and a 15m long trigger."""
    trend_closes = _segment(100, 212, 280) + _segment(212, 183, 20)
    trend = _candles(trend_closes, 14400)

    structure_closes = (
        _segment(100, 150, 80)
        + _segment(150, 140, 15)
        + _segment(140, 180, 45)
        + _segment(180, 170, 15)
        + _segment(170, 210, 55)
        + _segment(210, 200, 15)
        + _segment(200, 220, 35)
        + _segment(220, 215, 8)
        + _segment(215, 235, 12)
        + _segment(235, 200, 12)
        + _segment(200, 202, 8)
    )
    structure = _candles(structure_closes, 3600)

    entry_closes = (
        _segment(180, 200, 200)
        + _segment(200, 190, 20)
        + _segment(190, 193, 5)
        + _segment(193, 188, 7)
        + _segment(188, 196, 8)
    )
    volumes = [1.0] * len(entry_closes)
    for index in range(len(volumes) - 8, len(volumes)):
        volumes[index] = 2.0
    entry = _candles(entry_closes, 900, volumes)
    return trend, structure, entry


def test_counter_trend_event_does_not_hide_aligned_structure() -> None:
    events = [
        StructureEvent(index=5, ts=5, kind="BOS", direction=1, level=100.0, close=101.0),
        StructureEvent(index=20, ts=20, kind="CHoCH", direction=-1, level=95.0, close=94.0),
    ]

    aligned = last_aligned_event(events, direction=1, max_age_bars=30, candle_count=30)
    assert aligned is not None
    assert aligned.index == 5
    assert aligned.direction == 1

    # The same event is stale when the caller uses a tighter window.
    assert last_aligned_event(events, direction=1, max_age_bars=10, candle_count=30) is None


def test_regime_stays_bullish_during_pullback_below_ema20() -> None:
    state = classify_regime(
        price=97.0,
        ema_fast=100.0,
        ema_slow=98.0,
        ema_trend=90.0,
        adx_value=30.0,
        rsi_value=50.0,
        atr_value=1.0,
        atr_pct=1.0,
        atr_percentile=0.5,
        volume_ratio=1.0,
        breakout_up=False,
        breakout_down=False,
        structure_direction=-1,
    )

    assert state.direction == 1
    assert state.regime == "trending_bullish"


def test_short_timeframe_defaults_and_history_window() -> None:
    assert TRADING_DEFAULTS["trend_timeframe"] == "1d"
    assert TRADING_DEFAULTS["structure_timeframe"] == "1h"
    assert TRADING_DEFAULTS["entry_timeframe"] == "5m"
    assert TRADING_DEFAULTS["session_filter"] is False

    # A 90-day backtest on a daily trend needs 200 warm-up daily candles.
    assert history_days("1d", 200) == 200
    assert history_days("4h", 200) == 34
    assert history_days("1h", 200) == 9


def test_primary_strategy_label_is_stable() -> None:
    assert _strategy_label() == "trend_pullback"
    assert (
        _strategy_label(
            regime=None,
            structure_zone=True,
            entry_zone=True,
            momentum_ok=True,
            volume_ok=True,
        )
        == "trend_pullback"
    )


def test_synthetic_bullish_pullback_produces_a_long() -> None:
    trend, structure, entry = _synthetic_pullback()

    analysis, diagnostics = analyze(
        symbol="TEST/USDT:USDT",
        candles_by_tf={"4h": trend, "1h": structure, "15m": entry},
        trend_tf="4h",
        structure_tf="1h",
        entry_tf="15m",
        min_score=60.0,
        session_filter=False,
        min_confidence=0.0,
        adaptive=False,
    )

    assert diagnostics.status == "signal"
    assert analysis is not None
    assert analysis.side == "long"
    assert analysis.strategy == "trend_pullback"
    assert "latest CHoCH bearish" in analysis.structure
    assert "CHoCH bullish" in analysis.trigger
    # The counter-trend 1h CHoCH is penalised, not treated as a veto.
    assert analysis.components["HTF structure"] == 10
