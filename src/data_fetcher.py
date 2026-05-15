# -*- coding: utf-8 -*-
"""
数据获取模块
获取币种列表、拉取 K 线数据
"""
import sys
import ccxt
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def get_all_symbols(client: ccxt.Exchange) -> list[str]:
    """获取所有 USDT 永续合约币种"""
    print("  加载币种列表...")
    # 先检查是否已有缓存（避免重复请求）
    if not client.markets:
        # fetch_markets 只请求 fapiPublic，不会触发被墙的 SAPI
        markets = client.fetch_markets()
        # 手动填充所有缓存，防止后续操作触发 load_markets → SAPI 被墙
        client.markets = {m["symbol"]: m for m in markets}
        client.markets_by_id = {}
        for m in markets:
            mid = m["id"]
            if mid not in client.markets_by_id:
                client.markets_by_id[mid] = []
            client.markets_by_id[mid].append(m)
        client.currencies = {}  # 设为空字典，阻止 fetch_currencies() 被调用

    symbols = []
    for symbol, market in client.markets.items():
        if (market.get("linear") and
                market.get("swap") and
                market.get("settle") == "USDT" and
                market.get("active", False)):
            symbols.append(symbol)

    symbols.sort()
    print(f"  [OK] 找到 {len(symbols)} 个永续合约币种")
    return symbols


def fetch_klines(client: ccxt.Exchange, symbol: str, interval: str = "15m", limit: int = 60) -> pd.DataFrame:
    """拉取单个币种的 K 线数据，返回 DataFrame"""
    raw = client.fetch_ohlcv(symbol, timeframe=interval, limit=limit)

    df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
    df.set_index("timestamp", inplace=True)
    return df


def fetch_latest_price(client: ccxt.Exchange, symbol: str) -> float:
    """获取单个币种的最新价格"""
    ticker = client.fetch_ticker(symbol)
    return ticker["last"]


def fetch_all_klines_batch(client: ccxt.Exchange, symbols: list[str],
                           interval: str = "15m", limit: int = 60) -> dict[str, pd.DataFrame]:
    """批量拉取多个币种的 K 线数据

    返回: {symbol: DataFrame, ...}
    注意：逐个拉取约 200+ 次请求，每轮用时取决于网络
    """
    data = {}
    failed = 0

    for i, symbol in enumerate(symbols):
        try:
            df = fetch_klines(client, symbol, interval=interval, limit=limit)
            data[symbol] = df
        except Exception as e:
            failed += 1
            # 只在失败少时打印，避免刷屏
            if failed <= 5:
                print(f"  [WARN] {symbol} 拉取失败: {e}")

        # 每 50 个打印进度
        if (i + 1) % 50 == 0:
            print(f"  进度: {i + 1}/{len(symbols)}")

    print(f"  [OK] 拉取完成: {len(data)} 成功, {failed} 失败")
    return data
