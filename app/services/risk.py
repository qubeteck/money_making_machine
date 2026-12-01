from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import BotSetting, Trade, as_utc
from app.services.analytics import (
    daily_realized_pnl,
    day_start,
    open_positions,
    snapshot_for_settings,
)
from app.strategy.confluence import Analysis
from app.trading_config import RISK_GUARDRAILS


@dataclass(slots=True)
class RiskDecision:
    allowed: bool
    reason: str
    qty: float = 0.0
    risk_amount: float = 0.0
    notional: float = 0.0
    equity: float = 0.0
    risk_multiplier: float = 1.0


def _base_symbol(symbol: str) -> str:
    return (symbol or "").split("/", 1)[0].split(":", 1)[0].upper()


def _correlation_group(symbol: str) -> str:
    base = _base_symbol(symbol)
    groups = RISK_GUARDRAILS.get("correlation_groups") or {}
    for name, members in groups.items():
        if base in {str(member).upper() for member in members}:
            return str(name)
    # Unknown symbols are treated as their own group rather than silently
    # sharing a broad "other" bucket.
    return base or "unknown"


def _recent_loss_streak(db: Session) -> int:
    recent = list(
        db.scalars(
            select(Trade)
            .where(Trade.status == "closed")
            .order_by(Trade.closed_at.desc())
            .limit(RISK_GUARDRAILS["loss_streak_lookback"])
        )
    )
    streak = 0
    for trade in recent:
        if trade.pnl < 0:
            streak += 1
        else:
            break
    return streak


