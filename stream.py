"""KuCoinStream — WebSocket real-time price feed with price alerts.

Runs in a background daemon thread with its own asyncio event loop so it
can coexist with the synchronous TradingAgent / CLI loop.

Usage:
    stream = KuCoinStream(config)
    stream.start()

    alert_id = stream.add_price_alert("BTC/USDT", 80000.0, "below")
    stream.list_alerts()
    stream.remove_alert(alert_id)

    stream.stop()
"""

from __future__ import annotations

import asyncio
import threading
import warnings
from dataclasses import dataclass, field

with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")
    import ccxt.pro as ccxtpro

from config import Config


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class PriceAlert:
    id: int
    symbol: str
    price: float
    direction: str  # "above" | "below"
    fired: bool = False
    callback: object = field(default=None, repr=False)  # callable | None

    def describe(self) -> str:
        direction_cn = "上涨至" if self.direction == "above" else "下跌至"
        status = "已触发" if self.fired else "等待中"
        cb = " [有回调]" if self.callback else ""
        return f"[{self.id}] {self.symbol} {direction_cn} {self.price:.2f}  ({status}){cb}"


# ── Stream class ──────────────────────────────────────────────────────────────

class KuCoinStream:
    """WebSocket price feed for KuCoin spot and futures.

    Lifecycle:
        start() → background thread starts, exchanges initialised
        add_price_alert() → symbol auto-subscribed, alert registered
        stop() → loop stopped, connections closed, thread joined
    """

    def __init__(self, config: Config) -> None:
        self._config = config
        self._running = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None

        # Async exchange instances (created inside event loop)
        self._spot: ccxtpro.Exchange | None = None
        self._futures: ccxtpro.Exchange | None = None

        # Symbol → asyncio.Task for watch_ticker coroutine
        self._watch_tasks: dict[str, asyncio.Task] = {}

        # Price alerts (thread-safe via lock)
        self._alerts: list[PriceAlert] = []
        self._alert_lock = threading.Lock()
        self._next_id = 1

        # Latest known prices (for reference)
        self._latest: dict[str, float] = {}

    # ── Public interface ──────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the background stream thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._run_loop, name="KuCoinStream", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Gracefully stop the stream and close connections."""
        self._running = False
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)

    def add_price_alert(
        self,
        symbol: str,
        price: float,
        direction: str,
        callback: object = None,
    ) -> int:
        """Register a price alert.

        Args:
            symbol:    Trading pair, e.g. "BTC/USDT" or "BTC/USDT:USDT"
            price:     Trigger price
            direction: "above" — fire when price >= threshold
                       "below" — fire when price <= threshold
            callback:  Optional callable(). Called in a daemon thread when alert fires.
                       Use this for autonomous rule triggers.

        Returns:
            Alert ID (use with remove_alert)
        """
        if direction not in ("above", "below"):
            raise ValueError(f"direction must be 'above' or 'below', got: {direction!r}")

        with self._alert_lock:
            alert_id = self._next_id
            self._next_id += 1
            self._alerts.append(
                PriceAlert(id=alert_id, symbol=symbol, price=price,
                           direction=direction, callback=callback)
            )

        self._subscribe(symbol)
        return alert_id

    def remove_alert(self, alert_id: int) -> bool:
        """Remove a price alert by ID. Returns True if found and removed."""
        with self._alert_lock:
            for i, alert in enumerate(self._alerts):
                if alert.id == alert_id:
                    self._alerts.pop(i)
                    return True
        return False

    def list_alerts(self) -> list[PriceAlert]:
        """Return a copy of the current alert list."""
        with self._alert_lock:
            return list(self._alerts)

    def get_latest_price(self, symbol: str) -> float | None:
        """Return the most recently received price for a symbol, or None."""
        return self._latest.get(symbol)

    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    # ── Internal: thread entry point ──────────────────────────────────────────

    def _run_loop(self) -> None:
        """Entry point for the background thread. Runs the asyncio event loop."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._async_main())
        except Exception:
            pass
        finally:
            self._loop.close()

    async def _async_main(self) -> None:
        """Initialise exchanges and idle until stopped."""
        cfg = self._config
        self._spot = ccxtpro.kucoin({
            "apiKey": cfg.spot_api_key,
            "secret": cfg.spot_api_secret,
            "password": cfg.spot_passphrase,
            "enableRateLimit": True,
            "newUpdates": True,
        })
        self._futures = ccxtpro.kucoinfutures({
            "apiKey": cfg.futures_api_key,
            "secret": cfg.futures_api_secret,
            "password": cfg.futures_passphrase,
            "enableRateLimit": True,
            "newUpdates": True,
        })

        try:
            while self._running:
                await asyncio.sleep(0.5)
        finally:
            await self._spot.close()
            await self._futures.close()

    # ── Internal: subscription management ────────────────────────────────────

    def _subscribe(self, symbol: str) -> None:
        """Ensure we have an active watch_ticker task for this symbol."""
        if not self._running or self._loop is None:
            return
        if symbol in self._watch_tasks and not self._watch_tasks[symbol].done():
            return  # Already watching

        market = "futures" if ":" in symbol else "spot"
        future = asyncio.run_coroutine_threadsafe(
            self._watch_ticker_loop(symbol, market), self._loop
        )
        # Store the future so we can check if it's done
        self._watch_tasks[symbol] = future  # type: ignore[assignment]

    async def _watch_ticker_loop(self, symbol: str, market: str) -> None:
        """Coroutine that watches a symbol's ticker until stream stops."""
        exchange = self._spot if market == "spot" else self._futures
        delay = 1.0
        while self._running:
            try:
                ticker = await exchange.watch_ticker(symbol)
                price = ticker.get("last")
                if price is not None:
                    self._latest[symbol] = price
                    self._check_alerts(symbol, float(price))
                delay = 1.0  # reset backoff on success
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60.0)

    # ── Internal: alert checking ──────────────────────────────────────────────

    def _check_alerts(self, symbol: str, price: float) -> None:
        """Fire any pending alerts whose condition is now met."""
        fired = []
        with self._alert_lock:
            for alert in self._alerts:
                if alert.fired or alert.symbol != symbol:
                    continue
                triggered = (
                    (alert.direction == "above" and price >= alert.price)
                    or (alert.direction == "below" and price <= alert.price)
                )
                if triggered:
                    alert.fired = True
                    fired.append(alert)

        for alert in fired:
            direction_cn = "上涨至" if alert.direction == "above" else "下跌至"
            # Print inline with the user prompt — flush immediately
            print(
                f"\n\n⚠️  价格提醒 [{alert.id}]：{symbol} 当前 {price:.2f}，"
                f"已{direction_cn} {alert.price:.2f}\n你: ",
                end="",
                flush=True,
            )
            if alert.callback is not None:
                import threading as _threading
                _threading.Thread(
                    target=alert.callback, daemon=True
                ).start()
