from __future__ import annotations

from collections.abc import Sequence


def sma(values: Sequence[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    window = sum(values[:period])
    out[period - 1] = window / period
    for i in range(period, len(values)):
        window += values[i] - values[i - period]
        out[i] = window / period
    return out


def ema(values: Sequence[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    multiplier = 2.0 / (period + 1.0)
    previous = seed
    for i in range(period, len(values)):
        previous = (values[i] - previous) * multiplier + previous
        out[i] = previous
    return out


def true_ranges(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float]) -> list[float]:
    ranges: list[float] = []
    for i in range(len(highs)):
        if i == 0:
            ranges.append(highs[i] - lows[i])
        else:
            ranges.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
    return ranges


def atr(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], period: int = 14) -> list[float | None]:
    ranges = true_ranges(highs, lows, closes)
    return sma(ranges, period)


def volume_sma(volumes: Sequence[float], period: int = 20) -> list[float | None]:
    return sma(volumes, period)


def rsi(values: Sequence[float], period: int = 14) -> list[float | None]:
    """Wilder's Relative Strength Index.

    Returns a list aligned with *values*; the first *period* entries are
    ``None`` because the indicator needs a full warm-up window.
    """
    out: list[float | None] = [None] * len(values)
    if period <= 0 or len(values) <= period:
        return out

    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        change = values[i] - values[i - 1]
        gains += max(change, 0.0)
        losses += max(-change, 0.0)
    avg_gain = gains / period
    avg_loss = losses / period

    def _value(gain: float, loss: float) -> float:
        if loss <= 0:
            return 100.0
        rs = gain / loss
        return 100.0 - (100.0 / (1.0 + rs))

    out[period] = _value(avg_gain, avg_loss)
    for i in range(period + 1, len(values)):
        change = values[i] - values[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(change, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0.0)) / period
        out[i] = _value(avg_gain, avg_loss)
    return out


def adx(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    period: int = 14,
) -> list[float | None]:
    """Wilder's Average Directional Index.

    ADX measures trend strength, not direction.  Values below ~18 indicate a
    weak/ranging market; values above ~25 indicate a directional market.
    """
    n = len(closes)
    out: list[float | None] = [None] * n
    if period <= 0 or n < period * 2 + 1:
        return out

    trs = true_ranges(highs, lows, closes)
    plus_dm = [0.0] * n
    minus_dm = [0.0] * n
    for i in range(1, n):
        up = highs[i] - highs[i - 1]
        down = lows[i - 1] - lows[i]
        plus_dm[i] = up if up > down and up > 0 else 0.0
        minus_dm[i] = down if down > up and down > 0 else 0.0

    # Seed Wilder's smoothing with the simple average of the first window.
    tr_smooth = sum(trs[1 : period + 1]) / period
    plus_smooth = sum(plus_dm[1 : period + 1]) / period
    minus_smooth = sum(minus_dm[1 : period + 1]) / period

    dx_values: list[tuple[int, float]] = []
    for i in range(period, n):
        if i > period:
            tr_smooth = (tr_smooth * (period - 1) + trs[i]) / period
            plus_smooth = (plus_smooth * (period - 1) + plus_dm[i]) / period
            minus_smooth = (minus_smooth * (period - 1) + minus_dm[i]) / period
        plus_di = 100.0 * plus_smooth / tr_smooth if tr_smooth > 0 else 0.0
        minus_di = 100.0 * minus_smooth / tr_smooth if tr_smooth > 0 else 0.0
        total = plus_di + minus_di
        dx = 100.0 * abs(plus_di - minus_di) / total if total > 0 else 0.0
        dx_values.append((i, dx))

    if len(dx_values) < period:
        return out

    first = sum(dx for _, dx in dx_values[:period]) / period
    out[dx_values[period - 1][0]] = first
    previous = first
    for index, dx in dx_values[period:]:
        previous = (previous * (period - 1) + dx) / period
        out[index] = previous
    return out


def bollinger(
    values: Sequence[float], period: int = 20, num_std: float = 2.0
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Return (upper, middle, lower) Bollinger bands."""
    middle = sma(values, period)
    upper: list[float | None] = [None] * len(values)
    lower: list[float | None] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return upper, middle, lower
    for i in range(period - 1, len(values)):
        window = values[i - period + 1 : i + 1]
        mean = middle[i]
        if mean is None:
            continue
        variance = sum((value - mean) ** 2 for value in window) / period
        deviation = variance**0.5
        upper[i] = mean + num_std * deviation
        lower[i] = mean - num_std * deviation
    return upper, middle, lower


def percentile_rank(values: Sequence[float], value: float) -> float:
    """Fraction of *values* at or below *value* (0.0–1.0)."""
    if not values:
        return 0.5
    ordered = sorted(values)
    count = sum(1 for item in ordered if item <= value)
    return count / len(ordered)


def slope(values: Sequence[float], lookback: int = 10) -> float:
    """Simple normalized slope over the last *lookback* values."""
    if len(values) < 2 or lookback < 2:
        return 0.0
    window = list(values[-lookback:])
    if len(window) < 2:
        return 0.0
    first = window[0]
    last = window[-1]
    if first == 0:
        return 0.0
    return (last - first) / abs(first)


def last_value(series: Sequence[float | None]) -> float | None:
    for value in reversed(series):
        if value is not None:
            return value
    return None


def pct_change(new: float, old: float) -> float:
    if old == 0:
        return 0.0
    return (new - old) / old * 100.0