def evaluate_trade(
    db: Session,
    settings: BotSetting,
    analysis: Analysis,
    prices: dict[str, float],
    *,
    spread_pct: float | None = None,
    quote_volume: float | None = None,
) -> RiskDecision:
    if settings.paused:
        return RiskDecision(False, "Bot is paused")

    if getattr(settings, "daily_stop_date", None) == day_start().date().isoformat():
        return RiskDecision(False, "Daily loss stop is active for today")

    if getattr(analysis, "regime", "") == "uncertain":
        return RiskDecision(False, "Market regime is uncertain; refusing to trade")

    if not analysis.qualified:
        return RiskDecision(
            False,
            f"Signal is below threshold (score {analysis.score:.0f}, "
            f"confidence {getattr(analysis, 'signal_confidence', 0.0):.0f})",
        )

    if spread_pct is not None and spread_pct > float(RISK_GUARDRAILS["max_spread_pct"]):
        return RiskDecision(
            False,
            f"Spread {spread_pct:.3f}% exceeds the "
            f"{float(RISK_GUARDRAILS['max_spread_pct']):.3f}% limit",
        )

    if (
        quote_volume is not None
        and quote_volume < float(RISK_GUARDRAILS["min_quote_volume_usdt"])
    ):
        return RiskDecision(
            False,
            f"24h quote volume {quote_volume:,.0f} USDT is below the "
            f"{float(RISK_GUARDRAILS['min_quote_volume_usdt']):,.0f} USDT liquidity floor",
        )

    positions = open_positions(db)
    if any(t.symbol == analysis.symbol for t in positions):
        return RiskDecision(False, f"Already have an open {analysis.symbol} position")

    max_positions = min(
        int(settings.max_open_positions),
        int(RISK_GUARDRAILS["max_open_positions_hard_cap"]),
    )
    if len(positions) >= max_positions:
        return RiskDecision(
            False, f"Max open positions ({max_positions}) reached"
        )

    same_direction = sum(1 for trade in positions if trade.side == analysis.side)
    max_same_direction = int(RISK_GUARDRAILS["max_same_direction_positions"])
    if same_direction >= max_same_direction:
        return RiskDecision(
            False,
            f"Same-direction position cap reached ({max_same_direction} {analysis.side} trades)",
        )

    group = _correlation_group(analysis.symbol)
    group_count = sum(
        1 for trade in positions if _correlation_group(trade.symbol) == group
    )
    max_per_group = int(RISK_GUARDRAILS["max_positions_per_group"])
    if group_count >= max_per_group:
        return RiskDecision(
            False,
            f"Correlation group '{group}' already has {group_count} open positions "
            f"(max {max_per_group})",
        )

    today_count = (
        db.scalar(
            select(func.count(Trade.id)).where(Trade.opened_at >= day_start())
        )
        or 0
    )
    if today_count >= int(RISK_GUARDRAILS["max_daily_trades"]):
        return RiskDecision(
            False,
            f"Daily trade cap reached ({int(RISK_GUARDRAILS['max_daily_trades'])} orders)",
        )

    if not settings.paper_mode and (settings.live_equity is None or settings.live_equity <= 0):
        return RiskDecision(False, "Live equity is unavailable; refusing to size a live trade")

    snapshot = snapshot_for_settings(db, settings, prices)
    equity = max(snapshot.equity, 0.0)
    if equity <= 0:
        return RiskDecision(False, "Account equity is zero")

    today_pnl = daily_realized_pnl(db)
    daily_limit = equity * settings.max_daily_loss_pct / 100.0
    # Include open PnL.  Checking realized PnL alone is what allowed the
    # 29-November book to lose more than the configured daily limit while the
    # losing positions were still open.
    if today_pnl + snapshot.open_pnl <= -daily_limit:
        return RiskDecision(
            False,
            f"Daily loss limit hit (realized {today_pnl:.2f}, "
            f"open {snapshot.open_pnl:+.2f} USDT)",
            equity=equity,
        )

    streak = _recent_loss_streak(db)
    streak_limit = int(RISK_GUARDRAILS["loss_streak_limit"])
    if streak >= streak_limit:
        last = db.scalar(select(Trade).where(Trade.status == "closed").order_by(Trade.closed_at.desc()).limit(1))
        last_closed = as_utc(last.closed_at) if last else None
        cooldown = int(RISK_GUARDRAILS["loss_streak_cooldown_hours"])
        if last_closed and last_closed > datetime.now(timezone.utc) - timedelta(hours=cooldown):
            return RiskDecision(
                False, f"{streak_limit}-loss cooldown is active ({cooldown} hours)"
            )

    if analysis.risk_distance <= 0 or analysis.entry <= 0:
        return RiskDecision(False, "Invalid entry/stop distance")

    risk_multiplier = max(
        0.05, min(1.0, float(getattr(analysis, "risk_multiplier", 1.0) or 1.0))
    )
    risk_amount = equity * settings.risk_pct / 100.0 * risk_multiplier
    qty = risk_amount / analysis.risk_distance
    open_notional = sum(abs(t.entry * t.qty) for t in positions)
    max_notional = max(
        0.0,
        equity
        * settings.leverage
        * RISK_GUARDRAILS["leverage_notional_factor"]
        - open_notional,
    )
    qty = min(qty, max_notional / analysis.entry)
    qty = round(qty, int(RISK_GUARDRAILS["qty_precision"]))
    notional = qty * analysis.entry
    planned_risk = qty * analysis.risk_distance

    if max_notional <= 0:
        return RiskDecision(False, "Aggregate leverage cap reached", equity=equity)
    if qty <= 0 or notional < RISK_GUARDRAILS["min_notional_usdt"]:
        return RiskDecision(False, f"Position too small after sizing ({notional:.2f} USDT)", equity=equity)
    if analysis.risk_pct > RISK_GUARDRAILS["max_stop_pct"]:
        return RiskDecision(False, f"Stop is too wide ({analysis.risk_pct:.2f}% of price)", equity=equity)

    # Portfolio heat is the sum of open initial risk plus this trade's planned
    # risk.  Four 0.5% trades therefore fit a 2% heat budget; a fifth does not.
    open_risk = 0.0
    for trade in positions:
        stop = float(trade.initial_stop or trade.stop or 0.0)
        if stop > 0:
            open_risk += abs(float(trade.entry) - stop) * float(trade.qty)
    heat_limit = equity * float(RISK_GUARDRAILS["max_portfolio_heat_pct"]) / 100.0
    if open_risk + planned_risk > heat_limit + 1e-9:
        return RiskDecision(
            False,
            f"Portfolio heat cap reached ({open_risk + planned_risk:.2f} / "
            f"{heat_limit:.2f} USDT)",
            equity=equity,
        )

    return RiskDecision(
        True,
        "ok",
        qty=qty,
        risk_amount=planned_risk,
        notional=notional,
        equity=equity,
        risk_multiplier=risk_multiplier,
    )
