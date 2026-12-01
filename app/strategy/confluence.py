from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Sequence

from app.strategy import indicators
from app.strategy.regime import RegimeState, detect_regime
from app.strategy.structure import (
    Zone,
    active_zones,
    detect_fvgs,
    detect_order_blocks,
    detect_structure,
    detect_swings,
    last_aligned_event,
    last_event,
    nearest_swing,
    structure_label,
)
from app.strategy.types import Candle
from app.trading_config import ADAPTIVE, REGIME, STRATEGY, TRADING_DEFAULTS


@dataclass(slots=True)
class Diagnostics:
    status: str
    reason: str
    price: float = 0.0
    htf_trend: str = "neutral"
    structure: str = ""
    score: float = 0.0
    components: dict[str, int] = field(default_factory=dict)
    regime: str = "uncertain"
    regime_confidence: float = 0.0
    strategy: str = "no_trade"
    confidence: float = 0.0
    rejection_reasons: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Analysis:
    symbol: str
    side: str
    entry: float
    stop: float
    take_profit: float
    rr: float
    score: float
    qualified: bool
    htf_trend: str
    structure: str
    trigger: str
    zone_label: str
    reasons: list[str]
    components: dict[str, int]
    candle_ts: int
    price: float
    atr: float
    risk_distance: float
    risk_pct: float
    strategy: str = "trend_pullback"
    regime: str = "uncertain"
    regime_confidence: float = 0.0
    signal_confidence: float = 0.0
    risk_multiplier: float = 1.0
    indicators: dict[str, float] = field(default_factory=dict)
    rejection_reasons: list[str] = field(default_factory=list)


def _in_session(hour: int, start: int, end: int) -> bool:
    if start == end:
        return True
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def _aligned(value: float | None, reference: float | None, direction: int) -> bool:
    if value is None or reference is None:
        return False
    return value > reference if direction == 1 else value < reference


def _zone_label(zone: Zone | None, timeframe: str) -> str:
    if zone is None:
        return ""
    side = "demand" if zone.direction == 1 else "supply"
    return f"{timeframe} {zone.kind} {side} {zone.bottom:.4g}-{zone.top:.4g}"


def _stop_for_long(entry: float, atr_value: float, candles: Sequence[Candle], swings, zones: Sequence[tuple[Zone, float]]) -> float:
    swing = nearest_swing(candles, swings, "low", below=entry)
    candidates = [entry - STRATEGY["stop_swing_atr"] * atr_value]
    if swing is not None:
        candidates.append(swing.price)
    candidates.extend(zone.bottom for zone, _ in zones[:2])
    candidates.append(min(c.low for c in candles[-STRATEGY["stop_recent_bars"] :]))
    stop = min(candidates) - STRATEGY["stop_buffer_atr"] * atr_value
    if entry - stop > STRATEGY["stop_max_atr"] * atr_value:
        stop = entry - STRATEGY["stop_fallback_atr"] * atr_value
    if entry - stop < STRATEGY["stop_buffer_atr"] * atr_value:
        stop = entry - STRATEGY["stop_min_atr"] * atr_value
    return stop


def _stop_for_short(entry: float, atr_value: float, candles: Sequence[Candle], swings, zones: Sequence[tuple[Zone, float]]) -> float:
    swing = nearest_swing(candles, swings, "high", below=None)
    # nearest_swing without a filter returns the newest swing; keep only one above price.
    candidates = [entry + STRATEGY["stop_swing_atr"] * atr_value]
    high_swings = [s for s in swings if s.kind == "high" and s.price > entry]
    if high_swings:
        candidates.append(max(high_swings, key=lambda s: s.index).price)
    elif swing is not None and swing.price > entry:
        candidates.append(swing.price)
    candidates.extend(zone.top for zone, _ in zones[:2])
    candidates.append(max(c.high for c in candles[-STRATEGY["stop_recent_bars"] :]))
    stop = max(candidates) + STRATEGY["stop_buffer_atr"] * atr_value
    if stop - entry > STRATEGY["stop_max_atr"] * atr_value:
        stop = entry + STRATEGY["stop_fallback_atr"] * atr_value
    if stop - entry < STRATEGY["stop_buffer_atr"] * atr_value:
        stop = entry + STRATEGY["stop_min_atr"] * atr_value
    return stop


