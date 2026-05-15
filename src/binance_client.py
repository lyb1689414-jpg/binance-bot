# -*- coding: utf-8 -*-
"""
币安 API 客户端
封装 ccxt，处理测试网/实盘切换和连接
"""
import sys
import ccxt

# Windows 控制台 UTF-8 支持
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# 币安合约测试网 API 地址（按版本区分）
TESTNET_FAPI_V1 = "https://testnet.binancefuture.com/fapi/v1"
TESTNET_FAPI_V2 = "https://testnet.binancefuture.com/fapi/v2"
TESTNET_FAPI_V3 = "https://testnet.binancefuture.com/fapi/v3"


def create_client(config: dict) -> ccxt.Exchange:
    """根据配置创建币安合约客户端（支持测试网/实盘切换）"""
    binance_cfg = config["binance"]
    api_key = binance_cfg["api_key"]
    api_secret = binance_cfg["api_secret"]
    testnet = binance_cfg.get("testnet", True)

    base_options = {"defaultType": "future"}

    if testnet:
        # 测试网：覆写 fapi 地址（ccxt sandbox 对合约已弃用，需手动设 URL）
        client = ccxt.binanceusdm({
            "apiKey": api_key,
            "secret": api_secret,
            "options": base_options,
        })
        # 按版本映射到测试网对应版本
        api_urls = client.urls["api"]
        for key in list(api_urls.keys()):
            if key.endswith("V3"):
                api_urls[key] = TESTNET_FAPI_V3
            elif key.endswith("V2"):
                api_urls[key] = TESTNET_FAPI_V2
            elif "fapi" in key:
                api_urls[key] = TESTNET_FAPI_V1
        print(f"  币安合约测试网")
    else:
        client = ccxt.binanceusdm({
            "apiKey": api_key,
            "secret": api_secret,
            "options": base_options,
        })
        print(f"  [WARN] 实盘模式！交易涉及真实资金！")

    return client


def init_markets_cache(client: ccxt.Exchange):
    """预加载市场数据缓存，避免后续操作触发 SAPI 请求（国内被墙）"""
    if not client.markets or not client.currencies:
        markets = client.fetch_markets()
        client.markets = {m["symbol"]: m for m in markets}
        client.markets_by_id = {}
        for m in markets:
            mid = m["id"]
            if mid not in client.markets_by_id:
                client.markets_by_id[mid] = []
            client.markets_by_id[mid].append(m)
        client.currencies = {}
        print(f"  [OK] 市场数据已缓存 ({len(markets)} 个)")


def test_connection(client: ccxt.Exchange) -> bool:
    """测试连接是否成功：获取服务器时间"""
    try:
        server_time = client.fetch_time()
        print(f"  [OK] 连接成功，服务器时间: {server_time}")
        return True
    except Exception as e:
        print(f"  [FAIL] 连接失败: {e}")
        return False
