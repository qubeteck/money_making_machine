from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.strategy.confluence import Analysis
from app.trading_config import TRADING_DEFAULTS


@dataclass(slots=True)
class Fill:
    price: float
    qty: float
    fee: float
    external_id: str = ""


class BrokerError(RuntimeError):
    pass


class Broker(ABC):
    name = "base"

    def fetch_positions(self) -> list[dict] | None:
        """Optional exchange-position snapshot for startup reconciliation."""
        return None

    def cancel_protective_orders(self, symbol: str) -> int:
        """Optional cleanup of reduce-only/trigger orders after a close."""
        return 0

    def position_size(self, symbol: str) -> float | None:
        """Return the absolute exchange position size, or None if unsupported."""
        return None

    @abstractmethod
    def open_position(
        self,
        analysis: Analysis,
        qty: float,
        leverage: int,
        reference_price: float | None = None,
    ) -> Fill:
        raise NotImplementedError

    @abstractmethod
    def close_position(
        self,
        symbol: str,
        side: str,
        qty: float,
        price: float,
        external_id: str = "",
        leverage: int = int(TRADING_DEFAULTS["leverage"]),
    ) -> Fill:
        raise NotImplementedError