def _signal_confidence(
    score: float,
    regime: RegimeState,
    rsi: float,
    adx: float,
    rr: float,
    volume_ratio: float,
    direction: int,
) -> float:
    """Blend confluence, regime quality and indicator alignment into 0–100.

    The 100-point confluence score answers "did the setup tick every box?".
    This confidence score answers "how good is the environment and the
    evidence behind those boxes?".  Both must pass before an order is allowed.
    """
    if direction == 1:
        rsi_alignment = min(100.0, max(0.0, (rsi - 40.0) / 30.0 * 100.0))
    elif direction == -1:
        rsi_alignment = min(100.0, max(0.0, (60.0 - rsi) / 30.0 * 100.0))
    else:
        rsi_alignment = 50.0
    adx_score = min(100.0, max(0.0, adx / 40.0 * 100.0))
    rr_score = min(100.0, max(0.0, rr / 2.5 * 100.0))
    volume_score = min(100.0, max(0.0, volume_ratio / 1.5 * 100.0))
    confidence = (
        0.50 * score
        + 0.20 * regime.confidence
        + 0.10 * adx_score
        + 0.10 * rsi_alignment
        + 0.05 * rr_score
        + 0.05 * volume_score
    )
    return max(0.0, min(100.0, confidence))


PRIMARY_STRATEGY = "trend_pullback"


def _strategy_label(*_args: object, **_kwargs: object) -> str:
    """Return the stable label for the primary multi-timeframe engine.

    Regime, zone and momentum overlays change the *quality* of a setup; they do
    not turn the primary trend-pullback engine into a different strategy.  The
    old regime-based labels made the primary signals appear as
    ``mean_reversion``/``breakout`` and hid them from strategy filters.
    """
    return PRIMARY_STRATEGY


