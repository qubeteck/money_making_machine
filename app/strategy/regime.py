"""Market-regime classification for the adaptive strategy layer.

The regime detector answers one question before any entry is considered:

    "Is the current environment suitable for the strategy that is about to
    produce a signal?"

It deliberately reuses the same indicators and candle data as the rest of the
strategy package.  No new market-data source is introduced, and every value is
computed from closed candles only, so the live engine and the backtester see
the same information.

Regimes
-------
``trending_bullish`` / ``trending_bearish``
    EMA alignment plus a directional ADX reading.
``breakout``
    Price closed beyond the recent range with expanding volume.
``ranging``
    Weak ADX and no EMA alignment.
``high_volatility`` / ``low_volatility``
    Directionless markets with ATR% in the extreme percentiles.
``uncertain``
    Conflicting or incomplete information.  The engine must not trade.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from app.strategy import indicators
from app.strategy.structure import detect_structure, detect_swings
from app.strategy.types import Candle
from app.trading_config import REGIME


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass(slots=True)
class RegimeState:
    regime: str = "uncertain"
    direction: int = 0
    confidence: float = 0.0
    adx: float = 0.0
    rsi: float = 50.0
    atr: float = 0.0
    atr_pct: float = 0.0
    atr_percentile: float = 0.5
    volatility: str = "normal"
    ema_fast: float | None = None
    ema_slow: float | None = None
    ema_trend: float | None = None
    volume_ratio: float = 0.0
    breakout_up: bool = False
    breakout_down: bool = False
    structure_direction: int = 0
    reasons: list[str] = field(default_factory=list)

    @property
    def tradeable(self) -> bool:
        return self.regime != "uncertain" and self.volatility != "extreme"

    @property
    def risk_multiplier(self) -> float:
        if self.volatility == "extreme":
            return 0.0
        if self.volatility == "high":
            return 0.5
        return 1.0


def classify_regime(
    *,
    price: float,
    ema_fast: float | None,
    ema_slow: float | None,
    ema_trend: float | None,
    adx_value: float,
    rsi_value: float,
    atr_value: float,
    atr_pct: float,
    atr_percentile: float,
    volume_ratio: float,
    breakout_up: bool,
    breakout_down: bool,
    structure_direction: int = 0,
) -> RegimeState:
    """Classify a market from already-computed indicator values.

    Keeping this function pure makes it reusable by the live analyser and by
    the backtester, and easy to unit-test without constructing candles.
    """
    reasons: list[str] = []

    # Trend bias follows the slow-EMA relationship and price's position
    # relative to the long-term EMA.  The old rule also required price above
    # EMA20, which classified every healthy pullback as "no trend" and blocked
    # the primary engine before it could see the setup.
    bullish = (
        ema_slow is not None
        and ema_trend is not None
        and ema_slow > ema_trend
        and price > ema_trend
    )
    bearish = (
        ema_slow is not None
        and ema_trend is not None
        and ema_slow < ema_trend
        and price < ema_trend
    )

    direction = 1 if bullish else (-1 if bearish else 0)

    if atr_percentile >= float(REGIME["extreme_vol_percentile"]):
        volatility = "extreme"
    elif atr_percentile >= float(REGIME["high_vol_percentile"]):
        volatility = "high"
    elif atr_percentile <= float(REGIME["low_vol_percentile"]):
        volatility = "low"
    else:
        volatility = "normal"

    adx_weak = float(REGIME["adx_weak"])
    adx_trend = float(REGIME["adx_trend"])

    if breakout_up and direction >= 0:
        regime = "breakout"
        direction = 1
    elif breakout_down and direction <= 0:
        regime = "breakout"
        direction = -1
    elif adx_value >= adx_trend and direction != 0:
        regime = "trending_bullish" if direction == 1 else "trending_bearish"
    elif direction == 0 and adx_value < adx_trend:
        regime = "ranging"
    elif direction != 0 and adx_value >= adx_weak:
        regime = "trending_bullish" if direction == 1 else "trending_bearish"
    elif volatility == "high":
        regime = "high_volatility"
    elif volatility == "low":
        regime = "low_volatility"
    else:
        regime = "uncertain"

    confidence = 30.0
    if direction != 0:
        confidence += min(35.0, adx_value * 1.1)
        if ema_trend is not None:
            confidence += 10.0
        if structure_direction == direction:
            confidence += 10.0
        if volume_ratio >= 1.0:
            confidence += 5.0
        if regime == "breakout":
            confidence += 5.0
    else:
        confidence -= 5.0
    if volatility == "extreme":
        confidence -= 15.0
    elif volatility == "high":
        confidence -= 5.0
    if regime == "ranging":
        confidence = max(confidence, 100.0 - adx_value * 2.5)
    confidence = _clamp(confidence, 5.0, 95.0)

    if direction == 1:
        reasons.append("EMA alignment is bullish")
    elif direction == -1:
        reasons.append("EMA alignment is bearish")
    else:
        reasons.append("EMA alignment is mixed")
    reasons.append(f"ADX {adx_value:.1f} ({'trending' if adx_value >= adx_trend else 'weak'})")
    reasons.append(f"Volatility {volatility} (ATR {atr_pct:.2f}%, {atr_percentile:.0%} percentile)")
    if breakout_up:
        reasons.append("Price closed above the recent range high with volume")
    if breakout_down:
        reasons.append("Price closed below the recent range low with volume")
    if structure_direction == 1:
        reasons.append("Structure is bullish")
    elif structure_direction == -1:
        reasons.append("Structure is bearish")

    return RegimeState(
        regime=regime,
        direction=direction,
        confidence=confidence,
        adx=adx_value,
        rsi=rsi_value,
        atr=atr_value,
        atr_pct=atr_pct,
        atr_percentile=atr_percentile,
        volatility=volatility,
        ema_fast=ema_fast,
        ema_slow=ema_slow,
        ema_trend=ema_trend,
        volume_ratio=volume_ratio,
        breakout_up=breakout_up,
        breakout_down=breakout_down,
        structure_direction=structure_direction,
        reasons=reasons,
    )


def detect_regime(
    candles_by_tf: dict[str, Sequence[Candle]],
    trend_tf: str,
    entry_tf: str,
    structure_tf: str | None = None,
) -> RegimeState:
    """Classify the market using closed candles from the configured timeframes."""
    trend = list(candles_by_tf.get(trend_tf, []))
    entry = list(candles_by_tf.get(entry_tf, []))
    if len(trend) < int(REGIME["min_trend_candles"]) or len(entry) < int(
        REGIME["min_entry_candles"]
    ):
        return RegimeState(
            regime="uncertain",
            reasons=["Not enough closed candles to classify the market"],
        )

    closes = [c.close for c in trend]
    highs = [c.high for c in trend]
    lows = [c.low for c in trend]
    volumes = [c.volume for c in trend]
    price = closes[-1]
    if price <= 0:
        return RegimeState(regime="uncertain", reasons=["Invalid market price"])

    ema_fast = indicators.ema(closes, 20)[-1]
    ema_slow = indicators.ema(closes, 50)[-1]
    ema_trend = indicators.ema(closes, 200)[-1]
    adx_series = indicators.adx(
        highs, lows, closes, int(REGIME["adx_period"])
    )
    atr_series = indicators.atr(
        highs, lows, closes, int(REGIME["adx_period"])
    )
    adx_value = adx_series[-1] or 0.0

    atr_values = [
        (value / closes[i]) * 100.0
        for i, value in enumerate(atr_series)
        if value is not None and closes[i] > 0
    ]
    atr_pct = atr_values[-1] if atr_values else 0.0
    recent_atr = atr_values[-int(REGIME["atr_percentile_lookback"]) :]
    atr_percentile = indicators.percentile_rank(recent_atr, atr_pct)

    volume_avg = indicators.volume_sma(volumes, 20)[-1] or 0.0
    volume_ratio = volumes[-1] / volume_avg if volume_avg > 0 else 0.0

    lookback = int(REGIME["breakout_lookback"])
    breakout_up = False
    breakout_down = False
    if len(closes) > lookback + 1:
        prior_high = max(highs[-lookback - 1 : -1])
        prior_low = min(lows[-lookback - 1 : -1])
        enough_volume = volume_ratio >= float(REGIME["breakout_volume_multiplier"])
        breakout_up = price > prior_high and enough_volume
        breakout_down = price < prior_low and enough_volume

    entry_closes = [c.close for c in entry]
    rsi_value = indicators.rsi(
        entry_closes, int(REGIME["rsi_period"])
    )[-1] or 50.0

    structure_direction = 0
    if structure_tf:
        structure_candles = list(candles_by_tf.get(structure_tf, []))
        if len(structure_candles) >= 30:
            swings = detect_swings(structure_candles)
            events = detect_structure(structure_candles, swings)
            if events:
                structure_direction = events[-1].direction

    return classify_regime(
        price=price,
        ema_fast=ema_fast,
        ema_slow=ema_slow,
        ema_trend=ema_trend,
        adx_value=adx_value,
        rsi_value=rsi_value,
        atr_value=atr_series[-1] or 0.0,
        atr_pct=atr_pct,
        atr_percentile=atr_percentile,
        volume_ratio=volume_ratio,
        breakout_up=breakout_up,
        breakout_down=breakout_down,
        structure_direction=structure_direction,
    )


def strategy_for_regime(state: RegimeState) -> str:
    """The default entry engine for a regime.

    Momentum confirmation, support/resistance and volatility scaling are
    overlays on these engines rather than separate order generators.
    """
    if state.regime == "breakout":
        return "breakout"
    if state.regime == "ranging":
        return "mean_reversion"
    if state.regime in {"trending_bullish", "trending_bearish"}:
        return "trend_pullback"
    if state.regime == "high_volatility":
        return "volatility_adaptive"
    if state.regime == "low_volatility":
        return "breakout"
    return "no_trade"
