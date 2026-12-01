from __future__ import annotations

import logging
import math
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import BotLog, BotSetting, EquitySnapshot, JobRun, ScanResult
from app.services.market import display_symbol, normalize_symbol
from app.trading_config import (
    BACKTEST_DEFAULTS,
    BOOTSTRAP_FIELDS,
    RISK_GUARDRAILS,
    STRATEGY,
    TIMEFRAME_OPTIONS,
    TRADING_DEFAULTS,
    TRADING_LIMITS,
    VALID_TIMEFRAMES as ALLOWED_TIMEFRAMES,
)

logger = logging.getLogger(__name__)

VALID_TIMEFRAMES = set(ALLOWED_TIMEFRAMES)
_SYMBOL_RE = re.compile(
    r"^[A-Za-z0-9]{2,20}(?:[/_-][A-Za-z0-9]{2,20})?(?::[A-Za-z0-9]{2,20})?$"
)
_CHAT_ID_RE = re.compile(r"^-?\d+$")


class SettingsValidationError(ValueError):
    """Raised when submitted settings cannot be applied."""


def get_bot_settings(db: Session) -> BotSetting:
    """Return the singleton settings row, seeding it from the environment once.

    The ``TRADING_*`` variables in ``.env`` are bootstrap values. They are
    applied only when the row is created; after that the Settings UI, the REST
    API and Telegram are the source of truth.
    """
    row = db.get(BotSetting, 1)
    if row is None:
        row = BotSetting(id=1)
        db.add(row)
        db.flush()
        try:
            _apply_settings(row, _bootstrap_form())
        except SettingsValidationError as exc:
            logger.warning(
                "Invalid TRADING_* bootstrap settings (%s); using code defaults.", exc
            )
        db.flush()
    _enforce_runtime_limits(row)
    return row


def _enforce_runtime_limits(row: BotSetting) -> None:
    """Clamp rows created by older builds to the current hard safety limits."""
    max_positions = int(TRADING_LIMITS["max_open_positions"]["max"])
    max_risk = float(TRADING_LIMITS["risk_pct"]["max"])
    if int(row.max_open_positions or 0) > max_positions:
        row.max_open_positions = max_positions
    if float(row.risk_pct or 0.0) > max_risk:
        row.risk_pct = max_risk


def _bootstrap_form() -> dict[str, Any]:
    env = get_settings()
    return {field: getattr(env, f"trading_{field}") for field in BOOTSTRAP_FIELDS}


def settings_snapshot(settings: BotSetting) -> dict[str, Any]:
    """The settings that define a strategy run (used by validation/backtests)."""
    return {field: getattr(settings, field) for field in BOOTSTRAP_FIELDS}


def settings_metadata() -> dict[str, Any]:
    """Serializable metadata so every UI can use the same defaults and limits."""
    return {
        "defaults": dict(TRADING_DEFAULTS),
        "limits": {key: dict(value) for key, value in TRADING_LIMITS.items()},
        "timeframes": list(ALLOWED_TIMEFRAMES),
        "timeframe_options": {
            key: list(value) for key, value in TIMEFRAME_OPTIONS.items()
        },
        "backtest": dict(BACKTEST_DEFAULTS),
        "strategy": dict(STRATEGY),
        "risk_guardrails": dict(RISK_GUARDRAILS),
    }


