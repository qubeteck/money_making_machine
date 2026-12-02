from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Sequence

from app.strategy import indicators
from app.strategy.adaptive import analyze_adaptive
from app.strategy.confluence import _in_session, _signal_confidence
from app.strategy.regime import RegimeState, detect_regime
from app.strategy.structure import (
    StructureEvent,
    Zone,
    detect_fvgs,
    detect_order_blocks,
    detect_structure,
    detect_swings,
)
from app.strategy.types import Candle, timeframe_seconds
from app.trading_config import ADAPTIVE, REGIME, RISK_GUARDRAILS, STRATEGY, TRADING_DEFAULTS


@dataclass(slots=True)
class TimedZone:
    zone: Zone
    dead_index: int | None


@dataclass(slots=True)
class BacktestTrade:
    side: str
    entry: float
    exit: float
    qty: float
    pnl: float
    r_multiple: float
    stop: float
    take_profit: float
    opened_at: datetime
    closed_at: datetime
    reason: str
    score: float


@dataclass(slots=True)
class BacktestResult:
    symbol: str
    days: int
    starting_balance: float
    final_equity: float = 0.0
    net_pnl: float = 0.0
    return_pct: float = 0.0
    trades: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    max_drawdown_pct: float = 0.0
    avg_r: float = 0.0
    expectancy: float = 0.0
    candles: int = 0
    data_start: datetime | None = None
    data_end: datetime | None = None
    curve: list[tuple[str, float]] = field(default_factory=list)
    trade_list: list[BacktestTrade] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _annotate_zones(
    zones: Sequence[Zone],
    candles: Sequence[Candle],
    max_age: int = int(STRATEGY["structure_zone_max_age_bars"]),
) -> list[TimedZone]:
    timed: list[TimedZone] = []
    for zone in zones:
        dead: int | None = None
        limit = min(len(candles), zone.created_index + max_age)
        for j in range(zone.created_index + 1, limit):
            if zone.direction == 1 and candles[j].low <= zone.bottom:
                dead = j
                break
            if zone.direction == -1 and candles[j].high >= zone.top:
                dead = j
                break
        timed.append(TimedZone(zone=zone, dead_index=dead))
    return timed


def _zone_distance(zone: Zone, price: float) -> float | None:
    if zone.direction == 1:
        if price < zone.bottom:
            return None
        return max(0.0, price - zone.top)
    if price > zone.top:
        return None
    return max(0.0, zone.bottom - price)


def _active_zones(
    timed_zones: Sequence[TimedZone],
    index: int,
    price: float,
    atr_value: float,
    direction: int,
    max_distance_atr: float = float(STRATEGY["structure_zone_distance_atr"]),
    max_age_bars: int = int(STRATEGY["structure_zone_max_age_bars"]),
) -> list[tuple[Zone, float]]:
    if atr_value <= 0:
        return []
    found: list[tuple[Zone, float]] = []
    for timed in timed_zones:
        zone = timed.zone
        if zone.direction != direction:
            continue
        if zone.created_index > index:
            continue
        if timed.dead_index is not None and index >= timed.dead_index:
            continue
        if index - zone.created_index > max_age_bars:
            continue
        distance = _zone_distance(zone, price)
        if distance is not None and distance <= max_distance_atr * atr_value:
            found.append((zone, distance))
    found.sort(key=lambda item: item[1])
    return found


def _last_event_before(events: Sequence[StructureEvent], index: int) -> StructureEvent | None:
    event = None
    for candidate in events:
        if candidate.index <= index:
            event = candidate
        else:
            break
    return event


def _regime_at(
    *,
    trend_candles: Sequence[Candle],
    structure_candles: Sequence[Candle],
    entry_candles: Sequence[Candle],
    trend_tf: str,
    structure_tf: str,
    entry_tf: str,
    trend_index: int,
    structure_index: int,
    entry_index: int,
) -> RegimeState:
    """Regime state aligned to a candidate setup, mirroring the live detector.

    The backtester evaluates closed-candle windows ending at the indexes of the
    setup being tested, so the adaptive regime gate sees the same kind of candle
    context as the live scan loop.
    """
    # Use the same history depth as the live engine (320/320/240 candles).
    # This keeps EMA200, ADX and ATR-percentile values aligned with live scans.
    trend_window = trend_candles[
        max(0, trend_index - int(STRATEGY["live_trend_candles"]) + 1) : trend_index + 1
    ]
    structure_window = structure_candles[
        max(0, structure_index - int(STRATEGY["live_structure_candles"]) + 1) : structure_index + 1
    ]
    entry_window = entry_candles[
        max(0, entry_index - int(STRATEGY["live_entry_candles"]) + 1) : entry_index + 1
    ]
    return detect_regime(
        candles_by_tf={
            trend_tf: trend_window,
            structure_tf: structure_window,
            entry_tf: entry_window,
        },
        trend_tf=trend_tf,
        entry_tf=entry_tf,
        structure_tf=structure_tf,
    )


