from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_scope
from app.models import BotSetting, DailyBacktestResult, JobRun, as_utc
from app.services.market import display_symbol, get_market
from app.services.settings import get_bot_settings, parse_symbols
from app.strategy.backtest import run_backtest
from app.strategy.types import history_days
from app.trading_config import ADAPTIVE, BACKTEST_DEFAULTS, STRATEGY

logger = logging.getLogger(__name__)

DAILY_BACKTEST_JOB = "daily_backtest"


def utc_day_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def _decode_payload(message: str) -> dict[str, Any]:
    try:
        value = json.loads(message or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def _settings_signature(settings: BotSetting, days: int) -> str:
    """Fingerprint every setting that changes a historical validation result."""
    payload = {
        # Sorted so re-ordering the same pairs does not force another run.
        "symbols": sorted(parse_symbols(settings.symbols)),
        "trend_timeframe": settings.trend_timeframe,
        "structure_timeframe": settings.structure_timeframe,
        "entry_timeframe": settings.entry_timeframe,
        "risk_pct": round(float(settings.risk_pct), 6),
        "min_score": round(float(settings.min_score), 6),
        "leverage": int(settings.leverage),
        "starting_balance": round(float(settings.starting_balance), 6),
        "fee_pct": round(float(settings.taker_fee_pct), 6),
        "slippage_pct": round(float(settings.slippage_pct), 6),
        "max_open_positions": int(settings.max_open_positions),
        "max_daily_loss_pct": round(float(settings.max_daily_loss_pct), 6),
        "session_filter": bool(settings.session_filter),
        "session_start_utc": int(settings.session_start_utc),
        "session_end_utc": int(settings.session_end_utc),
        "paper_mode": bool(settings.paper_mode),
        "allow_alternatives": False,
        "rr_target": float(STRATEGY["rr_target"]),
        "max_hold_bars": int(STRATEGY["max_hold_bars"]),
        "min_confidence": float(ADAPTIVE["min_confidence"]),
        "trailing_stop_enabled": bool(ADAPTIVE["trailing_stop_enabled"]),
        "trailing_trigger_r": float(ADAPTIVE["trailing_trigger_r"]),
        "trailing_atr_mult": float(ADAPTIVE["trailing_atr_mult"]),
        "quality": {
            "min_trades": int(BACKTEST_DEFAULTS["min_trades"]),
            "min_return_pct": float(BACKTEST_DEFAULTS["min_return_pct"]),
            "min_profit_factor": float(BACKTEST_DEFAULTS["min_profit_factor"]),
            "max_drawdown_pct": float(BACKTEST_DEFAULTS["max_drawdown_pct"]),
        },
        "days": days,
    }
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:20]


@dataclass(slots=True)
class SymbolBacktest:
    symbol: str
    days: int
    candles: int
    return_pct: float
    trades: int
    win_rate: float
    profit_factor: float
    max_drawdown_pct: float
    data_start: datetime | None
    data_end: datetime | None
    ok: bool
    eligible: bool = False
    error: str = ""
    quality_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": display_symbol(self.symbol),
            "days": self.days,
            "candles": self.candles,
            "return_pct": round(self.return_pct, 2),
            "trades": self.trades,
            "win_rate": round(self.win_rate, 1),
            "profit_factor": round(self.profit_factor, 2),
            "max_drawdown_pct": round(self.max_drawdown_pct, 2),
            "data_start": self.data_start.isoformat() if self.data_start else None,
            "data_end": self.data_end.isoformat() if self.data_end else None,
            "ok": self.ok,
            "eligible": self.eligible,
            "error": self.error,
            "quality_reason": self.quality_reason,
        }


def _stored_result_to_dict(row: DailyBacktestResult) -> dict[str, Any]:
    return {
        "symbol": display_symbol(row.symbol),
        "days": row.days,
        "candles": row.candles,
        "return_pct": round(float(row.return_pct or 0.0), 2),
        "trades": row.trades,
        "win_rate": round(float(row.win_rate or 0.0), 1),
        "profit_factor": round(float(row.profit_factor or 0.0), 2),
        "max_drawdown_pct": round(float(row.max_drawdown_pct or 0.0), 2),
        "data_start": row.data_start.isoformat() if row.data_start else None,
        "data_end": row.data_end.isoformat() if row.data_end else None,
        "ok": bool(row.eligible),
        "eligible": bool(row.eligible),
        "error": row.error or "",
        "quality_reason": row.error or "",
    }