def validate_settings_form(data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Validate a settings form submission.

    Returns
    -------
    cleaned : dict
        Validated and coerced values ready for ``_apply_settings``.
    errors : list[str]
        Human-readable error messages. Empty list means success.
    """
    errors: list[str] = []
    cleaned: dict[str, Any] = {}

    # Symbols — required.
    raw_symbols = data.get("symbols", "")
    if not raw_symbols or not str(raw_symbols).strip():
        errors.append("Add at least one symbol.")
    else:
        try:
            parsed = parse_symbols(str(raw_symbols))
            if not parsed:
                errors.append("Add at least one symbol.")
            else:
                cleaned["symbols"] = symbols_text(str(raw_symbols))
        except SettingsValidationError as exc:
            errors.append(str(exc))

    # Timeframes.
    for key, label in (("trend_timeframe", "Trend timeframe"), ("structure_timeframe", "Structure timeframe"), ("entry_timeframe", "Execution timeframe")):
        raw = data.get(key, "")
        if not raw:
            errors.append(f"{label} is required.")
        elif raw not in VALID_TIMEFRAMES:
            allowed = ", ".join(sorted(VALID_TIMEFRAMES))
            errors.append(f"{label} must be one of: {allowed}.")
        else:
            cleaned[key] = raw

    # Numeric bounded fields.
    numeric_fields = {
        "risk_pct": (
            float(TRADING_LIMITS["risk_pct"]["min"]),
            float(TRADING_LIMITS["risk_pct"]["max"]),
        ),
        "max_daily_loss_pct": (0.1, 20.0),
        "max_open_positions": (
            int(TRADING_LIMITS["max_open_positions"]["min"]),
            int(TRADING_LIMITS["max_open_positions"]["max"]),
        ),
        "min_score": (0.0, 100.0),
        "leverage": (1, 50),
        "starting_balance": (10.0, 10_000_000),
        "taker_fee_pct": (0.0, 1.0),
        "slippage_pct": (0.0, 1.0),
        "session_start_utc": (0, 23),
        "session_end_utc": (0, 23),
    }
    for key, (low, high) in numeric_fields.items():
        raw = data.get(key, "")
        if raw is None or str(raw).strip() == "":
            # Keep current value — blank is OK; the API/UI will fall back.
            continue
        try:
            val = float(str(raw).strip())
        except (TypeError, ValueError):
            label_map = {
                "risk_pct": "Risk per trade %",
                "max_daily_loss_pct": "Daily loss stop %",
                "max_open_positions": "Max open positions",
                "min_score": "Minimum confluence score",
                "leverage": "Leverage cap",
                "starting_balance": "Paper starting balance",
                "taker_fee_pct": "Taker fee % / side",
                "slippage_pct": "Slippage % / fill",
                "session_start_utc": "Session start hour (UTC)",
                "session_end_utc": "Session end hour (UTC)",
            }
            errors.append(f"{label_map.get(key, key)} must be a number.")
        else:
            if not math.isfinite(val):
                label_map = {
                    "risk_pct": "Risk per trade %",
                    "max_daily_loss_pct": "Daily loss stop %",
                    "max_open_positions": "Max open positions",
                    "min_score": "Minimum confluence score",
                    "leverage": "Leverage cap",
                    "starting_balance": "Paper starting balance",
                    "taker_fee_pct": "Taker fee % / side",
                    "slippage_pct": "Slippage % / fill",
                    "session_start_utc": "Session start hour (UTC)",
                    "session_end_utc": "Session end hour (UTC)",
                }
                errors.append(f"{label_map.get(key, key)} must be a finite number.")
            else:
                clamped = max(low, min(high, val))
                cleaned[key] = int(clamped) if key == "max_open_positions" else clamped

    # Session filter.
    sf = data.get("session_filter", "")
    cleaned["session_filter"] = bool(sf) if sf not in (None, "", "off") else False

    return cleaned, errors


def parse_symbols(value: str) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in value.replace("\n", ",").split(","):
        symbol = normalize_symbol(raw)
        if symbol and symbol not in seen:
            seen.add(symbol)
            result.append(symbol)
    return result


def symbols_text(value: str) -> str:
    return ", ".join(display_symbol(s) for s in parse_symbols(value))


def update_bot_settings(
    db: Session, form: Mapping[str, Any], user_subject: int | None = None
) -> BotSetting:
    """Apply a partial settings update.

    Blank numeric fields keep their current value so an incomplete form cannot
    wipe the risk configuration. Symbols are required because an empty list
    would silently stop the scanner.

    If *user_subject* is provided (the authenticated user's ID), the returned
    BotSetting row gets ``user_id`` set so that per-user settings are isolated.
    When *user_subject* is ``None`` the existing single-row behaviour is preserved.
    """
    row = get_bot_settings(db)
    return _apply_settings(row, form, user_subject)


def _apply_settings(
    row: BotSetting, form: Mapping[str, Any], user_subject: int | None = None
) -> BotSetting:
    row.user_id = user_subject

    row.symbols = _symbols(form, row.symbols)
    row.trend_timeframe = _timeframe(
        form, "trend_timeframe", row.trend_timeframe, "Trend timeframe"
    )
    row.structure_timeframe = _timeframe(
        form, "structure_timeframe", row.structure_timeframe, "Structure timeframe"
    )
    row.entry_timeframe = _timeframe(
        form, "entry_timeframe", row.entry_timeframe, "Execution timeframe"
    )

    row.risk_pct = _bounded(form, "risk_pct", row.risk_pct)
    row.max_daily_loss_pct = _bounded(
        form, "max_daily_loss_pct", row.max_daily_loss_pct
    )
    row.max_open_positions = _bounded(
        form, "max_open_positions", row.max_open_positions
    )
    row.min_score = _bounded(form, "min_score", row.min_score)
    row.leverage = _bounded(form, "leverage", row.leverage)
    row.starting_balance = _bounded(form, "starting_balance", row.starting_balance)
    row.taker_fee_pct = _bounded(form, "taker_fee_pct", row.taker_fee_pct)
    row.slippage_pct = _bounded(form, "slippage_pct", row.slippage_pct)

    row.session_filter = _checkbox(form, "session_filter", row.session_filter)
    row.session_start_utc = _bounded(
        form, "session_start_utc", row.session_start_utc
    )
    row.session_end_utc = _bounded(form, "session_end_utc", row.session_end_utc)
    row.telegram_chat_id = _chat_ids(form, row.telegram_chat_id)
    row.updated_at = datetime.now(timezone.utc)
    return row


def _bounded(form: Mapping[str, Any], key: str, current: Any) -> float | int:
    spec = TRADING_LIMITS[key]
    return _number(
        form,
        key,
        current,
        float(spec["min"]),
        float(spec["max"]),
        integer=bool(spec.get("integer", False)),
        label=str(spec.get("label", key)),
    )


def _submitted(form: Mapping[str, Any], key: str) -> Any:
    """Return one or more submitted values, or None when the field is absent."""
    getlist = getattr(form, "getlist", None)
    if callable(getlist):
        values = getlist(key)
        return values if values else None
    if key in form:
        return form.get(key)
    return None


def _last_value(values: Any) -> Any:
    if isinstance(values, list):
        return values[-1] if values else None
    return values


def _text(form: Mapping[str, Any], key: str, current: Any) -> str:
    values = _submitted(form, key)
    if values is None:
        return str(current or "")
    return str(_last_value(values) or "").strip()


def _timeframe(form: Mapping[str, Any], key: str, current: Any, label: str) -> str:
    value = _text(form, key, current)
    if not value:
        return str(current or "")
    if value not in VALID_TIMEFRAMES:
        allowed = ", ".join(sorted(VALID_TIMEFRAMES))
        raise SettingsValidationError(f"{label} must be one of: {allowed}.")
    return value


def _number(
    form: Mapping[str, Any],
    key: str,
    current: Any,
    low: float,
    high: float,
    *,
    integer: bool = False,
    label: str | None = None,
) -> float | int:
    values = _submitted(form, key)
    raw = _last_value(values) if values is not None else None
    if values is None or raw is None or str(raw).strip() == "":
        value = _as_number(current, low, high)
    else:
        try:
            value = float(str(raw).strip())
        except (TypeError, ValueError) as exc:
            raise SettingsValidationError(f"{label or key} must be a number.") from exc
        if not math.isfinite(value):
            raise SettingsValidationError(f"{label or key} must be a finite number.")
        value = _clamp(value, low, high)
    return int(value) if integer else value


def _as_number(current: Any, low: float, high: float) -> float:
    try:
        value = float(current)
    except (TypeError, ValueError):
        value = low
    if not math.isfinite(value):
        value = low
    return _clamp(value, low, high)


def _checkbox(form: Mapping[str, Any], key: str, current: Any) -> bool:
    values = _submitted(form, key)
    if values is None:
        return bool(current)
    if not isinstance(values, list):
        values = [values]
    return any(_truthy(value) for value in values)


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"on", "true", "1", "yes"}


def _symbols(form: Mapping[str, Any], current: Any) -> str:
    values = _submitted(form, "symbols")
    if values is None:
        return str(current or "")
    raw = str(_last_value(values) or "").strip()
    if not raw:
        raise SettingsValidationError("Add at least one symbol.")
    tokens = [part.strip() for part in re.split(r"[,;\n]+", raw) if part.strip()]
    if not tokens:
        raise SettingsValidationError("Add at least one symbol.")
    invalid = [token for token in tokens if not _SYMBOL_RE.fullmatch(token)]
    if invalid:
        raise SettingsValidationError(f"Invalid symbol: {invalid[0]}")
    parsed = parse_symbols(",".join(tokens))
    if not parsed:
        raise SettingsValidationError("Add at least one symbol.")
    return ", ".join(display_symbol(symbol) for symbol in parsed)


def _chat_ids(form: Mapping[str, Any], current: Any) -> str:
    values = _submitted(form, "telegram_chat_id")
    if values is None:
        return str(current or "")
    raw = str(_last_value(values) or "").strip()
    if not raw:
        return ""
    parts = [part.strip() for part in raw.replace(";", ",").split(",") if part.strip()]
    invalid = [part for part in parts if not _CHAT_ID_RE.fullmatch(part)]
    if invalid:
        raise SettingsValidationError(f"Invalid Telegram chat ID: {invalid[0]}")
    return ", ".join(parts)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


# ------------------------------------------------------------------
# P1-09: Retention / pruning for unbounded operational tables.
# The following tables can grow without bound and should be pruned
# periodically (e.g. via a scheduled job or cron).
#
#   * BotLog       – application log records.
#   * ScanResult   – per-symbol scan snapshots.
#   * JobRun       – scheduler job execution history.
#   * EquitySnapshot – equity/balance history.
#
# Each function keeps only records younger than *keep_days* and removes
# older ones.  If *keep_days* is ``None`` the function is a no-op,
# allowing the caller to configure retention per deployment.
# ------------------------------------------------------------------


def _prune(db: Session, model: type, column, keep_days: int | None) -> int:
    """Delete rows older than *keep_days* and return the deleted count.

    ``keep_days=None`` disables retention for that table.  The caller owns the
    transaction; this helper never commits on its own.
    """
    if keep_days is None:
        return 0
    if keep_days < 1:
        keep_days = 1
    cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
    result = db.execute(delete(model).where(column < cutoff))
    return int(result.rowcount or 0)


def prune_bot_logs(db: Session, keep_days: int | None = None) -> int:
    """Remove *BotLog* entries older than *keep_days*."""
    return _prune(db, BotLog, BotLog.created_at, keep_days)


def prune_scan_results(db: Session, keep_days: int | None = None) -> int:
    """Remove *ScanResult* entries older than *keep_days*."""
    return _prune(db, ScanResult, ScanResult.created_at, keep_days)


def prune_job_runs(db: Session, keep_days: int | None = None) -> int:
    """Remove *JobRun* entries older than *keep_days*."""
    return _prune(db, JobRun, JobRun.started_at, keep_days)


def prune_equity_snapshots(db: Session, keep_days: int | None = None) -> int:
    """Remove *EquitySnapshot* entries older than *keep_days*."""
    return _prune(db, EquitySnapshot, EquitySnapshot.created_at, keep_days)