def _adaptive_setup_at(
    *,
    symbol: str,
    trend_candles: Sequence[Candle],
    structure_candles: Sequence[Candle],
    entry_candles: Sequence[Candle],
    trend_tf: str,
    structure_tf: str,
    entry_tf: str,
    trend_index: int,
    structure_index: int,
    entry_index: int,
    min_score: float,
    rr_target: float,
    session_filter: bool,
    session_start_utc: int,
    session_end_utc: int,
    allow_alternatives: bool,
) -> dict | None:
    """Run the regime-based adaptive entry candidates for a single bar.

    Mirrors the live adaptive layer: the SMC trend engine is primary, while the
    breakout / mean-reversion candidates are selected from the detected market
    regime when the trend engine does not produce a qualified setup.
    """
    trend_window = trend_candles[
        max(0, trend_index - int(STRATEGY["live_trend_candles"]) + 1) : trend_index + 1
    ]
    structure_window = structure_candles[
        max(0, structure_index - int(STRATEGY["live_structure_candles"]) + 1) : structure_index + 1
    ]
    entry_window = entry_candles[
        max(0, entry_index - int(STRATEGY["live_entry_candles"]) + 1) : entry_index + 1
    ]
    now = datetime.fromtimestamp(
        entry_candles[entry_index].ts + timeframe_seconds(entry_tf),
        tz=timezone.utc,
    )
    analysis, _diagnostics = analyze_adaptive(
        symbol=symbol,
        candles_by_tf={
            trend_tf: trend_window,
            structure_tf: structure_window,
            entry_tf: entry_window,
        },
        trend_tf=trend_tf,
        structure_tf=structure_tf,
        entry_tf=entry_tf,
        min_score=min_score,
        session_filter=session_filter,
        session_start_utc=session_start_utc,
        session_end_utc=session_end_utc,
        rr_target=rr_target,
        now=now,
        min_confidence=float(ADAPTIVE["min_confidence"]),
        allow_alternatives=allow_alternatives,
    )
    if analysis is None or not analysis.qualified:
        return None
    return {
        "side": analysis.side,
        "direction": 1 if analysis.side == "long" else -1,
        "score": analysis.score,
        "stop": analysis.stop,
        "take_profit": analysis.take_profit,
        "regime": analysis.regime,
        "risk_multiplier": analysis.risk_multiplier,
    }


def _stop_for_long(
    entry: float,
    atr_value: float,
    entry_candles: Sequence[Candle],
    index: int,
    swings,
    zones: Sequence[tuple[Zone, float]],
) -> float:
    lows = [s.price for s in swings if s.kind == "low" and s.confirm_index <= index and s.price < entry]
    candidates = [entry - STRATEGY["stop_swing_atr"] * atr_value]
    if lows:
        candidates.append(max(lows, key=lambda p: p))
    candidates.extend(zone.bottom for zone, _ in zones[:2])
    candidates.append(
        min(
            c.low
            for c in entry_candles[
                max(0, index - STRATEGY["stop_recent_bars"] + 1) : index + 1
            ]
        )
    )
    stop = min(candidates) - STRATEGY["stop_buffer_atr"] * atr_value
    if entry - stop > STRATEGY["stop_max_atr"] * atr_value:
        stop = entry - STRATEGY["stop_fallback_atr"] * atr_value
    if entry - stop < STRATEGY["stop_buffer_atr"] * atr_value:
        stop = entry - STRATEGY["stop_min_atr"] * atr_value
    return stop


