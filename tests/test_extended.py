"""Extended smoke test: market orders, order status, order history, futures.

Budget: ~5 USDT. Uses DOGE/USDT for spot (cheap coin, small min order).
"""

import pytest
pytestmark = pytest.mark.manual

from config import load_config
from exchange_client import ExchangeClient as KuCoinClient


def test_spot(spot: KuCoinClient):
    print("\n=== SPOT ===")

    # 1. Balance
    balance = spot.get_balance()
    print(f"Balance: {balance}")
    usdt = balance.get("USDT", {}).get("free", 0)
    assert usdt > 0, "Need USDT balance to run test"

    # 2. Ticker
    ticker = spot.get_ticker("DOGE/USDT")
    doge_price = ticker["last"]
    print(f"DOGE/USDT last={doge_price}")

    # 3. Market buy ~2 USDT worth of DOGE
    spend = 2.0
    amount = round(spend / doge_price, 0)  # whole DOGE units
    print(f"\nMarket BUY {amount} DOGE (~{spend} USDT)...")
    buy_order = spot.place_order("DOGE/USDT", "buy", "market", amount)
    print(f"Order placed: {buy_order}")

    # 4. Query order status
    order_status = spot.get_order(buy_order["order_id"], "DOGE/USDT")
    print(f"Order status: {order_status}")

    # 5. Order history
    history = spot.get_order_history("DOGE/USDT", limit=5)
    print(f"Recent orders ({len(history)}):")
    for o in history:
        print(f"  {o}")

    # 6. Check DOGE balance
    balance2 = spot.get_balance()
    doge_held = balance2.get("DOGE", {}).get("free", 0)
    print(f"\nBalance after buy: {balance2}")
    assert doge_held > 0, f"Expected DOGE after buy, got: {balance2}"

    # 7. Market sell all DOGE
    print(f"\nMarket SELL {doge_held} DOGE...")
    sell_order = spot.place_order("DOGE/USDT", "sell", "market", doge_held)
    print(f"Sell order: {sell_order}")

    sell_status = spot.get_order(sell_order["order_id"], "DOGE/USDT")
    print(f"Sell status: {sell_status}")

    balance3 = spot.get_balance()
    print(f"Final balance: {balance3}")

    print("\n✓ Spot tests passed")


def test_futures(futures: KuCoinClient):
    print("\n=== FUTURES ===")

    # Balance
    balance = futures.get_balance()
    print(f"Futures balance: {balance}")

    usdt = balance.get("USDT", {}).get("free", 0)
    if usdt < 1.0:
        print(f"⚠ Futures USDT balance too low ({usdt:.6f}) — skipping futures order test")
        print("  (Transfer funds from spot to futures account on KuCoin to enable)")
        return

    # Ticker
    ticker = futures.get_ticker("DOGE/USDT:USDT")
    print(f"DOGE/USDT:USDT last={ticker['last']}")

    # Open positions before
    positions = futures.get_positions()
    print(f"Open positions before: {positions}")

    # Place minimum long (1 contract), isolated margin mode
    print("\nOpen long 1 contract DOGE/USDT:USDT...")
    open_order = futures.place_order(
        "DOGE/USDT:USDT", "buy", "market", 1,
        params={"marginMode": "isolated"},
    )
    print(f"Open order: {open_order}")

    # Query position
    positions = futures.get_positions()
    print(f"Open positions after: {positions}")

    # Close position (sell 1 contract)
    print("\nClose position (sell 1 contract)...")
    close_order = futures.place_order("DOGE/USDT:USDT", "sell", "market", 1)
    print(f"Close order: {close_order}")

    positions = futures.get_positions()
    print(f"Open positions final: {positions}")

    print("\n✓ Futures tests passed")


def main():
    cfg = load_config()
    spot = KuCoinClient("kucoin", "spot", cfg)
    futures = KuCoinClient("kucoin", "futures", cfg)

    test_spot(spot)
    test_futures(futures)

    print("\n✓ All extended tests passed")


if __name__ == "__main__":
    main()
