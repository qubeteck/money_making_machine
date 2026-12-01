from __future__ import annotations

import json
import logging
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.brokers.base import Broker, BrokerError, Fill
from app.brokers.mexc import MexcBroker
from app.brokers.paper import PaperBroker
from app.config import get_settings
from app.db import session_scope
from app.models import BotLog, BotSetting, EquitySnapshot, ScanResult, Signal, Trade, as_utc
from app.services.analytics import (
    daily_realized_pnl,
    open_positions,
    performance,
    snapshot_for_settings,
)
from app.services.daily_backtest import DailyBacktestGate
from app.services.market import display_symbol, get_market
from app.services.notify import notifier
from app.services.risk import evaluate_trade
from app.services.settings import get_bot_settings, parse_symbols
from app.strategy import indicators
from app.strategy.adaptive import analyze_adaptive
from app.strategy.confluence import Analysis
from app.strategy.types import Candle, timeframe_seconds
from app.trading_config import ADAPTIVE, RISK_GUARDRAILS, STRATEGY

logger = logging.getLogger(__name__)


class TradingEngine:
    def __init__(self) -> None:
        self.market = get_market()
        self._scan_lock = threading.Lock()
        self._last_eval: dict[str, int] = {}
        self._last_snapshot = 0.0
        self._live_broker: MexcBroker | None = None
        self._live_broker_lock = threading.Lock()
        self._last_live_error = 0.0
        # Idempotency / partial-fill tracking.
        self._client_order_ids: dict[str, str] = {}
        self._pending_orders: dict[str, dict] = {}
        self.daily_backtest = DailyBacktestGate()
        # Daily hard-stop state and symbol-error throttling.
        self._daily_stop_date: date | None = None
        self._invalid_symbols: set[str] = set()
        self._invalid_symbol_signature: tuple[str, ...] = ()
        self._symbol_error_log: dict[str, float] = {}

    # ------------------------------------------------------------------
    # Startup reconciliation.
    # Compare locally-tracked open trades with the exchange's view of
    # positions.  Any discrepancy pauses the engine until the operator
    # resolves it; the bot never guesses which side is correct.
    # ------------------------------------------------------------------
    def reconcile_on_startup(self) -> None:
        """Reconcile local Trade rows with exchange positions on startup."""
        with session_scope() as db:
            settings = get_bot_settings(db)
            if settings.paper_mode:
                logger.info("Startup reconciliation skipped: paper mode")
                return

            local_trades = open_positions(db)
            try:
                broker = self._live_broker_instance()
                exchange_positions = broker.fetch_positions()
            except Exception as exc:
                logger.warning("Startup reconciliation skipped: %s", exc)
                return
            if exchange_positions is None:
                logger.info("Broker does not expose position reconciliation")
                return

            local: dict[tuple[str, str], float] = {}
            for trade in local_trades:
                key = (trade.symbol, trade.side)
                local[key] = local.get(key, 0.0) + float(trade.qty or 0.0)

            remote: dict[tuple[str, str], float] = {}
            for position in exchange_positions:
                symbol = str(position.get("symbol") or "")
                side = str(position.get("side") or "")
                qty = float(position.get("qty") or 0.0)
                if not symbol or side not in {"long", "short"} or qty <= 0:
                    continue
                key = (symbol, side)
                remote[key] = remote.get(key, 0.0) + qty

            mismatches: list[str] = []
            for key in sorted(set(local) | set(remote)):
                local_qty = local.get(key, 0.0)
                remote_qty = remote.get(key, 0.0)
                tolerance = max(1e-9, 0.01 * max(local_qty, remote_qty))
                if abs(local_qty - remote_qty) > tolerance:
                    mismatches.append(
                        f"{display_symbol(key[0])} {key[1]}: local {local_qty:g} vs exchange {remote_qty:g}"
                    )

            if mismatches:
                settings.paused = True
                message = (
                    "Startup reconciliation failed; engine paused. "
                    + " | ".join(mismatches[:5])
                )
                self._log(db, "ERROR", message, {"mismatches": mismatches})
                notifier.send(
                    "⚠️ STARTUP RECONCILIATION FAILED\n"
                    + "\n".join(mismatches[:5])
                    + "\nNew entries are paused. Review the exchange and local journal."
                )
            else:
                self._log(
                    db,
                    "INFO",
                    f"Startup reconciliation OK: {len(local_trades)} local position(s) match the exchange",
                )

    # ------------------------------------------------------------------ helpers
    def _log(self, db: Session, level: str, message: str, context: dict | None = None) -> None:
        db.add(BotLog(level=level, message=message, context=json.dumps(context or {})))
        getattr(logger, level.lower(), logger.info)(message)

    def _live_broker_instance(self) -> MexcBroker:
        with self._live_broker_lock:
            if self._live_broker is None:
                self._live_broker = MexcBroker()
            return self._live_broker

    def _broker_for(
        self, settings: BotSetting, mode: str | None = None, *, allow_live_close: bool = False
    ) -> Broker:
        live = (mode == "live") if mode else (not settings.paper_mode)
        if live:
            # Closing a live position must remain possible even if the operator
            # later disables the master live switch.
            if not allow_live_close and not get_settings().live_trading_allowed:
                raise BrokerError("LIVE_TRADING_ALLOWED is false in .env")
            return self._live_broker_instance()
        return PaperBroker(settings.taker_fee_pct, settings.slippage_pct)

    # ------------------------------------------------------------------- scan
    def refresh_settings(self) -> None:
        """Drop cached evaluation timestamps so edited settings apply next scan."""
        self._last_eval.clear()

    def scan_once(self, force: bool = False) -> dict:
        if not self._scan_lock.acquire(blocking=False):
            return {"skipped": True, "reason": "scan already running"}
        try:
            return self._scan_locked(force=force)
        finally:
            self._scan_lock.release()

    def _scan_locked(self, force: bool = False) -> dict:
        started = time.monotonic()
        opened = closed = evaluated = 0
        errors: list[str] = []
        prices: dict[str, float] = {}
        gate: dict[str, Any] = {}
        gate_ready = False
        eligible_set: set[str] | None = None
        daily_stop = False
        today = datetime.now(timezone.utc).date()

        with session_scope() as db:
            settings = get_bot_settings(db)
            symbols = parse_symbols(settings.symbols)
            if not symbols:
                return {"skipped": True, "reason": "no symbols configured"}

            # Forget cached symbol failures when the configured universe changes.
            signature = tuple(symbols)
            if signature != self._invalid_symbol_signature:
                self._invalid_symbol_signature = signature
                self._invalid_symbols.clear()
                self._symbol_error_log.clear()

            # The gate is per-pair now.  Ready means at least one pair passed
            # both coverage and quality; excluded pairs are still managed but
            # cannot open new positions.
            gate = self.daily_backtest_gate_status(db, settings)
            gate_ready = bool(gate.get("ready"))
            eligible_raw = gate.get("eligible_symbols")
            eligible_set = set(eligible_raw) if eligible_raw is not None else None

            if not settings.paper_mode:
                try:
                    live_equity = self._broker_for(settings, allow_live_close=True).equity()
                    if live_equity is None or live_equity <= 0:
                        raise BrokerError("exchange returned an empty equity balance")
                    settings.live_equity = live_equity
                except Exception as exc:
                    # Throttle this: a broken key should not fill the journal.
                    now_mono = time.monotonic()
                    if now_mono - self._last_live_error > 300:
                        self._last_live_error = now_mono
                        self._log(db, "ERROR", f"Live equity refresh failed: {exc}")

            stored_stop_date = (settings.daily_stop_date or "").strip()
            if stored_stop_date == today.isoformat():
                self._daily_stop_date = today
            else:
                self._daily_stop_date = None
                if stored_stop_date:
                    settings.daily_stop_date = None

            # Pass 1: load fresh data and manage every open position.  Entry
            # evaluation is deliberately deferred until after the portfolio
            # daily-loss check, otherwise a scan could open a new position
            # while the account is already past its daily stop.
            symbol_data: dict[str, tuple[list[Candle], Candle, float]] = {}
            for symbol in symbols:
                if symbol in self._invalid_symbols:
                    continue
                try:
                    entry_candles = self.market.fetch_ohlcv(
                        symbol,
                        settings.entry_timeframe,
                        limit=int(STRATEGY["live_entry_candles"]),
                    )
                    latest_candle = entry_candles[-1]
                    price = self._safe_price(symbol, latest_candle.close)
                    prices[symbol] = price
                    atr_value = self._entry_atr(entry_candles)
                    closed += self._manage_symbol_positions(
                        db, settings, symbol, price, latest_candle, atr_value
                    )
                    symbol_data[symbol] = (entry_candles, latest_candle, atr_value)
                except Exception as exc:
                    self._record_symbol_error(db, symbol, exc, errors)

            # Include open positions whose symbols could not be refreshed so
            # the daily-loss calculation is not silently understated.
            for trade in open_positions(db):
                if trade.symbol not in prices:
                    prices[trade.symbol] = self._safe_price(trade.symbol, trade.entry)

            snapshot = snapshot_for_settings(db, settings, prices)
            equity = max(snapshot.equity, 0.0)
            daily_limit = equity * settings.max_daily_loss_pct / 100.0
            realized_today = daily_realized_pnl(db)
            if (
                daily_limit > 0
                and self._daily_stop_date != today
                and realized_today + snapshot.open_pnl <= -daily_limit
            ):
                self._daily_stop_date = today
                settings.daily_stop_date = today.isoformat()
                self._log(
                    db,
                    "ERROR",
                    f"Daily loss stop hit: realized {realized_today:.2f}, "
                    f"open {snapshot.open_pnl:+.2f}, limit {-daily_limit:.2f} USDT",
                )
                notifier.send(
                    f"DAILY LOSS STOP — {today.isoformat()} UTC\n"
                    f"Realized: {realized_today:+.2f} USDT\n"
                    f"Open PnL: {snapshot.open_pnl:+.2f} USDT\n"
                    "Flattening all open positions; no new entries until the next UTC day."
                )

            daily_stop = self._daily_stop_date == today
            if daily_stop:
                # Flatten now, and retry on the next scan if an exchange close
                # failed.  New entries remain blocked either way.
                closed += self._flatten_all(db, settings, prices, "daily-loss-stop")

            # Pass 2: evaluate new entries only for eligible pairs and only
            # after the daily stop and portfolio state have been refreshed.
            if gate_ready and not daily_stop:
                for symbol in symbols:
                    if symbol in self._invalid_symbols:
                        continue
                    if eligible_set is not None and symbol not in eligible_set:
                        continue
                    data = symbol_data.get(symbol)
                    if data is None:
                        continue
                    entry_candles, latest_candle, _atr_value = data
                    is_new = force or self._last_eval.get(symbol) != latest_candle.ts
                    if not is_new:
                        continue

                    try:
                        trend_candles = self.market.fetch_ohlcv(
                            symbol,
                            settings.trend_timeframe,
                            limit=int(STRATEGY["live_trend_candles"]),
                        )
                        structure_candles = self.market.fetch_ohlcv(
                            symbol,
                            settings.structure_timeframe,
                            limit=int(STRATEGY["live_structure_candles"]),
                        )
                        analysis, diagnostics = analyze_adaptive(
                            symbol=symbol,
                            candles_by_tf={
                                settings.trend_timeframe: trend_candles,
                                settings.structure_timeframe: structure_candles,
                                settings.entry_timeframe: entry_candles,
                            },
                            trend_tf=settings.trend_timeframe,
                            structure_tf=settings.structure_timeframe,
                            entry_tf=settings.entry_timeframe,
                            min_score=settings.min_score,
                            session_filter=settings.session_filter,
                            session_start_utc=settings.session_start_utc,
                            session_end_utc=settings.session_end_utc,
                            allow_alternatives=bool(
                                settings.paper_mode and ADAPTIVE["allow_alt_in_paper"]
                            ),
                        )
                        self._last_eval[symbol] = latest_candle.ts
                        evaluated += 1

                        db.add(
                            ScanResult(
                                symbol=symbol,
                                price=diagnostics.price or prices.get(symbol, 0.0),
                                htf_trend=diagnostics.htf_trend,
                                structure=diagnostics.structure,
                                score=diagnostics.score,
                                status=diagnostics.status,
                                reason=diagnostics.reason[:400],
                                strategy=diagnostics.strategy,
                                regime=diagnostics.regime,
                                confidence=diagnostics.confidence,
                            )
                        )

                        if analysis is not None and analysis.qualified:
                            result = self._handle_signal(db, settings, analysis, prices)
                            if result == "opened":
                                opened += 1
                            elif result == "closed":
                                closed += 1
                    except Exception as exc:
                        self._record_symbol_error(db, symbol, exc, errors)

            settings.last_scan_at = datetime.now(timezone.utc)
            self._snapshot_equity(db, settings, prices, force=force)

            elapsed = time.monotonic() - started
            if errors:
                self._log(
                    db,
                    "WARNING",
                    f"Scan finished with {len(errors)} error(s) in {elapsed:.1f}s",
                    {"errors": errors[:5]},
                )

        if not gate_ready:
            reason = f"Daily validation gate: {gate.get('reason')}"
        elif daily_stop:
            reason = (
                f"Daily loss stop is active for {today.isoformat()} UTC; "
                "new entries are paused until the next UTC day."
            )
        else:
            reason = None
        return {
            "skipped": not gate_ready or daily_stop,
            "reason": reason,
            "daily_stop": daily_stop,
            "evaluated": evaluated,
            "opened": opened,
            "closed": closed,
            "errors": errors,
            "seconds": round(elapsed, 2),
            "backtest_gate": gate,
        }

    def _safe_price(self, symbol: str, fallback: float) -> float:
        try:
            price = self.market.fetch_price(symbol)
            return price if price > 0 else fallback
        except Exception:
            return fallback

    @staticmethod
    def _entry_atr(candles: list[Candle]) -> float:
        if len(candles) < 2:
            return 0.0
        highs = [c.high for c in candles]
        lows = [c.low for c in candles]
        closes = [c.close for c in candles]
        series = indicators.atr(highs, lows, closes, int(STRATEGY["atr_period"]))
        return series[-1] or 0.0

    def _record_symbol_error(
        self, db: Session, symbol: str, exc: Exception, errors: list[str]
    ) -> None:
        """Record a symbol failure once per five minutes and quarantine bad contracts."""
        message = f"{display_symbol(symbol)} scan error: {exc}"
        lowered = str(exc).lower()
        invalid_tokens = (
            "not found",
            "does not exist",
            "invalid symbol",
            "invalid contract",
            "contract not",
            "not a mexc",
            "unsupported symbol",
        )
        invalid = any(token in lowered for token in invalid_tokens)
        if invalid:
            self._invalid_symbols.add(symbol)
        now = time.monotonic()
        if now - self._symbol_error_log.get(symbol, 0.0) >= 300:
            self._symbol_error_log[symbol] = now
            errors.append(message)
            self._log(
                db,
                "WARNING",
                message,
                {"symbol": symbol, "quarantined": invalid},
            )
        logger.warning(message)

    @staticmethod
    def _time_stop_hit(trade: Trade, settings: BotSetting) -> bool:
        opened = as_utc(trade.opened_at)
        if opened is None:
            return False
        try:
            hold_seconds = int(STRATEGY["max_hold_bars"]) * timeframe_seconds(
                settings.entry_timeframe
            )
        except (KeyError, TypeError, ValueError):
            return False
        return (datetime.now(timezone.utc) - opened).total_seconds() >= hold_seconds

    def _flatten_all(
        self,
        db: Session,
        settings: BotSetting,
        prices: dict[str, float],
        reason: str,
    ) -> int:
        closed = 0
        for trade in list(open_positions(db)):
            try:
                price = prices.get(trade.symbol) or self._safe_price(
                    trade.symbol, trade.entry
                )
                self._close_trade(db, settings, trade, price, reason)
                closed += 1
            except Exception as exc:
                self._log(
                    db,
                    "ERROR",
                    f"Failed to flatten {display_symbol(trade.symbol)} "
                    f"#{trade.id} ({reason}): {exc}",
                    {"trade_id": trade.id},
                )
        return closed

    # -------------------------------------------------------------- management
    def _apply_trailing_stop(self, trade: Trade, price: float, atr_value: float) -> bool:
        """Trail the stop after the trade has earned at least one R.

        The exchange-side stop remains at its original price as a disaster
        backup; this bot-side stop is what the engine enforces on every scan.
        That is intentional: modifying exchange orders on every candle is
        rate-limit heavy and error-prone, while the original stop still
        protects the account if the process dies.
        """
        if not ADAPTIVE["trailing_stop_enabled"] or atr_value <= 0:
            return False
        initial_stop = float(trade.initial_stop or 0.0)
        if initial_stop <= 0:
            initial_stop = float(trade.stop or 0.0)
            trade.initial_stop = initial_stop
        risk = abs(float(trade.entry) - initial_stop)
        if risk <= 0:
            return False

        direction = 1 if trade.side == "long" else -1
        favorable = (price - float(trade.entry)) * direction
        if favorable < float(ADAPTIVE["trailing_trigger_r"]) * risk:
            return False

        candidate = price - direction * float(ADAPTIVE["trailing_atr_mult"]) * atr_value
        current = float(trade.stop)
        minimum_move = 0.1 * atr_value
        if direction == 1 and candidate > current + minimum_move:
            trade.stop = candidate
            return True
        if direction == -1 and candidate < current - minimum_move:
            trade.stop = candidate
            return True
        return False

    def _manage_symbol_positions(
        self,
        db: Session,
        settings: BotSetting,
        symbol: str,
        price: float,
        candle: Candle,
        atr_value: float = 0.0,
    ) -> int:
        trades = [t for t in open_positions(db) if t.symbol == symbol]
        closed_count = 0
        for trade in trades:
            # The latest closed candle may have started before this trade was
            # opened. Never use its high/low against the position; only the
            # live price is valid until a candle that started after entry has
            # closed. One second of tolerance covers entry at the candle open.
            opened_at = as_utc(trade.opened_at)
            opened_ts = opened_at.timestamp() if opened_at else 0.0
            candle_after_entry = candle.ts + 1.0 >= opened_ts
            candle_low = candle.low if candle_after_entry else price
            candle_high = candle.high if candle_after_entry else price

            trailed = self._apply_trailing_stop(trade, price, atr_value)
            if trailed:
                self._log(
                    db,
                    "INFO",
                    f"Trailing stop moved for {display_symbol(symbol)} {trade.side} "
                    f"#{trade.id} to {trade.stop:.6g}",
                    {"trade_id": trade.id, "stop": trade.stop},
                )

            initial_stop = float(trade.initial_stop or trade.stop)
            exit_price: float | None = None
            reason = ""
            if trade.side == "long":
                if price <= trade.stop or candle_low <= trade.stop:
                    exit_price = min(price, trade.stop) if price <= trade.stop else trade.stop
                    reason = "trailing-stop" if trade.stop > initial_stop else "stop-loss"
                elif price >= trade.take_profit or candle_high >= trade.take_profit:
                    exit_price = trade.take_profit if price < trade.take_profit else price
                    reason = "take-profit"
            else:
                if price >= trade.stop or candle_high >= trade.stop:
                    exit_price = max(price, trade.stop) if price >= trade.stop else trade.stop
                    reason = "trailing-stop" if trade.stop < initial_stop else "stop-loss"
                elif price <= trade.take_profit or candle_low <= trade.take_profit:
                    exit_price = trade.take_profit if price > trade.take_profit else price
                    reason = "take-profit"

            if exit_price is None and self._time_stop_hit(trade, settings):
                # Match the backtest's max-hold rule.  Stale positions are
                # closed at market instead of tying up margin indefinitely.
                exit_price = price
                reason = "time-stop"

            if exit_price is None:
                continue
            try:
                self._close_trade(db, settings, trade, exit_price, reason)
                closed_count += 1
            except Exception as exc:
                self._log(
                    db,
                    "ERROR",
                    f"Failed to close {display_symbol(symbol)} {trade.side}: {exc}",
                    {"trade_id": trade.id},
                )
        return closed_count

    def _close_trade(
        self, db: Session, settings: BotSetting, trade: Trade, price: float, reason: str
    ) -> Trade:
        broker = self._broker_for(settings, mode=trade.mode, allow_live_close=True)
        try:
            fill = broker.close_position(
                trade.symbol, trade.side, trade.qty, price, trade.external_id, trade.leverage
            )
        except Exception as exc:
            # The exchange may already be flat (manual close, liquidation, or a
            # previous request that timed out).  Reconcile instead of leaving a
            # phantom open row that the bot would try to manage forever.
            remaining: float | None = None
            try:
                remaining = broker.position_size(trade.symbol)
            except Exception as size_exc:
                logger.warning(
                    "Could not verify %s position size after close failure: %s",
                    trade.symbol,
                    size_exc,
                )
            if remaining is not None and abs(remaining) <= max(
                1e-9, abs(float(trade.qty)) * 1e-6
            ):
                try:
                    broker.cancel_protective_orders(trade.symbol)
                except Exception:
                    logger.warning(
                        "Could not cancel protective orders for flat %s",
                        trade.symbol,
                    )
                fill = Fill(
                    price=price,
                    qty=trade.qty,
                    fee=0.0,
                    external_id=trade.external_id,
                )
                self._log(
                    db,
                    "WARNING",
                    f"Exchange position {display_symbol(trade.symbol)} was already "
                    f"flat; reconciled trade #{trade.id} without a new fill.",
                    {"trade_id": trade.id, "close_error": str(exc)[:200]},
                )
            else:
                raise
        direction = 1 if trade.side == "long" else -1
        closed_qty = fill.qty if fill.qty > 0 else trade.qty
        gross = (fill.price - trade.entry) * closed_qty * direction
        fees = trade.fees + fill.fee
        pnl = gross - fees
        initial_stop = float(trade.initial_stop or trade.stop)
        initial_risk = abs(trade.entry - initial_stop) * trade.qty
        r_multiple = pnl / initial_risk if initial_risk > 0 else 0.0

        trade.exit_price = fill.price
        trade.pnl = pnl
        trade.fees = fees
        trade.r_multiple = r_multiple
        trade.status = "closed"
        trade.closed_at = datetime.now(timezone.utc)
        trade.exit_reason = reason
        self._log(
            db,
            "INFO",
            f"Closed {display_symbol(trade.symbol)} {trade.side} #{trade.id} at {fill.price:.6g} ({reason})",
            {"pnl": round(pnl, 4), "r": round(r_multiple, 2)},
        )
        sign = "+" if pnl >= 0 else ""
        notifier.send(
            f"CLOSED {trade.side.upper()} {display_symbol(trade.symbol)}\n"
            f"Exit: {fill.price:.6g}  ({reason})\n"
            f"PnL: {sign}{pnl:.2f} USDT  ({sign}{r_multiple:.2f}R)\n"
            f"Mode: {trade.mode}"
        )
        return trade

    # ----------------------------------------------------------------- signals
    def _handle_signal(
        self, db: Session, settings: BotSetting, analysis: Analysis, prices: dict[str, float]
    ) -> str:
        candle_dt = datetime.fromtimestamp(analysis.candle_ts, tz=timezone.utc)
        existing = db.scalar(
            select(Signal.id).where(
                Signal.symbol == analysis.symbol,
                Signal.side == analysis.side,
                Signal.candle_ts == candle_dt,
            )
        )
        if existing:
            return "duplicate"

        signal = Signal(
            candle_ts=candle_dt,
            symbol=analysis.symbol,
            side=analysis.side,
            score=analysis.score,
            entry=analysis.entry,
            stop=analysis.stop,
            take_profit=analysis.take_profit,
            rr=analysis.rr,
            trend_timeframe=settings.trend_timeframe,
            structure_timeframe=settings.structure_timeframe,
            entry_timeframe=settings.entry_timeframe,
            htf_trend=analysis.htf_trend,
            strategy=analysis.strategy,
            regime=analysis.regime,
            regime_confidence=analysis.regime_confidence,
            confidence=analysis.signal_confidence,
            rejection_reasons="\n".join(analysis.rejection_reasons),
            indicators=json.dumps(analysis.indicators),
            reasons="\n".join(analysis.reasons),
            components=json.dumps(analysis.components),
            status="new",
        )
        db.add(signal)
        db.flush()

        spread_pct: float | None = None
        quote_volume: float | None = None
        try:
            metrics = self.market.fetch_ticker_metrics(analysis.symbol)
            if metrics:
                spread_pct = metrics.get("spread_pct")
                quote_volume = metrics.get("quote_volume")
        except Exception as exc:
            logger.debug("Ticker metrics unavailable for %s: %s", analysis.symbol, exc)

        decision = evaluate_trade(
            db,
            settings,
            analysis,
            prices,
            spread_pct=spread_pct,
            quote_volume=quote_volume,
        )
        if not decision.allowed:
            signal.status = "rejected"
            signal.reject_reason = decision.reason[:300]
            self._log(
                db,
                "INFO",
                f"Signal rejected {display_symbol(analysis.symbol)} {analysis.side}: {decision.reason}",
            )
            notifier.send(
                f"SIGNAL SKIPPED — {analysis.side.upper()} {display_symbol(analysis.symbol)}\n"
                f"Score {analysis.score:.0f}/100 · confidence {analysis.signal_confidence:.0f}%\n"
                f"Reason: {decision.reason}"
            )
            return "rejected"

        if not settings.paper_mode and not get_settings().live_trading_allowed:
            signal.status = "rejected"
            signal.reject_reason = "Live trading is disabled by env"
            return "rejected"

        try:
            broker = self._broker_for(settings)
            fill = broker.open_position(
                analysis,
                decision.qty,
                settings.leverage,
                reference_price=prices.get(analysis.symbol),
            )
        except Exception as exc:
            signal.status = "error"
            signal.reject_reason = str(exc)[:300]
            self._log(db, "ERROR", f"Order failed for {analysis.symbol}: {exc}", {"signal_id": signal.id})
            notifier.send(f"ORDER FAILED — {analysis.side.upper()} {display_symbol(analysis.symbol)}\n{exc}")
            return "error"

        trade = Trade(
            signal_id=signal.id,
            symbol=analysis.symbol,
            side=analysis.side,
            qty=fill.qty,
            entry=fill.price,
            stop=analysis.stop,
            initial_stop=analysis.stop,
            take_profit=analysis.take_profit,
            fees=fill.fee,
            status="open",
            mode="paper" if settings.paper_mode else "live",
            leverage=settings.leverage,
            external_id=fill.external_id,
            notes=analysis.zone_label,
        )
        db.add(trade)
        db.flush()
        signal.status = "executed"

        self._log(
            db,
            "INFO",
            f"Opened {analysis.side} {display_symbol(analysis.symbol)} #{trade.id} qty {fill.qty} @ {fill.price:.6g}",
            {"score": analysis.score, "risk": decision.risk_amount, "mode": trade.mode},
        )
        notifier.send(
            f"TRADE OPENED — {analysis.side.upper()} {display_symbol(analysis.symbol)}\n"
            f"Strategy: {analysis.strategy} · {analysis.regime} "
            f"({analysis.signal_confidence:.0f}% confidence)\n"
            f"Score: {analysis.score:.0f}/100\n"
            f"Entry: {fill.price:.6g}\n"
            f"Stop: {analysis.stop:.6g}  ({analysis.risk_pct:.2f}%)\n"
            f"Target: {analysis.take_profit:.6g}  ({analysis.rr:.1f}R)\n"
            f"Qty: {fill.qty}  Risk: {decision.risk_amount:.2f} USDT\n"
            f"Mode: {trade.mode}  Leverage: {settings.leverage}x\n"
            f"{' | '.join(analysis.reasons[:3])}"
        )
        return "opened"

    # --------------------------------------------------------------- snapshots
    def _snapshot_equity(
        self, db: Session, settings: BotSetting, prices: dict[str, float], force: bool = False
    ) -> None:
        now = time.monotonic()
        if not force and now - self._last_snapshot < 300:
            return
        for trade in open_positions(db):
            if trade.symbol not in prices:
                prices[trade.symbol] = self._safe_price(trade.symbol, trade.entry)
        snapshot = snapshot_for_settings(db, settings, prices)
        db.add(
            EquitySnapshot(
                equity=snapshot.equity,
                balance=snapshot.balance,
                open_pnl=snapshot.open_pnl,
            )
        )
        self._last_snapshot = now

    # ------------------------------------------------------------------ actions
    def close_trade_by_id(self, trade_id: int, reason: str = "manual-close") -> bool:
        with session_scope() as db:
            trade = db.get(Trade, trade_id)
            if trade is None or trade.status != "open":
                return False
            settings = get_bot_settings(db)
            price = self._safe_price(trade.symbol, trade.entry)
            self._close_trade(db, settings, trade, price, reason)
            return True

    def close_all_positions(self, reason: str = "manual") -> int:
        closed = 0
        with session_scope() as db:
            settings = get_bot_settings(db)
            for trade in open_positions(db):
                try:
                    price = self._safe_price(trade.symbol, trade.entry)
                    self._close_trade(db, settings, trade, price, reason)
                    closed += 1
                except Exception as exc:
                    self._log(db, "ERROR", f"Kill switch failed for trade #{trade.id}: {exc}")
        return closed

    def kill_switch(self) -> int:
        with session_scope() as db:
            settings = get_bot_settings(db)
            settings.paused = True
        closed = self.close_all_positions("kill-switch")
        with session_scope() as db:
            remaining = len(open_positions(db))
        if remaining:
            notifier.send(
                f"KILL SWITCH ENGAGED — {closed} closed, {remaining} STILL OPEN.\n"
                "New entries are paused. Close the remaining position(s) manually on MEXC NOW."
            )
        else:
            notifier.send(
                f"KILL SWITCH ENGAGED — {closed} position(s) closed.\n"
                "New entries are paused. Use /resume when ready."
            )
        return closed

    def set_paused(self, paused: bool) -> None:
        with session_scope() as db:
            get_bot_settings(db).paused = paused
        notifier.send("Bot paused. Existing positions are still managed." if paused else "Bot resumed. Scanning for setups.")

    def daily_backtest_gate_status(self, db: Session | None = None, settings: BotSetting | None = None) -> dict[str, Any]:
        if db is not None:
            return self.daily_backtest.status(db, settings)
        with session_scope() as scoped:
            return self.daily_backtest.status(scoped, settings)

    def run_daily_backtests(self) -> dict[str, Any]:
        return self.daily_backtest.run_if_needed()

    def status_text(self) -> str:
        with session_scope() as db:
            settings = get_bot_settings(db)
            positions = open_positions(db)
            prices = {t.symbol: self._safe_price(t.symbol, t.entry) for t in positions}
            snapshot = snapshot_for_settings(db, settings, prices)
            today = daily_realized_pnl(db)
            effective_max = min(
                int(settings.max_open_positions),
                int(RISK_GUARDRAILS["max_open_positions_hard_cap"]),
            )
            lines = [
                f"{'PAUSED' if settings.paused else 'RUNNING'} | {'PAPER' if settings.paper_mode else 'LIVE'}",
                f"Equity: {snapshot.equity:.2f} USDT",
                f"Open PnL: {snapshot.open_pnl:+.2f} USDT",
                f"Today realized: {today:+.2f} USDT",
                f"Open positions: {len(positions)}/{effective_max}",
                f"Risk/trade: {settings.risk_pct:.2f}% | Leverage: {settings.leverage}x",
                f"Last scan: {settings.last_scan_at.strftime('%H:%M:%S UTC') if settings.last_scan_at else 'never'}",
            ]
            gate = self.daily_backtest_gate_status(db, settings)
            gate_label = (
                "READY"
                if gate.get("ready")
                else ("RUNNING" if gate.get("running") else "PENDING")
            )
            eligible_count = len(gate.get("eligible_symbols") or [])
            lines.append(
                f"Daily validation: {gate_label} | {gate.get('days', 90)}d, "
                f"{eligible_count}/{len(gate.get('symbols', []))} pairs eligible"
            )
            if gate.get("excluded_pairs"):
                lines.append(
                    "Excluded: " + ", ".join(str(item) for item in gate["excluded_pairs"][:8])
                )
            if not gate.get("ready"):
                lines.append(f"Gate: {gate.get('reason', 'pending')}")
            today_iso = datetime.now(timezone.utc).date().isoformat()
            if (settings.daily_stop_date or "").strip() == today_iso:
                lines.append("Daily loss stop: ACTIVE — no new entries until next UTC day")
            if positions:
                lines.append("")
                for trade in positions:
                    price = prices.get(trade.symbol, trade.entry)
                    direction = 1 if trade.side == "long" else -1
                    upnl = (price - trade.entry) * trade.qty * direction
                    lines.append(
                        f"• {trade.side.upper()} {display_symbol(trade.symbol)} {upnl:+.2f} USDT @ {trade.entry:.6g}"
                    )
            return "\n".join(lines)

    def positions_text(self) -> str:
        with session_scope() as db:
            positions = open_positions(db)
            if not positions:
                return "No open positions."
            lines = []
            for trade in positions:
                price = self._safe_price(trade.symbol, trade.entry)
                direction = 1 if trade.side == "long" else -1
                upnl = (price - trade.entry) * trade.qty * direction
                lines.append(
                    f"{trade.side.upper()} {display_symbol(trade.symbol)} #{trade.id}\n"
                    f"  Entry {trade.entry:.6g} | Now {price:.6g}\n"
                    f"  SL {trade.stop:.6g} | TP {trade.take_profit:.6g}\n"
                    f"  Qty {trade.qty} | uPnL {upnl:+.2f} USDT | {trade.mode}"
                )
            return "\n\n".join(lines)

    def report_text(self, days: int = 1) -> str:
        with session_scope() as db:
            settings = get_bot_settings(db)
            since = datetime.now(timezone.utc) - timedelta(days=days)
            stats = performance(db, settings.starting_balance, since=since)
            snapshot = snapshot_for_settings(db, settings, {})
            return (
                f"PERFORMANCE ({days}d)\n"
                f"Trades: {stats.trades} | Wins {stats.wins} | Losses {stats.losses}\n"
                f"Win rate: {stats.win_rate:.1f}%\n"
                f"Net PnL: {stats.net_pnl:+.2f} USDT\n"
                f"Profit factor: {stats.profit_factor:.2f}\n"
                f"Avg R: {stats.avg_r:+.2f}\n"
                f"Max drawdown: {stats.max_drawdown_pct:.1f}%\n"
                f"Balance: {snapshot.balance:.2f} USDT"
            )

    def send_daily_report(self) -> None:
        notifier.send(self.report_text(1))


_engine: TradingEngine | None = None
_engine_lock = threading.Lock()


def get_engine() -> TradingEngine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = TradingEngine()
        return _engine
