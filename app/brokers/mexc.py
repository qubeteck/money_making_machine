from __future__ import annotations

import logging
import math
import threading
from typing import Any

from app.brokers.base import Broker, BrokerError, Fill
from app.config import get_settings
from app.services.market import normalize_symbol
from app.strategy.confluence import Analysis
from app.trading_config import RISK_GUARDRAILS, TRADING_DEFAULTS

logger = logging.getLogger(__name__)


class MexcBroker(Broker):
    """
    Minimal MEXC USDT-perpetual adapter via ccxt.

    Live mode assumptions:
      * API key has futures trading permission and IP whitelist.
      * Account is in one-way position mode (hedged=False).
      * Isolated margin, leverage set per symbol.
      * Stops and targets are placed as reduce-only orders on the exchange.
        Bot-side monitoring still runs but exchange-side orders survive process restarts.

    Test with a tiny amount first. This adapter is intentionally conservative,
    but exchange APIs and ccxt versions change.
    """

    name = "mexc"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.mexc_api_key or not settings.mexc_secret:
            raise BrokerError("MEXC_API_KEY and MEXC_SECRET are not configured")
        try:
            import ccxt
        except ImportError as exc:  # pragma: no cover
            raise BrokerError("ccxt is not installed") from exc

        self._lock = threading.RLock()
        self.exchange = ccxt.mexc(
            {
                "apiKey": settings.mexc_api_key,
                "secret": settings.mexc_secret,
                "password": settings.mexc_password or None,
                "enableRateLimit": True,
                "options": {
                    "defaultType": "swap",
                    "adjustForTimeDifference": True,
                },
            }
        )
        self.exchange.load_markets()

    def _symbol(self, symbol: str) -> str:
        normalized = normalize_symbol(symbol)
        if normalized not in self.exchange.markets:
            raise BrokerError(f"{normalized} is not a MEXC futures market")
        return normalized

    def _set_leverage(self, symbol: str, leverage: int) -> None:
        try:
            with self._lock:
                self.exchange.set_leverage(int(leverage), symbol)
        except Exception as exc:  # exchange may keep existing leverage; don't hide the reason
            logger.warning("Could not set leverage for %s: %s", symbol, exc)

    def _to_contracts(self, symbol: str, base_qty: float) -> float:
        """The bot sizes in base units; MEXC orders use contract counts."""
        market = self.exchange.market(symbol)
        contract_size = float(market.get("contractSize") or 1.0)
        step = float((market.get("precision") or {}).get("amount") or 1.0)
        raw = base_qty / contract_size
        # Round down so we never exceed the risk-sized quantity.
        contracts = math.floor(raw / step) * step
        min_amount = float(((market.get("limits") or {}).get("amount") or {}).get("min") or step)
        if contracts < min_amount or contracts <= 0:
            raise BrokerError(
                f"{symbol} quantity {base_qty:g} is below the MEXC minimum "
                f"({min_amount:g} contract(s) × {contract_size:g} base = {min_amount * contract_size:g})"
            )
        return contracts

    def _from_contracts(self, symbol: str, contracts: float) -> float:
        market = self.exchange.market(symbol)
        return contracts * float(market.get("contractSize") or 1.0)

    def _order_params_reduce_only(self, reduce_only: bool = True, **kwargs: Any) -> dict[str, Any]:
        """Build order params with reduceOnly and optional fields."""
        params: dict[str, Any] = {"reduceOnly": reduce_only}
        params.update(kwargs)
        return params

    def _place_reduce_only_order(
        self,
        symbol: str,
        side: str,
        contracts: float,
        price: float | None,
        stop_price: float | None = None,
        limit_price: float | None = None,
    ) -> dict[str, Any]:
        """Place a reduce-only market or stop order on MEXC.

        For a stop order, provide *stop_price*; the order will trigger when
        the mark price crosses that level.  For a market order, *price* may be
        ``None`` (ccxt will fill at the next market price).
        """
        market = self.exchange.market(symbol)
        base_type = market.get("info", {}).get("contractType") or "perpetual"

        order: dict[str, Any] = {
            "symbol": symbol,
            "type": "market",
            "side": side,
            "amount": contracts,
            "reduceOnly": True,
        }

        if stop_price is not None:
            # Stop-market order: triggers at stop_price, executes at market
            order["stop"] = stop_price
            order["type"] = "stop"
        elif limit_price is not None:
            # Limit order: executes at limit_price or better
            order["price"] = limit_price
            order["type"] = "limit"
        else:
            # Market order (no price discipline)
            order["type"] = "market"

        # ccxt normalises these into the request; ensure they are present.
        if "price" not in order and "stop" not in order:
            order["price"] = None

        try:
            with self._lock:
                created = self.exchange.create_order(**order)  # type: ignore[arg-type]
            return created
        except Exception as exc:
            logger.warning("Failed to place reduce-only order for %s %s %s: %s", side, contracts, symbol, exc)
            raise

    def open_position(self, analysis: Analysis, qty: float, leverage: int) -> Fill:
        symbol = self._symbol(analysis.symbol)
        self._set_leverage(symbol, leverage)
        contracts = self._to_contracts(symbol, qty)
        side = "buy" if analysis.side == "long" else "sell"
        params: dict[str, Any] = {
            "leverage": int(leverage),
            "openType": 1,  # isolated
            "hedged": False,  # one-way position mode
        }
        try:
            with self._lock:
                order = self.exchange.create_order(symbol, "market", side, contracts, None, params)
        except Exception as exc:
            raise BrokerError(f"MEXC open order failed: {exc}") from exc

        order = self._enrich_order(order, symbol)
        entry_price = float(order.get("average") or order.get("price") or analysis.entry)
        filled_contracts = float(order.get("filled") or contracts)
        filled_base = self._from_contracts(symbol, filled_contracts)
        if filled_base <= 0:
            raise BrokerError("MEXC open order returned no fill")
        fee = float((order.get("fee") or {}).get("cost") or 0.0)
        if fee <= 0:
            fee = entry_price * filled_base * 0.0005

        # ------------------------------------------------------------------
        # Place exchange-side protective orders.
        # ------------------------------------------------------------------
        # 1. Reduce-only stop-loss order.
        #    Trigger price is entry +- ATR-based distance from risk guardrails.
        stop_distance_atr = RISK_GUARDRAILS["stop_max_atr"]  # fallback; engine may override
        stop_price = None
        if analysis.stop is not None:
            # Use the bot-computed stop price; translate to mark-price proximity.
            stop_price = analysis.stop
        elif entry_price is not None:
            # Fallback: place stop a conservative ATR distance away.
            atr_est = max(entry_price * 0.01, 1.0)  # rough estimate; engine should set real stop
            if analysis.side == "long":
                stop_price = entry_price - atr_est
            else:
                stop_price = entry_price + atr_est
            # Ensure stop is on the correct side of entry.
            if analysis.side == "long" and stop_price >= entry_price:
                stop_price = entry_price - max(entry_price * 0.005, 0.5)
            if analysis.side == "short" and stop_price <= entry_price:
                stop_price = entry_price + max(entry_price * 0.005, 0.5)

        # 2. Reduce-only take-profit order.
        #    Trigger at the bot-computed target, or a 2:1 RR fallback.
        tp_price = None
        if analysis.take_profit is not None:
            tp_price = analysis.take_profit
        elif entry_price is not None and analysis.rr_target > 0:
            # Rough RR-based TP: distance = (entry - stop) * rr_target
            # Use a default stop distance of 1% of entry if stop unknown.
            dist = entry_price * 0.01
            if analysis.side == "long":
                tp_price = entry_price + dist * TRADING_DEFAULTS["rr_target"]
            else:
                tp_price = entry_price - dist * TRADING_DEFAULTS["rr_target"]

        # Place stop-loss
        if stop_price is not None:
            try:
                self._place_reduce_only_order(
                    symbol=symbol,
                    side="sell" if analysis.side == "long" else "buy",
                    contracts=contracts,
                    price=stop_price,
                    stop_price=stop_price,
                )
                logger.info("Placed reduce-only stop-loss %s %s %s at %.5f", side, contracts, symbol, stop_price)
            except Exception as exc:
                logger.error("Failed to place stop-loss for %s %s: %s", analysis.symbol, analysis.side, exc)

        # Place take-profit
        if tp_price is not None:
            try:
                self._place_reduce_only_order(
                    symbol=symbol,
                    side="sell" if analysis.side == "long" else "buy",
                    contracts=contracts,
                    price=tp_price,
                    limit_price=tp_price,
                )
                logger.info("Placed reduce-only take-profit %s %s %s at %.5f", side, contracts, symbol, tp_price)
            except Exception as exc:
                logger.error("Failed to place take-profit for %s %s: %s", analysis.symbol, analysis.side, exc)

        return Fill(price=entry_price, qty=filled_base, fee=fee, external_id=str(order.get("id", "")))

    def close_position(
        self,
        symbol: str,
        side: str,
        qty: float,
        price: float,
        external_id: str = "",
        leverage: int = int(TRADING_DEFAULTS["leverage"]),
    ) -> Fill:
        symbol = self._symbol(symbol)
        contracts = self._to_contracts(symbol, qty)
        close_side = "sell" if side == "long" else "buy"
        params: dict[str, Any] = {
            "reduceOnly": True,
            "openType": 1,  # isolated
            "leverage": int(leverage),
            "hedged": False,  # one-way position mode
        }
        try:
            with self._lock:
                order = self.exchange.create_order(symbol, "market", close_side, contracts, None, params)
        except Exception as exc:
            raise BrokerError(f"MEXC close order failed: {exc}") from exc

        order = self._enrich_order(order, symbol)
        fill_price = float(order.get("average") or order.get("price") or price)
        filled_contracts = float(order.get("filled") or contracts)
        filled_base = self._from_contracts(symbol, filled_contracts)
        if filled_base <= 0:
            raise BrokerError("MEXC close order returned no fill")
        fee = float((order.get("fee") or {}).get("cost") or 0.0)
        if fee <= 0:
            fee = fill_price * filled_base * 0.0005
        return Fill(price=fill_price, qty=filled_base, fee=fee, external_id=str(order.get("id", "")))

    def equity(self) -> float | None:
        try:
            with self._lock:
                balance = self.exchange.fetch_balance({"type": "swap"})
            raw = balance.get("info") or {}
            for entry in raw.get("data") or []:
                if str(entry.get("currency", "")).upper() == "USDT":
                    equity = float(entry.get("equity") or 0.0)
                    if equity > 0:
                        return equity
            usdt = balance.get("USDT", {})
            total = float(usdt.get("total") or 0.0)
            return total if total > 0 else None
        except Exception as exc:
            logger.warning("Could not fetch MEXC balance: %s", exc)
            return None