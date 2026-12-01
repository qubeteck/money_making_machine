"""Adaptive strategy selection.

The adaptive layer wraps the proven multi-timeframe SMC analyser and adds:

* market-regime classification (``app.strategy.regime``),
* a confidence score that is separate from the 100-point confluence score,
* paper-mode breakout and mean-reversion candidates for ranging/breakout
  environments,
* a risk multiplier that reduces size when volatility is elevated.

The SMC engine remains the primary live strategy.  Breakout and mean-reversion
entries are **paper-only by default** because they have not yet been validated
by the daily backtest gate.  This is deliberate: the system must not risk real
money on a strategy that has not been tested with the same costs and data as
the primary engine.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence

from app.strategy import indicators
from app.strategy.confluence import (
    Analysis,
    Diagnostics,
    _in_session,
    _signal_confidence,
    analyze as analyze_smc,
)
from app.strategy.regime import RegimeState, detect_regime, strategy_for_regime
from app.strategy.structure import detect_swings
from app.strategy.types import Candle
from app.trading_config import ADAPTIVE, REGIME, STRATEGY, TRADING_DEFAULTS


def _enrich_diagnostics(
    diagnostics: Diagnostics,
    regime: RegimeState,
    analysis: Analysis | None = None,
) -> Diagnostics:
    diagnostics.regime = regime.regime
    diagnostics.regime_confidence = round(regime.confidence, 1)
    if analysis is not None:
        diagnostics.strategy = analysis.strategy
        diagnostics.confidence = round(analysis.signal_confidence, 1)
    else:
        diagnostics.strategy = strategy_for_regime(regime)
        diagnostics.confidence = round(regime.confidence, 1)
    if not diagnostics.rejection_reasons:
        diagnostics.rejection_reasons = list(regime.reasons[:4])
    return diagnostics


def _build_analysis(
    *,
    symbol: str,
    direction: int,
    entry: float,
    stop: float,
    take_profit: float,
    score: float,
    qualified: bool,
    strategy: str,
    regime: RegimeState,
    trend_tf: str,
    structure_tf: str,
    entry_tf: str,
    trigger: str,
    zone_label: str,
    reasons: list[str],
    components: dict[str, int],
    candle_ts: int,
    atr_value: float,
    confidence: float,
    risk_multiplier: float,
    indicator_values: dict[str, float],
    rejection_reasons: list[str],
) -> Analysis:
    risk_distance = abs(entry - stop)
    return Analysis(
        symbol=symbol,
        side="long" if direction == 1 else "short",
        entry=entry,
        stop=stop,
        take_profit=take_profit,
        rr=abs(take_profit - entry) / risk_distance if risk_distance > 0 else 0.0,
        score=score,
        qualified=qualified,
        htf_trend=f"{trend_tf} {regime.regime.replace('_', ' ')}",
        structure=structure_tf,
        trigger=trigger,
        zone_label=zone_label,
        reasons=reasons,
        components=components,
        candle_ts=candle_ts,
        price=entry,
        atr=atr_value,
        risk_distance=risk_distance,
        risk_pct=risk_distance / entry * 100.0 if entry else 0.0,
        strategy=strategy,
        regime=regime.regime,
        regime_confidence=regime.confidence,
        signal_confidence=confidence,
        risk_multiplier=risk_multiplier,
        indicators=indicator_values,
        rejection_reasons=rejection_reasons,
    )


def _breakout_candidate(
    *,
    symbol: str,
    candles_by_tf: dict[str, Sequence[Candle]],
    trend_tf: str,
    structure_tf: str,
    entry_tf: str,
    regime: RegimeState,
    min_score: float,
    min_confidence: float,
    rr_target: float,
) -> Analysis | None:
    """A close beyond the recent range with volume and trend confirmation."""
    if regime.regime not in {"breakout", "low_volatility"}:
        return None
    candles = list(candles_by_tf.get(entry_tf, []))
    lookback = int(REGIME["breakout_lookback"])
    if len(candles) < max(int(REGIME["min_entry_candles"]), lookback + 5):
        return None

    highs = [c.high for c in candles]
    lows = [c.low for c in candles]
    closes = [c.close for c in candles]
    volumes = [c.volume for c in candles]
    price = closes[-1]
    if price <= 0:
        return None

    atr_series = indicators.atr(highs, lows, closes, int(STRATEGY["atr_period"]))
    atr_value = atr_series[-1] or 0.0
    if atr_value <= 0:
        return None

    prior_high = max(highs[-lookback - 1 : -1])
    prior_low = min(lows[-lookback - 1 : -1])
    if price > prior_high:
        direction = 1
    elif price < prior_low:
        direction = -1
    else:
        return None

    if regime.direction != 0 and regime.direction != direction:
        return None

    volume_avg = indicators.volume_sma(
        volumes, int(STRATEGY["volume_lookback"])
    )[-1] or 0.0
    volume_ratio = volumes[-1] / volume_avg if volume_avg > 0 else 0.0
    if volume_ratio < float(REGIME["breakout_volume_multiplier"]):
        return None

    rsi_series = indicators.rsi(closes, int(REGIME["rsi_period"]))
    rsi_value = rsi_series[-1] or 50.0
    adx_series = indicators.adx(highs, lows, closes, int(REGIME["adx_period"]))
    adx_value = max(regime.adx, adx_series[-1] or 0.0)
    if adx_value < float(ADAPTIVE["breakout_min_adx"]):
        return None
    if direction == 1 and rsi_value < 50.0:
        return None
    if direction == -1 and rsi_value > 50.0:
        return None

    stop_atr = float(ADAPTIVE["breakout_stop_atr"])
    if direction == 1:
        stop = min(min(lows[-5:]), prior_high) - stop_atr * atr_value
    else:
        stop = max(max(highs[-5:]), prior_low) + stop_atr * atr_value
    risk = abs(price - stop)
    if risk <= 0:
        return None
    take_profit = price + direction * rr_target * risk

    components = {
        "Regime breakout": 25 if regime.regime == "breakout" else 15,
        "Range break": 20,
        "Volume expansion": 15,
        "Momentum (RSI)": 10,
        "Trend strength (ADX)": 10 if adx_value >= 25.0 else 5,
        "HTF alignment": 10 if regime.direction == direction else 0,
        "Risk/reward": 10 if rr_target >= 1.5 else 0,
    }
    score = float(sum(components.values()))
    confidence = _signal_confidence(
        score, regime, rsi_value, adx_value, rr_target, volume_ratio, direction
    )
    rejection_reasons: list[str] = []
    if score < min_score:
        rejection_reasons.append(
            f"Breakout score {score:.0f} is below the {min_score:.0f} threshold"
        )
    if confidence < min_confidence:
        rejection_reasons.append(
            f"Breakout confidence {confidence:.0f} is below the {min_confidence:.0f} threshold"
        )
    qualified = score >= min_score and confidence >= min_confidence

    reasons = [
        f"Regime: {regime.regime.replace('_', ' ')}",
        f"{entry_tf} close {'above' if direction == 1 else 'below'} the "
        f"{lookback}-bar {'high' if direction == 1 else 'low'}",
        f"Volume {volume_ratio:.1f}x average",
        f"ADX {adx_value:.1f}, RSI {rsi_value:.1f}",
    ]
    if regime.direction == direction:
        reasons.append(f"{trend_tf} trend alignment")

    return _build_analysis(
        symbol=symbol,
        direction=direction,
        entry=price,
        stop=stop,
        take_profit=take_profit,
        score=score,
        qualified=qualified,
        strategy="breakout",
        regime=regime,
        trend_tf=trend_tf,
        structure_tf=structure_tf,
        entry_tf=entry_tf,
        trigger=f"{entry_tf} range breakout",
        zone_label=f"{lookback}-bar range {prior_low:.6g}-{prior_high:.6g}",
        reasons=reasons,
        components=components,
        candle_ts=candles[-1].ts,
        atr_value=atr_value,
        confidence=confidence,
        risk_multiplier=regime.risk_multiplier,
        indicator_values={
            "adx": adx_value,
            "rsi": rsi_value,
            "atr": atr_value,
            "atr_pct": atr_value / price * 100.0,
            "volume_ratio": volume_ratio,
        },
        rejection_reasons=rejection_reasons,
    )


def _mean_reversion_candidate(
    *,
    symbol: str,
    candles_by_tf: dict[str, Sequence[Candle]],
    trend_tf: str,
    structure_tf: str,
    entry_tf: str,
    regime: RegimeState,
    min_score: float,
    min_confidence: float,
) -> Analysis | None:
    """RSI + Bollinger-band reversal inside a confirmed range."""
    if regime.regime not in {"ranging", "low_volatility"}:
        return None
    if regime.adx > float(ADAPTIVE["mean_reversion_max_adx"]):
        return None
    candles = list(candles_by_tf.get(entry_tf, []))
    if len(candles) < int(REGIME["min_entry_candles"]):
        return None

    highs = [c.high for c in candles]
    lows = [c.low for c in candles]
    closes = [c.close for c in candles]
    volumes = [c.volume for c in candles]
    price = closes[-1]
    if price <= 0:
        return None

    atr_series = indicators.atr(highs, lows, closes, int(STRATEGY["atr_period"]))
    atr_value = atr_series[-1] or 0.0
    if atr_value <= 0:
        return None

    volume_avg = indicators.volume_sma(
        volumes, int(STRATEGY["volume_lookback"])
    )[-1] or 0.0
    volume_ratio = volumes[-1] / volume_avg if volume_avg > 0 else 0.0

    period = int(REGIME["bollinger_period"])
    upper, middle, lower = indicators.bollinger(
        closes, period, float(REGIME["bollinger_std"])
    )
    if upper[-1] is None or middle[-1] is None or lower[-1] is None:
        return None

    rsi_series = indicators.rsi(closes, int(REGIME["rsi_period"]))
    rsi_value = rsi_series[-1] or 50.0
    last = candles[-1]

    if (
        rsi_value <= 30.0
        and price <= float(lower[-1])
        and last.close >= last.open
    ):
        direction = 1
    elif (
        rsi_value >= 70.0
        and price >= float(upper[-1])
        and last.close <= last.open
    ):
        direction = -1
    else:
        return None

    stop_atr = float(ADAPTIVE["mean_reversion_stop_atr"])
    if direction == 1:
        stop = min(lows[-5:]) - stop_atr * atr_value
    else:
        stop = max(highs[-5:]) + stop_atr * atr_value
    risk = abs(price - stop)
    if risk <= 0:
        return None

    middle_target = float(middle[-1])
    if direction == 1 and middle_target <= price:
        return None
    if direction == -1 and middle_target >= price:
        return None
    rr = abs(middle_target - price) / risk
    if rr < 1.0:
        return None
    take_profit = middle_target

    swings = detect_swings(candles)
    near_level = False
    for swing in swings[-12:]:
        distance = abs(swing.price - price)
        if distance <= 1.5 * atr_value:
            near_level = True
            break

    components = {
        "Regime range": 25,
        "RSI extreme": 20,
        "Band touch": 15,
        "Reversal candle": 10,
        "Low ADX": 10,
        "Support/resistance": 10 if near_level else 0,
        "Risk/reward": 10 if rr >= 1.5 else 5,
    }
    score = float(sum(components.values()))
    confidence = _signal_confidence(
        score, regime, rsi_value, regime.adx, rr, volume_ratio, direction
    )
    rejection_reasons: list[str] = []
    if score < min_score:
        rejection_reasons.append(
            f"Mean-reversion score {score:.0f} is below the {min_score:.0f} threshold"
        )
    if confidence < min_confidence:
        rejection_reasons.append(
            f"Mean-reversion confidence {confidence:.0f} is below the {min_confidence:.0f} threshold"
        )
    qualified = score >= min_score and confidence >= min_confidence

    reasons = [
        f"Regime: {regime.regime.replace('_', ' ')}",
        f"RSI {rsi_value:.1f} at the {'lower' if direction == 1 else 'upper'} band",
        f"Reversal candle confirmed on {entry_tf}",
        f"ADX {regime.adx:.1f} (range strength)",
        f"Volume {volume_ratio:.1f}x average",
        f"Target is the {period}-bar mean at {middle_target:.6g}",
    ]

    return _build_analysis(
        symbol=symbol,
        direction=direction,
        entry=price,
        stop=stop,
        take_profit=take_profit,
        score=score,
        qualified=qualified,
        strategy="mean_reversion",
        regime=regime,
        trend_tf=trend_tf,
        structure_tf=structure_tf,
        entry_tf=entry_tf,
        trigger=f"{entry_tf} RSI/Bollinger reversal",
        zone_label=f"{period}-bar band {float(lower[-1]):.6g}-{float(upper[-1]):.6g}",
        reasons=reasons,
        components=components,
        candle_ts=candles[-1].ts,
        atr_value=atr_value,
        confidence=confidence,
        risk_multiplier=min(regime.risk_multiplier, 0.75),
        indicator_values={
            "adx": regime.adx,
            "rsi": rsi_value,
            "atr": atr_value,
            "atr_pct": atr_value / price * 100.0,
            "volume_ratio": volume_ratio,
            "bollinger_mid": middle_target,
            "bollinger_upper": float(upper[-1]),
            "bollinger_lower": float(lower[-1]),
        },
        rejection_reasons=rejection_reasons,
    )


def analyze_adaptive(
    symbol: str,
    candles_by_tf: dict[str, Sequence[Candle]],
    trend_tf: str,
    structure_tf: str,
    entry_tf: str,
    min_score: float = float(TRADING_DEFAULTS["min_score"]),
    session_filter: bool = bool(TRADING_DEFAULTS["session_filter"]),
    session_start_utc: int = int(TRADING_DEFAULTS["session_start_utc"]),
    session_end_utc: int = int(TRADING_DEFAULTS["session_end_utc"]),
    rr_target: float = float(STRATEGY["rr_target"]),
    now: datetime | None = None,
    min_confidence: float = float(ADAPTIVE["min_confidence"]),
    allow_alternatives: bool = False,
) -> tuple[Analysis | None, Diagnostics]:
    """Run the SMC engine and, when allowed, the alternative entry engines.

    ``allow_alternatives`` is intentionally explicit.  The live engine passes
    ``settings.paper_mode`` so breakout/mean-reversion signals can be observed
    in paper trading without risking live capital before dedicated backtests
    exist.
    """
    regime = detect_regime(candles_by_tf, trend_tf, entry_tf, structure_tf)
    analysis, diagnostics = analyze_smc(
        symbol=symbol,
        candles_by_tf=candles_by_tf,
        trend_tf=trend_tf,
        structure_tf=structure_tf,
        entry_tf=entry_tf,
        min_score=min_score,
        session_filter=session_filter,
        session_start_utc=session_start_utc,
        session_end_utc=session_end_utc,
        rr_target=rr_target,
        now=now,
        min_confidence=min_confidence,
        adaptive=True,
    )
    diagnostics = _enrich_diagnostics(diagnostics, regime, analysis)

    candidates: list[Analysis] = []
    if analysis is not None:
        candidates.append(analysis)

    # Alternative engines must obey the same regime and session safety rules
    # as the primary SMC engine.  Without these guards a ranging/extreme or
    # out-of-session market could still produce a breakout/reversion order.
    now_utc = now or datetime.now(timezone.utc)
    session_open = (
        not session_filter
        or _in_session(now_utc.hour, session_start_utc, session_end_utc)
    )
    alternatives_allowed = (
        allow_alternatives
        and bool(ADAPTIVE["enabled"])
        and regime.tradeable
        and session_open
    )

    if alternatives_allowed:
        if regime.regime in {"breakout", "low_volatility"}:
            breakout = _breakout_candidate(
                symbol=symbol,
                candles_by_tf=candles_by_tf,
                trend_tf=trend_tf,
                structure_tf=structure_tf,
                entry_tf=entry_tf,
                regime=regime,
                min_score=min_score,
                min_confidence=min_confidence,
                rr_target=rr_target,
            )
            if breakout is not None:
                candidates.append(breakout)
        if regime.regime in {"ranging", "low_volatility"}:
            reversion = _mean_reversion_candidate(
                symbol=symbol,
                candles_by_tf=candles_by_tf,
                trend_tf=trend_tf,
                structure_tf=structure_tf,
                entry_tf=entry_tf,
                regime=regime,
                min_score=min_score,
                min_confidence=min_confidence,
            )
            if reversion is not None:
                candidates.append(reversion)

    qualified = [candidate for candidate in candidates if candidate.qualified]
    if qualified:
        best = max(qualified, key=lambda item: (item.signal_confidence, item.score))
        diagnostics.status = "signal"
        diagnostics.reason = (
            f"{best.strategy} | score {best.score:.0f}, "
            f"confidence {best.signal_confidence:.0f} — tradeable"
        )
        diagnostics.price = best.price
        diagnostics.score = best.score
        diagnostics.components = best.components
        diagnostics.strategy = best.strategy
        diagnostics.confidence = round(best.signal_confidence, 1)
        diagnostics.regime = best.regime
        diagnostics.regime_confidence = round(best.regime_confidence, 1)
        diagnostics.rejection_reasons = list(best.rejection_reasons)
        return best, diagnostics

    if candidates:
        best = max(candidates, key=lambda item: (item.signal_confidence, item.score))
        diagnostics.score = best.score
        diagnostics.components = best.components
        diagnostics.strategy = best.strategy
        diagnostics.confidence = round(best.signal_confidence, 1)
        diagnostics.reason = (
            f"{best.strategy} | score {best.score:.0f}, "
            f"confidence {best.signal_confidence:.0f} — blocked"
        )
        diagnostics.rejection_reasons = list(best.rejection_reasons) or list(
            diagnostics.rejection_reasons
        )

    return None, diagnostics
