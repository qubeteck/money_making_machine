from __future__ import annotations

import logging
import math
import threading
from typing import Any

from app.brokers.base import Broker, BrokerError, Fill
from app.config import get_settings
from app.services.market import normalize_symbol
from app.strategy.confluence import Analysis
from app.trading_config import TRADING_DEFAULTS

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

    def _round_price(self, symbol: str, price: float) -> float:
        try:
            return float(self.exchange.price_to_precision(symbol, float(price)))
        except Exception:
            return float(price)

    def _order_params_reduce_only(self, reduce_only: bool = True, **kwargs: Any) -> dict[str, Any]:
        """Build order params with reduceOnly and optional fields."""
        params: dict[str, Any] = {"reduceOnly": reduce_only}
        params.update(kwargs)
        return params

    def _enrich_order(self, order: dict[str, Any], symbol: str) -> dict[str, Any]:
        """Fetch the final order state so fills/fees are not left as ``None``."""
        order_id = order.get("id")
        if not order_id:
            return order
        try:
            with self._lock:
                fresh = self.exchange.fetch_order(str(order_id), symbol)
            merged = dict(order)
            merged.update(fresh or {})
            return merged
        except Exception as exc:
            logger.debug("Could not refresh order %s: %s", order_id, exc)
            return order

    def _place_stop_market(
        self, symbol: str, side: str, contracts: float, stop_price: float
    ) -> dict[str, Any]:
        """Place a reduce-only protective stop.

        ccxt/exchange versions differ in the accepted order type and parameter
        name.  Try the standard variants in order; the caller closes the
        position immediately if every variant fails, so the position is never
        intentionally left unprotected.

        There is deliberately no ``market`` fallback here: a market order with
        a ``stopPrice`` parameter can execute immediately as a plain market
        close and bypass the intended trigger.
        """
        stop_price = self._round_price(symbol, stop_price)
        attempts = (
            ("stop_market", None, {"stopPrice": stop_price}),
            ("stop", stop_price, {"stopPrice": stop_price}),
            ("stop_market", None, {"triggerPrice": stop_price}),
            ("stop", stop_price, {"triggerPrice": stop_price}),
        )
        last_error: Exception | None = None
        for order_type, price, extra in attempts:
            params = {"reduceOnly": True, **extra}
            try:
                with self._lock:
                    return self.exchange.create_order(
                        symbol, order_type, side, contracts, price, params
                    )
            except Exception as exc:
                last_error = exc
                logger.debug(
                    "Stop-order variant %s failed for %s: %s", order_type, symbol, exc
                )
        raise BrokerError(
            f"Could not place a protective stop for {symbol}: {last_error}"
        ) from last_error

    def _place_reduce_only_limit(
        self, symbol: str, side: str, contracts: float, limit_price: float
    ) -> dict[str, Any]:
        with self._lock:
            return self.exchange.create_order(
                symbol, "limit", side, contracts, limit_price, {"reduceOnly": True}
            )

    def _market_close_contracts(
        self, symbol: str, position_side: str, contracts: float
    ) -> dict[str, Any]:
        close_side = "sell" if position_side == "long" else "buy"
        with self._lock:
            return self.exchange.create_order(
                symbol, "market", close_side, contracts, None, {"reduceOnly": True}
            )

    def cancel_protective_orders(self, symbol: str) -> int:
        """Cancel remaining reduce-only/trigger orders after a position closes.

        Without this, a take-profit left behind after a stop-out can trigger
        later and create an unintended position.  Failures are logged but never
        block the close itself.
        """
        try:
            symbol = self._symbol(symbol)
            with self._lock:
                orders = self.exchange.fetch_open_orders(symbol)
        except Exception as exc:
            logger.warning("Could not list open orders for %s: %s", symbol, exc)
            return 0

        cancelled = 0
        for order in orders or []:
            info = order.get("info") or {}
            order_type = str(order.get("type") or "").lower()
            reduce_only = bool(
                order.get("reduceOnly")
                or info.get("reduceOnly")
                or info.get("isReduceOnly")
            )
            is_trigger = "stop" in order_type or "take_profit" in order_type
            if not (reduce_only or is_trigger):
                continue
            order_id = order.get("id")
            if not order_id:
                continue
            try:
                with self._lock:
                    self.exchange.cancel_order(str(order_id), symbol)
                cancelled += 1
            except Exception as exc:
                logger.warning(
                    "Could not cancel protective order %s for %s: %s",
                    order_id,
                    symbol,
                    exc,
                )
        return cancelled

    def fetch_positions(self) -> list[dict[str, Any]]:
        """Return exchange positions in base units for startup reconciliation."""
        with self._lock:
            rows = self.exchange.fetch_positions()
        positions: list[dict[str, Any]] = []
        for row in rows or []:
            symbol = str(row.get("symbol") or "")
            info = row.get("info") or {}
            contracts = float(row.get("contracts") or info.get("holdVol") or 0.0)
            if contracts <= 0:
                continue
            side = str(row.get("side") or "").lower()
            if side not in {"long", "short"}:
                position_type = int(info.get("positionType") or 0)
                side = "long" if position_type == 1 else ("short" if position_type == 2 else "")
            if side not in {"long", "short"}:
                continue
            try:
                qty = self._from_contracts(symbol, contracts)
            except Exception:
                contract_size = float(row.get("contractSize") or 1.0)
                qty = contracts * contract_size
            positions.append(
                {"symbol": symbol, "side": side, "qty": qty, "contracts": contracts}
            )
        return positions

    def position_size(self, symbol: str) -> float | None:
        """Absolute base-unit size currently open on the exchange."""
        symbol = self._symbol(symbol)
        positions = self.fetch_positions() or []
        return sum(
            abs(float(row.get("qty") or 0.0))
            for row in positions
            if str(row.get("symbol") or "") == symbol
        )

    def open_position(
        self,
        analysis: Analysis,
        qty: float,
        leverage: int,
        reference_price: float | None = None,
    ) -> Fill:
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
        #
        # The stop is mandatory.  If it cannot be placed, close the position
        # immediately rather than leave an unprotected live trade running.
        # The take-profit is optional because the stop is the risk control.
        # ------------------------------------------------------------------
        protective_contracts = filled_contracts if filled_contracts > 0 else contracts
        close_side = "sell" if analysis.side == "long" else "buy"
        stop_price = float(analysis.stop) if analysis.stop else None
        if stop_price is None:
            # Last-resort fallback; the strategy should always provide a stop.
            stop_price = entry_price * (0.99 if analysis.side == "long" else 1.01)
        stop_price = self._round_price(symbol, stop_price)
        tp_price = float(analysis.take_profit) if analysis.take_profit else None
        if tp_price is not None:
            tp_price = self._round_price(symbol, tp_price)

        # The exchange must receive a stop on the correct side of the *actual*
        # fill, not the analysis entry.  A gap can move the fill through the
        # original stop; in that case the position is already a loss and must
        # be closed immediately instead of opening an unprotected trade.
        invalid_stop = (
            analysis.side == "long" and stop_price >= entry_price
        ) or (
            analysis.side == "short" and stop_price <= entry_price
        )
        if invalid_stop:
            logger.critical(
                "Stop %.6g is invalid for %s %s fill %.6g; closing immediately",
                stop_price,
                analysis.side,
                analysis.symbol,
                entry_price,
            )
            try:
                self._market_close_contracts(symbol, analysis.side, protective_contracts)
            except Exception as close_exc:
                logger.critical(
                    "Emergency close after invalid stop failed for %s: %s. "
                    "MANUAL ACTION REQUIRED.",
                    analysis.symbol,
                    close_exc,
                )
            raise BrokerError(
                f"Stop {stop_price:.6g} is on the wrong side of fill "
                f"{entry_price:.6g} for {analysis.symbol}; position closed"
            )

        invalid_tp = tp_price is not None and (
            (analysis.side == "long" and tp_price <= entry_price)
            or (analysis.side == "short" and tp_price >= entry_price)
        )
        if invalid_tp:
            # The target has already been passed by the fill.  Do not place an
            # immediately-triggering reduce-only order; the bot will close the
            # position at market on its next management pass.
            logger.warning(
                "Take-profit %.6g is already through fill %.6g for %s; "
                "skipping exchange take-profit",
                tp_price,
                entry_price,
                analysis.symbol,
            )
            tp_price = None

        try:
            self._place_stop_market(symbol, close_side, protective_contracts, stop_price)
            logger.info(
                "Placed reduce-only stop-loss %s %s %s at %.6g",
                close_side,
                protective_contracts,
                symbol,
                stop_price,
            )
        except Exception as exc:
            logger.critical(
                "Protective stop failed for %s %s: %s — closing position immediately",
                analysis.symbol,
                analysis.side,
                exc,
            )
            try:
                self._market_close_contracts(symbol, analysis.side, protective_contracts)
            except Exception as close_exc:
                logger.critical(
                    "Emergency close also failed for %s: %s. MANUAL ACTION REQUIRED.",
                    analysis.symbol,
                    close_exc,
                )
            raise BrokerError(
                f"Protective stop failed for {analysis.symbol}; position closed for safety"
            ) from exc

        if tp_price is not None:
            try:
                self._place_reduce_only_limit(
                    symbol, close_side, protective_contracts, tp_price
                )
                logger.info(
                    "Placed reduce-only take-profit %s %s %s at %.6g",
                    close_side,
                    protective_contracts,
                    symbol,
                    tp_price,
                )
            except Exception as exc:
                logger.warning(
                    "Take-profit order failed for %s %s: %s (protective stop remains)",
                    analysis.symbol,
                    analysis.side,
                    exc,
                )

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
        # A stop-out must not leave the take-profit (or any other reduce-only
        # trigger) alive on the exchange.  Cancel after the close succeeded so
        # the position stays protected if the close itself fails.
        try:
            self.cancel_protective_orders(symbol)
        except Exception as exc:
            logger.warning("Could not cancel protective orders for %s: %s", symbol, exc)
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