class DailyBacktestGate:
    """Daily historical validation for every configured pair.

    The gate has two independent checks:

    * **Coverage** — enough closed candles and enough calendar span.
    * **Quality** — positive return, profit factor >= 1, enough trades and a
      bounded drawdown.

    A pair is eligible for *new entries* only when both checks pass.  A failed
    pair is excluded instead of blocking every other pair.  Open positions are
    always managed while validation is pending or after a pair is excluded.
    """

    def __init__(self) -> None:
        self._run_lock = threading.Lock()
        self._running = False
        self._last_attempt_at: float | None = None

    @property
    def running(self) -> bool:
        with self._run_lock:
            return self._running

    def _configured_days(self) -> int:
        value = get_settings().daily_backtest_days
        return min(365, max(30, int(value or BACKTEST_DEFAULTS["days"])))

    def _matching_run(
        self, db: Session, signature: str, *, success_only: bool = True
    ) -> JobRun | None:
        start = utc_day_start()
        rows = list(
            db.scalars(
                select(JobRun)
                .where(JobRun.job_name == DAILY_BACKTEST_JOB, JobRun.started_at >= start)
                .order_by(JobRun.started_at.desc())
                .limit(20)
            )
        )
        for row in rows:
            if _decode_payload(row.message).get("signature") != signature:
                continue
            if success_only and row.status != "success":
                continue
            return row
        return None

    def status(self, db: Session, settings: BotSetting | None = None) -> dict[str, Any]:
        env = get_settings()
        settings = settings or get_bot_settings(db)
        symbols = parse_symbols(settings.symbols)
        days = self._configured_days()
        signature = _settings_signature(settings, days)
        state: dict[str, Any] = {
            "enabled": bool(env.daily_backtest_enabled),
            "ready": False,
            "running": self.running,
            "signature": signature,
            "days": days,
            "symbols": [display_symbol(symbol) for symbol in symbols],
            "eligible_symbols": [],
            "excluded_symbols": [],
            "eligible_pairs": [],
            "excluded_pairs": [],
            "results": [],
            "failures": [],
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
            "last_error_at": None,
            "reason": "",
        }

        if not env.daily_backtest_enabled:
            state.update(
                ready=True,
                eligible_symbols=list(symbols),
                eligible_pairs=[display_symbol(symbol) for symbol in symbols],
                reason="Daily validation disabled by DAILY_BACKTEST_ENABLED=false.",
            )
            return state

        if not symbols:
            state.update(
                ready=True,
                reason="No trading pairs configured; nothing to validate.",
            )
            return state

        start = utc_day_start()
        rows = list(
            db.scalars(
                select(DailyBacktestResult)
                .where(
                    DailyBacktestResult.run_at >= start,
                    DailyBacktestResult.signature == signature,
                )
                .order_by(DailyBacktestResult.run_at.desc(), DailyBacktestResult.id.desc())
            )
        )
        if rows:
            latest_run = rows[0].run_id
            batch = [row for row in rows if row.run_id == latest_run]
            eligible = [row.symbol for row in batch if row.eligible]
            excluded = [row.symbol for row in batch if not row.eligible]
            failures = [
                f"{display_symbol(row.symbol)}: {row.error or 'excluded by quality gate'}"
                for row in batch
                if not row.eligible
            ]
            completed = as_utc(batch[0].run_at)
            if eligible:
                reason = (
                    f"{len(eligible)}/{len(batch)} pairs passed coverage and quality "
                    f"for {days} days; {len(excluded)} excluded."
                )
            else:
                reason = (
                    "Backtest completed, but no configured pair passed coverage "
                    "and quality; new entries are blocked."
                )
            state.update(
                ready=bool(eligible),
                completed_at=completed.isoformat() if completed else None,
                results=[_stored_result_to_dict(row) for row in batch],
                failures=failures,
                eligible_symbols=eligible,
                excluded_symbols=excluded,
                eligible_pairs=[display_symbol(symbol) for symbol in eligible],
                excluded_pairs=[display_symbol(symbol) for symbol in excluded],
                reason=reason,
            )
            return state

        # Compatibility/error path for a run that failed before it could write
        # per-symbol result rows.  A legacy success row is deliberately ignored:
        # it did not have the quality checks and must be rerun.
        failure = self._matching_run(db, signature, success_only=False)
        if failure is not None:
            failed_at = as_utc(failure.started_at)
            state.update(
                last_error_at=failed_at.isoformat() if failed_at else None,
                reason=(
                    "Daily validation is pending because the latest run failed: "
                    + (failure.message or "unknown error")[:400]
                ),
            )
        elif state["running"]:
            state.update(
                reason="Daily validation is running; signal evaluation and new trades are blocked.",
            )
        else:
            state.update(
                reason=(
                    f"Daily validation is required for {days} days of history "
                    "on every configured pair before signals or new trades."
                ),
            )
        return state

    def _coverage_ok(self, result: Any, requested_days: int) -> bool:
        if not result.data_start or not result.data_end:
            return False
        span_days = (result.data_end - result.data_start).total_seconds() / 86400.0
        return result.candles >= 100 and span_days >= requested_days * 0.85

    def _quality_ok(self, result: Any) -> tuple[bool, str]:
        reasons: list[str] = []
        min_trades = int(BACKTEST_DEFAULTS["min_trades"])
        if int(result.trades or 0) < min_trades:
            reasons.append(f"trades {int(result.trades or 0)} < {min_trades}")

        min_return = float(BACKTEST_DEFAULTS["min_return_pct"])
        if float(result.return_pct or 0.0) <= min_return:
            reasons.append(
                f"return {float(result.return_pct or 0.0):+.2f}% <= {min_return:.2f}%"
            )

        min_pf = float(BACKTEST_DEFAULTS["min_profit_factor"])
        if float(result.profit_factor or 0.0) < min_pf:
            reasons.append(
                f"profit factor {float(result.profit_factor or 0.0):.2f} < {min_pf:.2f}"
            )

        max_dd = float(BACKTEST_DEFAULTS["max_drawdown_pct"])
        if float(result.max_drawdown_pct or 0.0) > max_dd:
            reasons.append(
                f"drawdown {float(result.max_drawdown_pct or 0.0):.2f}% > {max_dd:.2f}%"
            )

        return (not reasons, "; ".join(reasons))

    def run_if_needed(self, force: bool = False) -> dict[str, Any]:
        env = get_settings()
        days = self._configured_days()

        with self._run_lock:
            if self._running:
                return {
                    "attempted": False,
                    "ready": False,
                    "running": True,
                    "reason": "Daily validation is already running.",
                }
            self._running = True

        started_at = datetime.now(timezone.utc)
        started = time.monotonic()
        try:
            with session_scope() as db:
                settings = get_bot_settings(db)
                state = self.status(db, settings)

            if not state["enabled"] or not state["symbols"] or (not force and state["ready"]):
                return {"attempted": False, **state}

            # A completed run is authoritative even when it produced zero
            # eligible pairs.  Re-running the same deterministic backtest every
            # five minutes would only hammer the exchange and the database.
            if not force and state.get("completed_at"):
                return {"attempted": False, **state}

            last_error = state.get("last_error_at")
            if not force and last_error:
                try:
                    failure_at = datetime.fromisoformat(last_error)
                except ValueError:
                    failure_at = started_at
                if failure_at.tzinfo is None:
                    failure_at = failure_at.replace(tzinfo=timezone.utc)
                retry_after = max(5, int(env.daily_backtest_retry_minutes or 30)) * 60
                if (started_at - failure_at).total_seconds() < retry_after:
                    return {
                        "attempted": False,
                        **state,
                        "reason": (
                            "Daily validation is waiting for the retry cooldown after "
                            f"the previous failure: {state.get('last_error_at')}"
                        ),
                    }

            with session_scope() as db:
                settings = get_bot_settings(db)
                symbols = parse_symbols(settings.symbols)
                if not symbols:
                    return {
                        "attempted": False,
                        **state,
                        "reason": "No trading pairs configured; nothing to validate.",
                    }
                signature = _settings_signature(settings, days)
                snapshot = {
                    "symbols": list(symbols),
                    "signature": signature,
                    "trend_timeframe": settings.trend_timeframe,
                    "structure_timeframe": settings.structure_timeframe,
                    "entry_timeframe": settings.entry_timeframe,
                    "risk_pct": settings.risk_pct,
                    "min_score": settings.min_score,
                    "leverage": settings.leverage,
                    "starting_balance": settings.starting_balance,
                    "fee_pct": settings.taker_fee_pct,
                    "slippage_pct": settings.slippage_pct,
                    "session_filter": bool(settings.session_filter),
                    "session_start_utc": int(settings.session_start_utc),
                    "session_end_utc": int(settings.session_end_utc),
                    "allow_alternatives": False,
                    "trend_days": days
                    + history_days(
                        settings.trend_timeframe,
                        int(STRATEGY["backtest_min_trend_index"]),
                    )
                    + 10,
                }

            market = get_market()
            results: list[SymbolBacktest] = []
            failures: list[str] = []
            for symbol in snapshot["symbols"]:
                try:
                    entry = market.fetch_history(symbol, snapshot["entry_timeframe"], days)
                    structure = market.fetch_history(
                        symbol, snapshot["structure_timeframe"], days + 10
                    )
                    trend = market.fetch_history(
                        symbol, snapshot["trend_timeframe"], snapshot["trend_days"]
                    )
                    result = run_backtest(
                        symbol,
                        entry,
                        structure,
                        trend,
                        starting_balance=snapshot["starting_balance"],
                        risk_pct=snapshot["risk_pct"],
                        leverage=snapshot["leverage"],
                        min_score=snapshot["min_score"],
                        fee_pct=snapshot["fee_pct"],
                        slippage_pct=snapshot["slippage_pct"],
                        session_filter=snapshot["session_filter"],
                        session_start_utc=snapshot["session_start_utc"],
                        session_end_utc=snapshot["session_end_utc"],
                        allow_alternatives=snapshot["allow_alternatives"],
                    )
                    warnings = list(result.warnings)
                    insufficient = any("Not enough candles" in item for item in warnings)
                    coverage_ok = not insufficient and self._coverage_ok(result, days)
                    quality_ok, quality_reason = self._quality_ok(result)
                    eligible = coverage_ok and quality_ok
                    if eligible:
                        error = ""
                    else:
                        coverage_reason = (
                            "; ".join(warnings)
                            or (
                                f"insufficient coverage: {result.days} days / "
                                f"{result.candles} candles"
                            )
                        )
                        error = "; ".join(
                            part
                            for part in (
                                "" if coverage_ok else coverage_reason,
                                quality_reason,
                            )
                            if part
                        )
                    item = SymbolBacktest(
                        symbol=symbol,
                        days=result.days,
                        candles=result.candles,
                        return_pct=result.return_pct,
                        trades=result.trades,
                        win_rate=result.win_rate,
                        profit_factor=result.profit_factor,
                        max_drawdown_pct=result.max_drawdown_pct,
                        data_start=result.data_start,
                        data_end=result.data_end,
                        ok=coverage_ok,
                        eligible=eligible,
                        error=error,
                        quality_reason=quality_reason,
                    )
                    results.append(item)
                    if not eligible:
                        failures.append(f"{display_symbol(symbol)}: {error}")
                except Exception as exc:
                    message = f"{display_symbol(symbol)}: {type(exc).__name__}: {exc}"
                    failures.append(message)
                    results.append(
                        SymbolBacktest(
                            symbol=symbol,
                            days=0,
                            candles=0,
                            return_pct=0.0,
                            trades=0,
                            win_rate=0.0,
                            profit_factor=0.0,
                            max_drawdown_pct=0.0,
                            data_start=None,
                            data_end=None,
                            ok=False,
                            eligible=False,
                            error=message,
                            quality_reason="",
                        )
                    )
                    logger.exception("Daily backtest failed for %s", symbol)

            run_id = uuid.uuid4().hex
            with session_scope() as db:
                for item in results:
                    db.add(
                        DailyBacktestResult(
                            run_id=run_id,
                            run_at=started_at,
                            signature=snapshot["signature"],
                            days=days,
                            symbol=item.symbol,
                            candles=item.candles,
                            return_pct=item.return_pct,
                            trades=item.trades,
                            win_rate=item.win_rate,
                            profit_factor=item.profit_factor,
                            max_drawdown_pct=item.max_drawdown_pct,
                            data_start=item.data_start,
                            data_end=item.data_end,
                            eligible=item.eligible,
                            error=item.error,
                        )
                    )

            eligible_symbols = [item.symbol for item in results if item.eligible]
            excluded_symbols = [item.symbol for item in results if not item.eligible]
            payload = {
                "signature": snapshot["signature"],
                "days": days,
                "symbols": [display_symbol(symbol) for symbol in snapshot["symbols"]],
                "eligible_symbols": [
                    display_symbol(symbol) for symbol in eligible_symbols
                ],
                "excluded_symbols": [
                    display_symbol(symbol) for symbol in excluded_symbols
                ],
                "results": [item.to_dict() for item in results],
                "failures": failures,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
            self._last_attempt_at = time.monotonic()
            return {
                "attempted": True,
                "ready": bool(eligible_symbols),
                "message": json.dumps(payload, separators=(",", ":")),
                "results": payload["results"],
                "failures": failures,
                "symbols": payload["symbols"],
                "eligible_symbols": eligible_symbols,
                "excluded_symbols": excluded_symbols,
                "eligible_pairs": payload["eligible_symbols"],
                "excluded_pairs": payload["excluded_symbols"],
                "started_at": started_at.isoformat(),
                "duration_seconds": time.monotonic() - started,
                "days": days,
                "signature": snapshot["signature"],
                "reason": (
                    f"Validated {len(results)}/{len(snapshot['symbols'])} pairs; "
                    f"{len(eligible_symbols)} eligible, {len(excluded_symbols)} excluded."
                    if excluded_symbols
                    else f"Validated all {len(snapshot['symbols'])} pairs."
                ),
            }
        finally:
            with self._run_lock:
                self._running = False
