"""RiskManager — pre-order validation and session circuit breakers.

Wraps ExchangeClient and intercepts all place_order calls.
Configuration is hot-reloaded from risk_config.yaml on every order.

Usage:
    risk = RiskManager(spot_client, futures_client, config_path="risk_config.yaml")
    risk.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, price=84000)
    risk.record_trade_result(pnl=-50.0)
    risk.emergency_close_all(spot_client, futures_client)
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
    _YAML_AVAILABLE = True
except ImportError:
    _YAML_AVAILABLE = False


# ── Exceptions ────────────────────────────────────────────────────────────────

class RiskViolationError(Exception):
    """Raised when a trade is blocked by risk rules."""


class CircuitBreakerError(RiskViolationError):
    """Raised when the circuit breaker is active."""


# ── Config dataclass ──────────────────────────────────────────────────────────

@dataclass
class RiskConfig:
    max_position_pct: float = 20.0
    max_open_orders: int = 10
    max_open_positions: int = 5
    symbol_whitelist: list[str] = field(default_factory=list)
    min_order_usdt: float = 1.0
    max_session_loss_usdt: float = 500.0
    max_consecutive_losses: int = 5
    emergency_close_enabled: bool = True


# ── RiskManager ───────────────────────────────────────────────────────────────

class RiskManager:
    """Stateful risk guard for the trading session.

    Session state resets on restart (no persistence until v8).
    Circuit breaker is sticky — call resume() to re-enable trading.
    """

    def __init__(self, config_path: str = "risk_config.yaml") -> None:
        self._config_path = Path(config_path)
        self._config: RiskConfig = RiskConfig()
        self._config_mtime: float = 0.0

        # Session state
        self._circuit_broken = False
        self._circuit_reason = ""
        self._session_loss_usdt = 0.0
        self._consecutive_losses = 0

    # ── Public interface ──────────────────────────────────────────────────────

    def check_order(
        self,
        market: str,
        symbol: str,
        side: str,
        order_type: str,
        amount: float,
        price: float | None,
        clients: dict,
    ) -> None:
        """Validate an order against risk rules. Raises on violation.

        Args:
            market:     "spot" or "futures"
            symbol:     Trading pair
            side:       "buy" or "sell"
            order_type: "market" | "limit" | "stop_market" | "stop_limit"
            amount:     Order size in base currency
            price:      Limit price (None for market orders)
            clients:    Dict with "spot" and "futures" ExchangeClient instances

        Raises:
            CircuitBreakerError: If circuit breaker is active
            RiskViolationError:  If any pre-order rule is violated
        """
        self._reload_config()

        # 1. Circuit breaker check (sticky)
        if self._circuit_broken:
            raise CircuitBreakerError(
                f"熔断器已触发：{self._circuit_reason}。"
                "调用 resume_trading 恢复，或检查风控配置。"
            )

        cfg = self._config

        # 2. Symbol whitelist
        if cfg.symbol_whitelist and symbol not in cfg.symbol_whitelist:
            raise RiskViolationError(
                f"交易对 {symbol} 不在白名单中。"
                f"允许的交易对：{cfg.symbol_whitelist}"
            )

        # 3. Minimum order size (skip for market orders where price unknown)
        if price is not None and cfg.min_order_usdt > 0:
            order_usdt = amount * price
            if order_usdt < cfg.min_order_usdt:
                raise RiskViolationError(
                    f"订单金额 {order_usdt:.2f} USDT 低于最小下单金额 {cfg.min_order_usdt} USDT"
                )

        # 4. Max position size (% of spot USDT balance) — only for buy orders
        if side == "buy" and price is not None and cfg.max_position_pct > 0:
            try:
                balance = clients["spot"].get_balance()
                usdt_total = balance.get("USDT", {}).get("total", 0)
                if usdt_total > 0:
                    order_usdt = amount * price
                    pct = (order_usdt / usdt_total) * 100
                    if pct > cfg.max_position_pct:
                        raise RiskViolationError(
                            f"单笔买入 {order_usdt:.2f} USDT 占总资金 {pct:.1f}%，"
                            f"超过上限 {cfg.max_position_pct}%"
                        )
            except RiskViolationError:
                raise
            except Exception:
                pass  # Balance check failed — don't block trading

        # 5. Max open orders
        if cfg.max_open_orders > 0:
            try:
                open_orders = clients[market].list_open_orders()
                if len(open_orders) >= cfg.max_open_orders:
                    raise RiskViolationError(
                        f"当前挂单数 {len(open_orders)} 已达上限 {cfg.max_open_orders}"
                    )
            except RiskViolationError:
                raise
            except Exception:
                pass

        # 6. Max open positions (futures only)
        if market == "futures" and cfg.max_open_positions > 0:
            try:
                positions = clients["futures"].get_positions()
                if len(positions) >= cfg.max_open_positions:
                    raise RiskViolationError(
                        f"当前持仓数 {len(positions)} 已达上限 {cfg.max_open_positions}"
                    )
            except RiskViolationError:
                raise
            except Exception:
                pass

    def record_trade_result(self, pnl: float) -> None:
        """Record a completed trade's PnL and check circuit breaker conditions.

        Args:
            pnl: Realized profit/loss in USDT (negative = loss)
        """
        self._reload_config()
        cfg = self._config

        if pnl < 0:
            self._session_loss_usdt += abs(pnl)
            self._consecutive_losses += 1
        else:
            self._consecutive_losses = 0  # Reset on win

        # Check max session loss
        if cfg.max_session_loss_usdt > 0 and self._session_loss_usdt >= cfg.max_session_loss_usdt:
            self._trip_circuit(
                f"当日亏损 {self._session_loss_usdt:.2f} USDT 已达上限 {cfg.max_session_loss_usdt} USDT"
            )

        # Check consecutive losses
        if cfg.max_consecutive_losses > 0 and self._consecutive_losses >= cfg.max_consecutive_losses:
            self._trip_circuit(
                f"连续亏损 {self._consecutive_losses} 次，已达上限 {cfg.max_consecutive_losses} 次"
            )

    def resume(self) -> None:
        """Manually reset the circuit breaker to resume trading."""
        self._circuit_broken = False
        self._circuit_reason = ""

    def emergency_close_all(self, clients: dict) -> list[str]:
        """Cancel all open orders and close all futures positions.

        Returns:
            list of action strings describing what was done.
        """
        cfg = self._config
        if not cfg.emergency_close_enabled:
            return ["emergency_close_all 已在配置中禁用"]

        actions = []

        # Cancel all spot open orders
        try:
            spot_orders = clients["spot"].list_open_orders()
            for o in spot_orders:
                clients["spot"].cancel_order(o["order_id"], o["symbol"])
                actions.append(f"撤单 spot {o['symbol']} {o['order_id']}")
        except Exception as e:
            actions.append(f"撤现货挂单失败: {e}")

        # Cancel all futures open orders
        try:
            fut_orders = clients["futures"].list_open_orders()
            for o in fut_orders:
                clients["futures"].cancel_order(o["order_id"], o["symbol"])
                actions.append(f"撤单 futures {o['symbol']} {o['order_id']}")
        except Exception as e:
            actions.append(f"撤合约挂单失败: {e}")

        # Close all futures positions (market sell/buy to flatten)
        try:
            positions = clients["futures"].get_positions()
            for p in positions:
                symbol = p.get("symbol")
                side = p.get("side")
                contracts = p.get("contracts", 0)
                if not symbol or not contracts:
                    continue
                close_side = "sell" if side == "long" else "buy"
                clients["futures"].place_order(
                    symbol, close_side, "market", contracts,
                    params={"reduceOnly": True}
                )
                actions.append(f"平仓 {symbol} {side} {contracts} 张")
        except Exception as e:
            actions.append(f"平仓失败: {e}")

        return actions

    def get_status(self) -> dict:
        """Return current risk manager state."""
        self._reload_config()
        cfg = self._config
        return {
            "circuit_broken": self._circuit_broken,
            "circuit_reason": self._circuit_reason,
            "session_loss_usdt": round(self._session_loss_usdt, 2),
            "consecutive_losses": self._consecutive_losses,
            "max_session_loss_usdt": cfg.max_session_loss_usdt,
            "max_consecutive_losses": cfg.max_consecutive_losses,
            "max_position_pct": cfg.max_position_pct,
            "symbol_whitelist": cfg.symbol_whitelist,
        }

    # ── Internal ──────────────────────────────────────────────────────────────

    def _trip_circuit(self, reason: str) -> None:
        self._circuit_broken = True
        self._circuit_reason = reason

    def _reload_config(self) -> None:
        """Hot-reload config from YAML if file has changed."""
        if not self._config_path.exists():
            return
        mtime = self._config_path.stat().st_mtime
        if mtime <= self._config_mtime:
            return
        self._config_mtime = mtime

        if not _YAML_AVAILABLE:
            # Fallback: keep defaults if PyYAML not installed
            return

        try:
            with open(self._config_path) as f:
                data = yaml.safe_load(f) or {}
            self._config = RiskConfig(
                max_position_pct=float(data.get("max_position_pct", 20.0)),
                max_open_orders=int(data.get("max_open_orders", 10)),
                max_open_positions=int(data.get("max_open_positions", 5)),
                symbol_whitelist=data.get("symbol_whitelist") or [],
                min_order_usdt=float(data.get("min_order_usdt", 1.0)),
                max_session_loss_usdt=float(data.get("max_session_loss_usdt", 500.0)),
                max_consecutive_losses=int(data.get("max_consecutive_losses", 5)),
                emergency_close_enabled=bool(data.get("emergency_close_enabled", True)),
            )
        except Exception:
            pass  # Keep existing config on parse error