def analyze(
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
    adaptive: bool = True,
) -> tuple[Analysis | None, Diagnostics]:
    trend_candles = list(candles_by_tf.get(trend_tf, []))
    structure_candles = list(candles_by_tf.get(structure_tf, []))
    entry_candles = list(candles_by_tf.get(entry_tf, []))

    if not entry_candles:
        return None, Diagnostics("no-data", "Waiting for market data")

    price = entry_candles[-1].close
    if len(trend_candles) < STRATEGY["min_trend_candles"]:
        return None, Diagnostics(
            "warming-up",
            f"Need {STRATEGY['min_trend_candles']} {trend_tf} candles, have {len(trend_candles)}",
            price=price,
        )
    if (
        len(structure_candles) < STRATEGY["min_structure_candles"]
        or len(entry_candles) < STRATEGY["min_entry_candles"]
    ):
        return None, Diagnostics("warming-up", "Waiting for lower-timeframe history", price=price)

    regime_state = detect_regime(candles_by_tf, trend_tf, entry_tf, structure_tf)
    if adaptive and not regime_state.tradeable:
        if regime_state.volatility == "extreme":
            reason = (
                "Extreme volatility: ATR is in the top percentile of its recent "
                "range; new entries are disabled"
            )
        else:
            reason = "Market regime is uncertain; no new entries"
        return None, Diagnostics(
            "no-trade",
            reason,
            price=price,
            regime=regime_state.regime,
            regime_confidence=regime_state.confidence,
            strategy="no_trade",
            confidence=regime_state.confidence,
            rejection_reasons=regime_state.reasons[:4],
        )

    t_close = [c.close for c in trend_candles]
    ema20_t = indicators.ema(t_close, STRATEGY["ema_fast"])
    ema50_t = indicators.ema(t_close, STRATEGY["ema_slow"])
    ema200_t = indicators.ema(t_close, STRATEGY["ema_trend"])
    ema20 = ema20_t[-1]
    ema50 = ema50_t[-1]
    ema200 = ema200_t[-1]
    if ema20 is None or ema50 is None or ema200 is None:
        return None, Diagnostics("warming-up", "Trend EMAs are not ready", price=price)

    # The trend bias is defined by the slow-EMA relationship and price's
    # position relative to the long-term EMA.  Requiring ``price > EMA50``
    # turns every healthy pullback into ``no-trend``; that was the main reason
    # the long side almost never qualified.  Entry location is handled by the
    # pullback/zone logic below, not by the trend filter.
    if ema50 > ema200 and price > ema200:
        direction = 1
        htf_trend = f"{trend_tf} bullish (EMA50 > EMA200, price > EMA200)"
    elif ema50 < ema200 and price < ema200:
        direction = -1
        htf_trend = f"{trend_tf} bearish (EMA50 < EMA200, price < EMA200)"
    else:
        return None, Diagnostics(
            "no-trend",
            f"{trend_tf} trend is mixed; EMA50/200 and price are not aligned",
            price=price,
        )

    # ---- Higher-timeframe structure ----
    s_highs = [c.high for c in structure_candles]
    s_lows = [c.low for c in structure_candles]
    s_closes = [c.close for c in structure_candles]
    s_atr_series = indicators.atr(s_highs, s_lows, s_closes, STRATEGY["atr_period"])
    s_atr = s_atr_series[-1] or 0.0
    s_swings = detect_swings(structure_candles)
    s_events = detect_structure(structure_candles, s_swings)
    latest_s_event = last_event(s_events)
    s_event = last_aligned_event(
        s_events,
        direction,
        int(STRATEGY["structure_max_age_bars"]),
        len(structure_candles),
    )
    latest_structure_text = structure_label(s_events, structure_candles)

    if s_event is None:
        if latest_s_event is None:
            return None, Diagnostics(
                "no-structure",
                f"{structure_tf} has no confirmed BOS/CHoCH yet",
                price=price,
                htf_trend=htf_trend,
            )
        status = (
            "structure-misaligned"
            if latest_s_event.direction != direction
            else "structure-stale"
        )
        return None, Diagnostics(
            status,
            f"{structure_tf} has no aligned BOS/CHoCH within "
            f"{STRATEGY['structure_max_age_bars']} bars "
            f"(latest: {latest_structure_text})",
            price=price,
            htf_trend=htf_trend,
            structure=latest_structure_text,
        )

    structure_age = len(structure_candles) - 1 - s_event.index
    aligned_structure_text = (
        f"{s_event.kind} {'bullish' if s_event.direction == 1 else 'bearish'} "
        f"({structure_age} bars ago)"
    )
    # A counter-trend event after the aligned one is normal during a pullback.
    # Keep it as context and apply a score penalty instead of a hard veto.
    structure_conflict = bool(
        latest_s_event is not None and latest_s_event.direction != direction
    )
    if structure_conflict:
        structure_text = f"{aligned_structure_text}; latest {latest_structure_text}"
    else:
        structure_text = aligned_structure_text

    s_ema20 = indicators.ema(s_closes, STRATEGY["ema_fast"])[-1]
    s_ema50 = indicators.ema(s_closes, STRATEGY["ema_slow"])[-1]
    momentum_ok = _aligned(s_ema20, s_ema50, direction)
    momentum_text = f"{structure_tf} EMA20 {'>' if direction == 1 else '<'} EMA50"

    s_obs = detect_order_blocks(structure_candles, s_events)
    s_fvgs = detect_fvgs(
        structure_candles,
        min_gap=s_atr * STRATEGY["fvg_gap_structure_atr"] if s_atr else 0.0,
    )
    s_zones = s_obs + s_fvgs
    s_near = active_zones(
        s_zones,
        structure_candles,
        direction,
        price,
        s_atr,
        max_distance_atr=STRATEGY["structure_zone_distance_atr"],
        max_age_bars=STRATEGY["structure_zone_max_age_bars"],
    )

    # ---- Execution timeframe ----
    e_highs = [c.high for c in entry_candles]
    e_lows = [c.low for c in entry_candles]
    e_closes = [c.close for c in entry_candles]
    e_volumes = [c.volume for c in entry_candles]
    e_atr_series = indicators.atr(e_highs, e_lows, e_closes, STRATEGY["atr_period"])
    e_atr = e_atr_series[-1] or 0.0
    if e_atr <= 0:
        return None, Diagnostics("no-data", "ATR is unavailable", price=price, htf_trend=htf_trend, structure=structure_text)

    e_ema20 = indicators.ema(e_closes, STRATEGY["ema_fast"])[-1]
    if e_ema20 is None:
        return None, Diagnostics("warming-up", "Entry EMAs are not ready", price=price, htf_trend=htf_trend, structure=structure_text)

    e_swings = detect_swings(entry_candles)
    e_events = detect_structure(entry_candles, e_swings)
    e_event = last_event(e_events)
    if e_event is None:
        return None, Diagnostics(
            "waiting-trigger",
            f"{entry_tf} has no BOS/CHoCH trigger yet",
            price=price,
            htf_trend=htf_trend,
            structure=structure_text,
        )

    trigger_age = len(entry_candles) - 1 - e_event.index
    if e_event.direction != direction or trigger_age > STRATEGY["trigger_max_age_bars"]:
        return None, Diagnostics(
            "waiting-trigger",
            f"{entry_tf} {e_event.kind} is not a fresh {('bullish' if direction == 1 else 'bearish')} trigger",
            price=price,
            htf_trend=htf_trend,
            structure=structure_text,
        )
    trigger_text = f"{entry_tf} {e_event.kind} {'bullish' if e_event.direction == 1 else 'bearish'} ({trigger_age} bars ago)"

    e_obs = detect_order_blocks(entry_candles, e_events)
    e_fvgs = detect_fvgs(entry_candles, min_gap=e_atr * STRATEGY["fvg_gap_entry_atr"])
    e_zones = e_obs + e_fvgs
    e_near = active_zones(
        e_zones,
        entry_candles,
        direction,
        price,
        e_atr,
        max_distance_atr=STRATEGY["entry_zone_distance_atr"],
        max_age_bars=STRATEGY["entry_zone_max_age_bars"],
    )

    pullback_lookback = int(STRATEGY["pullback_lookback"])
    pullback_start = max(0, len(entry_candles) - pullback_lookback)
    if direction == 1:
        window_lows = e_lows[pullback_start:]
        pullback_offset = min(range(len(window_lows)), key=window_lows.__getitem__)
        pullback_index = pullback_start + pullback_offset
        pullback_ref = e_near[0][0].top if e_near else e_ema20
        pulled_back = (
            window_lows[pullback_offset]
            <= pullback_ref + STRATEGY["pullback_buffer_atr"] * e_atr
        )
    else:
        window_highs = e_highs[pullback_start:]
        pullback_offset = max(range(len(window_highs)), key=window_highs.__getitem__)
        pullback_index = pullback_start + pullback_offset
        pullback_ref = e_near[0][0].bottom if e_near else e_ema20
        pulled_back = (
            window_highs[pullback_offset]
            >= pullback_ref - STRATEGY["pullback_buffer_atr"] * e_atr
        )
    if not pulled_back:
        return None, Diagnostics(
            "no-pullback",
            f"No pullback into the {entry_tf} zone / EMA20 before the trigger",
            price=price,
            htf_trend=htf_trend,
            structure=structure_text,
        )

    # The trigger must confirm the move *after* the pullback.  The old code
    # accepted a BOS that happened before the pullback, then waited for price
    # to return to the zone; that is a different (and usually invalid) setup.
    if e_event.index < pullback_index:
        return None, Diagnostics(
            "trigger-before-pullback",
            f"{entry_tf} {e_event.kind} trigger is older than the pullback; "
            f"waiting for a fresh {('bullish' if direction == 1 else 'bearish')} "
            "confirmation after the pullback",
            price=price,
            htf_trend=htf_trend,
            structure=structure_text,
        )

    dist_ema = abs(price - e_ema20)
    dist_ref = abs(price - pullback_ref)
    extension_distance = min(dist_ema, dist_ref)
    if extension_distance > STRATEGY["max_ema_distance_atr"] * e_atr:
        return None, Diagnostics(
            "extended",
            f"Price is {extension_distance / e_atr:.1f} ATR away from the "
            f"{entry_tf} EMA20 / pullback reference; not chasing",
            price=price,
            htf_trend=htf_trend,
            structure=structure_text,
        )

    hour = (now or datetime.now(timezone.utc)).hour
    session_ok = _in_session(hour, session_start_utc, session_end_utc)
    if session_filter and not session_ok:
        return None, Diagnostics(
            "outside-session",
            f"Outside trading session ({session_start_utc:02d}:00-{session_end_utc:02d}:00 UTC)",
            price=price,
            htf_trend=htf_trend,
            structure=structure_text,
        )

    volumes = indicators.volume_sma(e_volumes, STRATEGY["volume_lookback"])
    avg_volume = volumes[-1] or 0.0
    volume_ratio = e_volumes[-1] / avg_volume if avg_volume > 0 else 0.0
    volume_ok = volume_ratio >= STRATEGY["volume_multiplier"]

    structure_score = int(STRATEGY["score_structure"])
    if structure_conflict:
        structure_score = max(
            0, structure_score - int(STRATEGY["structure_conflict_penalty"])
        )
    components = {
        "HTF trend": STRATEGY["score_trend"],
        "HTF momentum": STRATEGY["score_momentum"] if momentum_ok else 0,
        "HTF structure": structure_score,
        "HTF zone": 0,
        "LTF trigger": STRATEGY["score_trigger"],
        "LTF zone": 0,
        "Volume": STRATEGY["score_volume"] if volume_ok else 0,
    }
    reasons = [
        f"{trend_tf} trend: {htf_trend}",
        f"{structure_tf} structure: {structure_text}",
        f"Trigger: {trigger_text}",
    ]
    if structure_conflict:
        reasons.append(
            f"Latest {structure_tf} event is counter-trend; treated as pullback "
            f"context (-{int(STRATEGY['structure_conflict_penalty'])} points)"
        )
    if momentum_ok:
        reasons.append(momentum_text)
    if s_near:
        components["HTF zone"] = STRATEGY["score_structure_zone"]
        reasons.append(f"Price is near {_zone_label(s_near[0][0], structure_tf)}")
    if e_near:
        components["LTF zone"] = STRATEGY["score_entry_zone"]
        reasons.append(f"Price is near {_zone_label(e_near[0][0], entry_tf)}")
    if volume_ok:
        reasons.append(
            f"Volume {volume_ratio:.1f}x the {STRATEGY['volume_lookback']}-bar average"
        )
    if session_filter:
        reasons.append(f"Inside session {session_start_utc:02d}-{session_end_utc:02d} UTC")

    score = float(sum(components.values()))

    if direction == 1:
        stop = _stop_for_long(price, e_atr, entry_candles, e_swings, e_near or s_near)
    else:
        stop = _stop_for_short(price, e_atr, entry_candles, e_swings, e_near or s_near)

    risk_distance = abs(price - stop)
    if risk_distance <= 0:
        return None, Diagnostics("invalid-stop", "Invalid stop distance", price=price, htf_trend=htf_trend, structure=structure_text)

    take_profit = price + direction * rr_target * risk_distance
    rr = abs(take_profit - price) / risk_distance

    e_rsi = indicators.rsi(e_closes, int(REGIME["rsi_period"]))[-1] or 50.0
    e_adx = indicators.adx(e_highs, e_lows, e_closes, int(REGIME["adx_period"]))[-1] or 0.0
    adx_value = max(regime_state.adx, e_adx)
    confidence = _signal_confidence(
        score, regime_state, e_rsi, adx_value, rr, volume_ratio, direction
    )
    effective_min_score = min_score
    if regime_state.volatility == "high":
        # Demand a little more evidence when ATR is stretched.
        effective_min_score = min(100.0, min_score + 5.0)

    rejection_reasons: list[str] = []
    if score < effective_min_score:
        rejection_reasons.append(
            f"Confluence score {score:.0f} is below the {effective_min_score:.0f} threshold"
        )
    if confidence < min_confidence:
        rejection_reasons.append(
            f"Signal confidence {confidence:.0f} is below the {min_confidence:.0f} threshold"
        )

    if adaptive:
        qualified = score >= effective_min_score and confidence >= min_confidence
    else:
        qualified = score >= min_score

    strategy = _strategy_label(regime_state, bool(s_near), bool(e_near), momentum_ok, volume_ok)
    risk_multiplier = regime_state.risk_multiplier
    if regime_state.volatility == "high":
        risk_multiplier = min(risk_multiplier, float(ADAPTIVE["high_vol_risk_multiplier"]))
        reasons.append("High volatility: position risk is scaled down by 50%")
    elif regime_state.volatility == "low":
        reasons.append("Low volatility: breakout conditions are being monitored")

    reasons.append(
        f"Regime: {regime_state.regime.replace('_', ' ')} "
        f"(confidence {regime_state.confidence:.0f}%)"
    )
    reasons.append(
        f"Signal confidence {confidence:.0f}% (ADX {adx_value:.1f}, RSI {e_rsi:.1f})"
    )

    zone_label = _zone_label(e_near[0][0], entry_tf) if e_near else (_zone_label(s_near[0][0], structure_tf) if s_near else "")

    analysis = Analysis(
        symbol=symbol,
        side="long" if direction == 1 else "short",
        entry=price,
        stop=stop,
        take_profit=take_profit,
        rr=rr,
        score=score,
        qualified=qualified,
        htf_trend=htf_trend,
        structure=structure_text,
        trigger=trigger_text,
        zone_label=zone_label,
        reasons=reasons,
        components=components,
        candle_ts=entry_candles[-1].ts,
        price=price,
        atr=e_atr,
        risk_distance=risk_distance,
        risk_pct=risk_distance / price * 100.0,
        strategy=strategy,
        regime=regime_state.regime,
        regime_confidence=regime_state.confidence,
        signal_confidence=confidence,
        risk_multiplier=risk_multiplier,
        indicators={
            "adx": adx_value,
            "rsi": e_rsi,
            "atr": e_atr,
            "atr_pct": e_atr / price * 100.0 if price else 0.0,
            "volume_ratio": volume_ratio,
            "ema20": float(e_ema20),
        },
        rejection_reasons=rejection_reasons,
    )
    status = "signal" if qualified else "below-threshold"
    reason = (
        f"Score {score:.0f}/{effective_min_score:.0f}, "
        f"confidence {confidence:.0f}/{min_confidence:.0f} — "
        f"{'tradeable' if qualified else 'blocked'}"
    )
    return analysis, Diagnostics(
        status=status,
        reason=reason,
        price=price,
        htf_trend=htf_trend,
        structure=structure_text,
        score=score,
        components=components,
        regime=regime_state.regime,
        regime_confidence=regime_state.confidence,
        strategy=strategy,
        confidence=confidence,
        rejection_reasons=rejection_reasons,
    )
