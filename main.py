"""Smoke test: authenticate → balance → ticker → place limit order → cancel it.

Run against KuCoin sandbox only (KUCOIN_SANDBOX=true in .env).
This script is a throwaway verification artifact, not a production entrypoint.
"""

from config import load_config
from kucoin_client import KuCoinClient


def main():
    cfg = load_config()
    print(f"Sandbox mode: {cfg.sandbox}")
    assert cfg.sandbox, "Run smoke test in sandbox only! Set KUCOIN_SANDBOX=true"

    # --- Spot client ---
    spot = KuCoinClient("spot", cfg)
    print(f"\n{repr(spot)}")

    balance = spot.get_balance()
    print(f"Spot balance: {balance}")

    ticker = spot.get_ticker("BTC/USDT")
    print(f"BTC/USDT ticker: bid={ticker['bid']} ask={ticker['ask']} last={ticker['last']}")

    # Place a limit buy far below market (won't fill, safe to cancel)
    limit_price = round(ticker["last"] * 0.5, 2)
    order = spot.place_order("BTC/USDT", "buy", "limit", 0.0001, price=limit_price)
    print(f"Placed order: {order}")

    cancelled = spot.cancel_order(order["order_id"], "BTC/USDT")
    print(f"Cancelled: {cancelled}")

    # --- Futures client ---
    futures = KuCoinClient("futures", cfg)
    print(f"\n{repr(futures)}")

    fut_ticker = futures.get_ticker("BTC/USDT:USDT")
    print(f"BTC/USDT:USDT ticker: last={fut_ticker['last']}")

    positions = futures.get_positions()
    print(f"Open positions: {positions}")

    print("\n✓ Smoke test passed")


if __name__ == "__main__":
    main()
