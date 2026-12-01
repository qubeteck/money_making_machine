from __future__ import annotations

from app.brokers.base import Broker, BrokerError, Fill
from app.strategy.confluence import Analysis
from app.trading_config import TRADING_DEFAULTS


class PaperBroker(Broker):
    """Simulated fills with slippage and taker fees. Default execution mode."""

    name = "paper"

    def __init__(
        self,
        fee_pct: float = float(TRADING_DEFAULTS["taker_fee_pct"]),
        slippage_pct: float = float(TRADING_DEFAULTS["slippage_pct"]),
    ) -> None:
        self.fee_pct = max(0.0, fee_pct) / 100.0
        self.slippage_pct = max(0.0, slippage_pct) / 100.0

    def open_position(
        self,
        analysis: Analysis,
        qty: float,
        leverage: int,
        reference_price: float | None = None,
    ) -> Fill:
        # Buys fill a little high, sells a little low.  Use the live reference
        # price when supplied so paper fills are not anchored to a stale signal
        # candle after the market has moved.
        direction = 1 if analysis.side == "long" else -1
        base = reference_price if reference_price and reference_price > 0 else analysis.entry
        price = base * (1 + direction * self.slippage_pct)
        if direction == 1 and price <= analysis.stop:
            raise BrokerError(
                f"Paper fill {price:.6g} is at/below stop {analysis.stop:.6g}"
            )
        if direction == -1 and price >= analysis.stop:
            raise BrokerError(
                f"Paper fill {price:.6g} is at/above stop {analysis.stop:.6g}"
            )
        fee = price * qty * self.fee_pct
        return Fill(price=price, qty=qty, fee=fee)

    def close_position(
        self,
        symbol: str,
        side: str,
        qty: float,
        price: float,
        external_id: str = "",
        leverage: int = int(TRADING_DEFAULTS["leverage"]),
    ) -> Fill:
        direction = 1 if side == "long" else -1
        fill = price * (1 - direction * self.slippage_pct)
        fee = fill * qty * self.fee_pct
        return Fill(price=fill, qty=qty, fee=fee)
