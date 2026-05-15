# -*- coding: utf-8 -*-
"""
连通性测试脚本（只读，不下单）
验证能否连上币安测试网并获取数据
"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from src.config_loader import load_config
from src.binance_client import create_client, test_connection
from src.data_fetcher import get_all_symbols, fetch_klines, fetch_latest_price


def main():
    print("=" * 50)
    print("  币安测试网 — 连通性测试（只读）")
    print("=" * 50)

    # 1. 加载配置
    print("\n[1] 加载配置...")
    try:
        config = load_config(strict=False)
        # 对连接测试，只检查币安 API Key 是否已填写
        api_key = config["binance"].get("api_key", "")
        api_secret = config["binance"].get("api_secret", "")
        if not api_key or api_key == "你的API_KEY":
            print("  [FAIL] binance.api_key 未设置，请在 config.yaml 中填入测试网 API Key")
            sys.exit(1)
        if not api_secret or api_secret == "你的API_SECRET":
            print("  [FAIL] binance.api_secret 未设置，请在 config.yaml 中填入测试网 API Secret")
            sys.exit(1)
        print("  [OK] 配置文件已加载")
    except Exception as e:
        print(f"  [FAIL] {e}")
        sys.exit(1)

    # 2. 创建客户端并连接
    print("\n[2] 连接币安...")
    client = create_client(config)
    if not test_connection(client):
        print("\n  请检查:")
        print("  1. API Key 是否正确（测试网专用 Key）")
        print("  2. 是否在 https://testnet.binancefuture.com/ 注册")
        print("  3. 网络是否需要代理")
        sys.exit(1)

    # 3. 获取币种列表
    print("\n[3] 获取币种列表...")
    symbols = get_all_symbols(client)

    # 4. 展示前 10 个币种
    print(f"\n  前 10 个币种:")
    for s in symbols[:10]:
        print(f"    - {s}")

    # 5. 获取 BTC/USDT 和 ETH/USDT 最新价格
    print("\n[4] 获取行情示例...")
    for test_symbol in ["BTC/USDT:USDT", "ETH/USDT:USDT"]:
        try:
            price = fetch_latest_price(client, test_symbol)
            print(f"  {test_symbol}: {price}")
        except Exception as e:
            print(f"  {test_symbol}: 获取失败 - {e}")

    # 6. 获取 BTC K 线数据
    print("\n[5] 获取 BTC/USDT 15分钟 K线（最近 5 根）...")
    try:
        df = fetch_klines(client, "BTC/USDT:USDT", interval="15m", limit=5)
        print(df[["open", "high", "low", "close", "volume"]].to_string())
    except Exception as e:
        print(f"  [FAIL] {e}")

    print("\n" + "=" * 50)
    print("  [OK] 连通性测试通过！")
    print("=" * 50)


if __name__ == "__main__":
    main()