def _stop_for_short(
    entry: float,
    atr_value: float,
    entry_candles: Sequence[Candle],
    index: int,
    swings,
    zones: Sequence[tuple[Zone, float]],
) -> float:
    highs = [s.price for s in swings if s.kind == "high" and s.confirm_index <= index and s.price > entry]
    candidates = [entry + STRATEGY["stop_swing_atr"] * atr_value]
    if highs:
        candidates.append(min(highs, key=lambda p: p))
    candidates.extend(zone.top for zone, _ in zones[:2])
    candidates.append(
        max(
            c.high
            for c in entry_candles[
                max(0, index - STRATEGY["stop_recent_bars"] + 1) : index + 1
            ]
        )
    )
    stop = max(candidates) + STRATEGY["stop_buffer_atr"] * atr_value
    if stop - entry > STRATEGY["stop_max_atr"] * atr_value:
        stop = entry + STRATEGY["stop_fallback_atr"] * atr_value
    if stop - entry < STRATEGY["stop_buffer_atr"] * atr_value:
        stop = entry + STRATEGY["stop_min_atr"] * atr_value
    return stop


def run_backtest(
    symbol: str,
    entry_candles: Sequence[Candle],
    structure_candles: Sequence[Candle],
    trend_candles: Sequence[Candle],
    *,
    trend_timeframe: str = str(TRADING_DEFAULTS["trend_timeframe"]),
    structure_timeframe: str = str(TRADING_DEFAULTS["structure_timeframe"]),
    entry_timeframe: str = str(TRADING_DEFAULTS["entry_timeframe"]),
    starting_balance: float = float(TRADING_DEFAULTS["starting_balance"]),
    risk_pct: float = float(TRADING_DEFAULTS["risk_pct"]),
    leverage: int = int(TRADING_DEFAULTS["leverage"]),
    min_score: float = float(TRADING_DEFAULTS["min_score"]),
    fee_pct: float = float(TRADING_DEFAULTS["taker_fee_pct"]),
    slippage_pct: float = float(TRADING_DEFAULTS["slippage_pct"]),
    rr_target: float = float(STRATEGY["rr_target"]),
    max_hold_bars: int = int(STRATEGY["max_hold_bars"]),
    session_filter: bool = bool(TRADING_DEFAULTS["session_filter"]),
    session_start_utc: int = int(TRADING_DEFAULTS["session_start_utc"]),
    session_end_utc: int = int(TRADING_DEFAULTS["session_end_utc"]),
    allow_alternatives: bool = False,
) -> BacktestResult:
    """Approximate, conservative vector of the live strategy. No funding, no partial fills."""
    entry_candles = list(entry_candles)
    structure_candles = list(structure_candles)
    trend_candles = list(trend_candles)
    result = BacktestResult(symbol=symbol, days=0, starting_balance=starting_balance)
    result.candles = len(entry_candles)
    if (
        len(entry_candles) < STRATEGY["backtest_min_entry_candles"]
        or len(structure_candles) < STRATEGY["min_structure_candles"]
        or len(trend_candles) < STRATEGY["min_trend_candles"]
    ):
        result.warnings.append("Not enough candles for a backtest.")
        return result

    e_tf = timeframe_seconds(entry_timeframe)
    s_tf = timeframe_seconds(structure_timeframe)
    t_tf = timeframe_seconds(trend_timeframe)
    result.data_start = entry_candles[0].dt
    result.data_end = entry_candles[-1].dt

    e_highs = [c.high for c in entry_candles]
    e_lows = [c.low for c in entry_candles]
    e_closes = [c.close for c in entry_candles]
    e_volumes = [c.volume for c in entry_candles]
    e_atr = indicators.atr(e_highs, e_lows, e_closes, STRATEGY["atr_period"])
    e_ema20 = indicators.ema(e_closes, STRATEGY["ema_fast"])
    e_vol_avg = indicators.volume_sma(e_volumes, STRATEGY["volume_lookback"])
    e_rsi = indicators.rsi(e_closes, int(REGIME["rsi_period"]))
    e_adx = indicators.adx(e_highs, e_lows, e_closes, int(REGIME["adx_period"]))

    t_closes = [c.close for c in trend_candles]
    t_ema50 = indicators.ema(t_closes, STRATEGY["ema_slow"])
    t_ema200 = indicators.ema(t_closes, STRATEGY["ema_trend"])
    t_close_times = [c.ts + t_tf for c in trend_candles]

    s_closes = [c.close for c in structure_candles]
    s_ema20 = indicators.ema(s_closes, STRATEGY["ema_fast"])
    s_ema50 = indicators.ema(s_closes, STRATEGY["ema_slow"])
    s_atr = indicators.atr(
        [c.high for c in structure_candles],
        [c.low for c in structure_candles],
        s_closes,
        STRATEGY["atr_period"],
    )
    s_close_times = [c.ts + s_tf for c in structure_candles]
    s_swings = detect_swings(structure_candles)
    s_events = detect_structure(structure_candles, s_swings)
    s_zones = _annotate_zones(
        detect_order_blocks(structure_candles, s_events)
        + detect_fvgs(
            structure_candles,
            min_gap=(s_atr[-1] or 0.0) * STRATEGY["fvg_gap_structure_atr"],
        ),
        structure_candles,
    )

    e_swings = detect_swings(entry_candles)
    e_events = detect_structure(entry_candles, e_swings)
    e_zones = _annotate_zones(
        detect_order_blocks(entry_candles, e_events)
        + detect_fvgs(
            entry_candles, min_gap=(e_atr[-1] or 0.0) * STRATEGY["fvg_gap_entry_atr"]
        ),
        entry_candles,
        max_age=STRATEGY["entry_zone_max_age_bars"],
    )

    equity = float(starting_balance)
    peak = equity
    max_dd = 0.0
    curve: list[tuple[str, float]] = [(entry_candles[0].dt.isoformat(), equity)]
    trades: list[BacktestTrade] = []

    def signal_at(i: int) -> dict | None:
        candle = entry_candles[i]
        now_time = candle.ts + e_tf
        t_idx = bisect_right(t_close_times, now_time) - 1
        s_idx = bisect_right(s_close_times, now_time) - 1
        if (
            t_idx < STRATEGY["backtest_min_trend_index"]
            or s_idx < STRATEGY["backtest_min_structure_index"]
            or i < STRATEGY["backtest_entry_warmup_bars"]
        ):
            return None
        if session_filter:
            hour = datetime.fromtimestamp(now_time, tz=timezone.utc).hour
            if not _in_session(hour, session_start_utc, session_end_utc):
                return None
        ema50 = t_ema50[t_idx]
        ema200 = t_ema200[t_idx]
        if ema50 is None or ema200 is None:
            return None
        price = candle.close
        if ema50 > ema200 and price > ema50:
            direction = 1
        elif ema50 < ema200 and price < ema50:
            direction = -1
        else:
            return None

        regime = _regime_at(
            trend_candles=trend_candles,
            structure_candles=structure_candles,
            entry_candles=entry_candles,
            trend_tf=trend_timeframe,
            structure_tf=structure_timeframe,
            entry_tf=entry_timeframe,
            trend_index=t_idx,
            structure_index=s_idx,
            entry_index=i,
        )
        if not regime.tradeable:
            # Mirror the live adaptive layer: uncertain regimes and extreme
            # volatility disable new entries entirely.
            return None

        s_event = _last_event_before(s_events, s_idx)
        if s_event is None or s_event.direction != direction:
            return None
        if s_idx - s_event.index > STRATEGY["structure_max_age_bars"]:
            return None

        s_atr_value = s_atr[s_idx] or 0.0
        s_near = _active_zones(
            s_zones,
            s_idx,
            price,
            s_atr_value,
            direction,
            max_distance_atr=STRATEGY["structure_zone_distance_atr"],
        )
        e_event = _last_event_before(e_events, i)
        if e_event is None or e_event.direction != direction:
            return None
        if i - e_event.index > STRATEGY["trigger_max_age_bars"]:
            return None

        atr_value = e_atr[i] or 0.0
        ema20_value = e_ema20[i]
        if atr_value <= 0 or ema20_value is None:
            return None
        if abs(price - ema20_value) > STRATEGY["max_ema_distance_atr"] * atr_value:
            return None
        e_near = _active_zones(
            e_zones,
            i,
            price,
            atr_value,
            direction,
            max_distance_atr=STRATEGY["entry_zone_distance_atr"],
        )

        pullback_start = max(0, i - STRATEGY["pullback_lookback"] + 1)
        if direction == 1:
            pullback_ref = e_near[0][0].top if e_near else ema20_value
            if (
                min(e_lows[pullback_start : i + 1])
                > pullback_ref + STRATEGY["pullback_buffer_atr"] * atr_value
            ):
                return None
        else:
            pullback_ref = e_near[0][0].bottom if e_near else ema20_value
            if (
                max(e_highs[pullback_start : i + 1])
                < pullback_ref - STRATEGY["pullback_buffer_atr"] * atr_value
            ):
                return None

        momentum_ok = (
            s_ema20[s_idx] is not None
            and s_ema50[s_idx] is not None
            and ((s_ema20[s_idx] > s_ema50[s_idx]) if direction == 1 else (s_ema20[s_idx] < s_ema50[s_idx]))
        )
        vol_avg = e_vol_avg[i] or 0.0
        volume_ok = (
            vol_avg > 0
            and e_volumes[i] / vol_avg >= STRATEGY["volume_multiplier"]
        )

        score = (
            STRATEGY["score_trend"]
            + (STRATEGY["score_momentum"] if momentum_ok else 0)
            + STRATEGY["score_structure"]
            + STRATEGY["score_trigger"]
            + (STRATEGY["score_structure_zone"] if s_near else 0)
            + (STRATEGY["score_entry_zone"] if e_near else 0)
            + (STRATEGY["score_volume"] if volume_ok else 0)
        )
        effective_min_score = min_score + (5.0 if regime.volatility == "high" else 0.0)
        if score < effective_min_score:
            return None

        rsi_value = e_rsi[i] or 50.0
        adx_value = max(regime.adx, e_adx[i] or 0.0)
        volume_ratio = e_volumes[i] / vol_avg if vol_avg > 0 else 0.0
        confidence = _signal_confidence(
            score,
            regime,
            rsi_value,
            adx_value,
            rr_target,
            volume_ratio,
            direction,
        )
        if confidence < float(ADAPTIVE["min_confidence"]):
            return None

        if direction == 1:
            stop = _stop_for_long(price, atr_value, entry_candles, i, e_swings, e_near or s_near)
        else:
            stop = _stop_for_short(price, atr_value, entry_candles, i, e_swings, e_near or s_near)
        risk_distance = abs(price - stop)
        if risk_distance <= 0:
            return None
        return {
            "side": "long" if direction == 1 else "short",
            "direction": direction,
            "score": score,
            "confidence": confidence,
            "stop": stop,
            "take_profit": price + direction * rr_target * risk_distance,
            "regime": regime,
            "risk_multiplier": regime.risk_multiplier,
        }

    i = STRATEGY["backtest_min_entry_index"]
    while i < len(entry_candles) - 1:
        setup = signal_at(i)
        if setup is None:
            # No trend/pullback setup: let the regime-based adaptive layer
            # evaluate its breakout / mean-reversion candidates.
            candle_now = entry_candles[i]
            adaptive_trend_index = bisect_right(t_close_times, candle_now.ts + e_tf) - 1
            adaptive_structure_index = bisect_right(s_close_times, candle_now.ts + s_tf) - 1
            setup = _adaptive_setup_at(
                symbol=symbol,
                trend_candles=trend_candles,
                structure_candles=structure_candles,
                entry_candles=entry_candles,
                trend_tf=trend_timeframe,
                structure_tf=structure_timeframe,
                entry_tf=entry_timeframe,
                trend_index=adaptive_trend_index,
                structure_index=adaptive_structure_index,
                entry_index=i,
                min_score=min_score,
                rr_target=rr_target,
                session_filter=session_filter,
                session_start_utc=session_start_utc,
                session_end_utc=session_end_utc,
                allow_alternatives=allow_alternatives,
            )
        if setup is None:
            i += 1
            continue

        next_candle = entry_candles[i + 1]
        direction = setup["direction"]
        raw_entry = next_candle.open
        entry = raw_entry * (1 + direction * slippage_pct / 100.0)
        stop = setup["stop"]
        take_profit = setup["take_profit"]
        if direction == 1 and (entry >= take_profit or entry <= stop):
            i += 1
            continue
        if direction == -1 and (entry <= take_profit or entry >= stop):
            i += 1
            continue

        risk_distance = abs(entry - stop)
        risk_amount = equity * risk_pct / 100.0 * float(setup.get("risk_multiplier") or 1.0)
        qty = risk_amount / risk_distance
        qty = min(
            qty, equity * leverage * RISK_GUARDRAILS["leverage_notional_factor"] / entry
        )
        if qty <= 0 or qty * entry < STRATEGY["backtest_min_notional_usdt"]:
            i += 1
            continue

        entry_fee = entry * qty * fee_pct / 100.0
        exit_price: float | None = None
        exit_reason = ""
        exit_index = i + 1
        current_stop = stop
        trailing_enabled = bool(ADAPTIVE["trailing_stop_enabled"])
        trailing_trigger_r = float(ADAPTIVE["trailing_trigger_r"])
        trailing_atr_mult = float(ADAPTIVE["trailing_atr_mult"])
        for j in range(i + 1, min(len(entry_candles), i + 2 + max_hold_bars)):
            candle = entry_candles[j]

            # Move the bot-side stop using only the previous closed candle.
            # This avoids using the current bar's low/high after setting a new
            # stop from the current close.
            if trailing_enabled:
                prior = entry_candles[j - 1]
                prior_atr = e_atr[j - 1] or 0.0
                favorable = (prior.close - entry) * direction
                if prior_atr > 0 and favorable >= trailing_trigger_r * risk_distance:
                    candidate = prior.close - direction * trailing_atr_mult * prior_atr
                    minimum_move = 0.1 * prior_atr
                    if direction == 1 and candidate > current_stop + minimum_move:
                        current_stop = candidate
                    elif direction == -1 and candidate < current_stop - minimum_move:
                        current_stop = candidate

            if direction == 1:
                if candle.low <= current_stop:
                    exit_price = (
                        min(candle.open, current_stop)
                        if candle.open < current_stop
                        else current_stop
                    )
                    exit_reason = (
                        "trailing-stop" if current_stop > stop else "stop-loss"
                    )
                    exit_index = j
                    break
                if candle.high >= take_profit:
                    exit_price = take_profit if candle.open < take_profit else candle.open
                    exit_reason = "take-profit"
                    exit_index = j
                    break
            else:
                if candle.high >= current_stop:
                    exit_price = (
                        max(candle.open, current_stop)
                        if candle.open > current_stop
                        else current_stop
                    )
                    exit_reason = (
                        "trailing-stop" if current_stop < stop else "stop-loss"
                    )
                    exit_index = j
                    break
                if candle.low <= take_profit:
                    exit_price = take_profit if candle.open > take_profit else candle.open
                    exit_reason = "take-profit"
                    exit_index = j
                    break
            if j >= i + max_hold_bars:
                exit_price = candle.close
                exit_reason = "time-stop"
                exit_index = j
                break

        if exit_price is None:
            exit_price = entry_candles[min(i + max_hold_bars, len(entry_candles) - 1)].close
            exit_reason = "time-stop"
            exit_index = min(i + max_hold_bars, len(entry_candles) - 1)

        exit_fill = exit_price * (1 - direction * slippage_pct / 100.0)
        exit_fee = exit_fill * qty * fee_pct / 100.0
        gross = (exit_fill - entry) * qty * direction
        pnl = gross - entry_fee - exit_fee
        r_multiple = pnl / (risk_distance * qty) if risk_distance > 0 else 0.0
        equity += pnl
        peak = max(peak, equity)
        if peak > 0:
            max_dd = max(max_dd, (peak - equity) / peak * 100.0)

        opened = entry_candles[i + 1]
        closed = entry_candles[exit_index]
        trade = BacktestTrade(
            side=setup["side"],
            entry=entry,
            exit=exit_fill,
            qty=qty,
            pnl=pnl,
            r_multiple=r_multiple,
            stop=stop,
            take_profit=take_profit,
            opened_at=datetime.fromtimestamp(opened.ts, tz=timezone.utc),
            closed_at=datetime.fromtimestamp(closed.ts + e_tf, tz=timezone.utc),
            reason=exit_reason,
            score=setup["score"],
        )
        trades.append(trade)
        curve.append((trade.closed_at.isoformat(), equity))
        i = max(exit_index + 1, i + 1)

    result.final_equity = equity
    result.net_pnl = equity - starting_balance
    result.return_pct = (equity / starting_balance - 1) * 100.0 if starting_balance else 0.0
    result.trades = len(trades)
    result.wins = sum(1 for t in trades if t.pnl > 0)
    result.losses = sum(1 for t in trades if t.pnl < 0)
    result.win_rate = result.wins / result.trades * 100.0 if trades else 0.0
    gross_profit = sum(t.pnl for t in trades if t.pnl > 0)
    gross_loss = abs(sum(t.pnl for t in trades if t.pnl < 0))
    result.profit_factor = gross_profit / gross_loss if gross_loss > 0 else (999.0 if gross_profit > 0 else 0.0)
    result.avg_r = sum(t.r_multiple for t in trades) / len(trades) if trades else 0.0
    result.expectancy = result.net_pnl / len(trades) if trades else 0.0
    result.max_drawdown_pct = max_dd
    result.curve = curve
    result.trade_list = trades
    result.days = max(1, round((entry_candles[-1].ts - entry_candles[0].ts) / 86400))
    return result
