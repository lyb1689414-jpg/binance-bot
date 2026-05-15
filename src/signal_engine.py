# -*- coding: utf-8 -*-
"""
信号引擎
遍历币种、拉取 K 线、运行策略，收集买卖信号
"""
import sys
import ccxt
import pandas as pd

from .data_fetcher import fetch_klines
from .strategy.base import BaseStrategy

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def run_signal_scan(client: ccxt.Exchange, symbols: list[str],
                    strategy: BaseStrategy, config: dict) -> list[dict]:
    """扫描所有币种，返回触发信号的列表

    返回: [
        {symbol, signal, price, short_ma, long_ma, strategy},
        ...
    ]
    """
    interval = config["trading"]["kline_interval"]
    strategy_name = config["strategy"]["name"]
    min_candles = strategy.get_min_candles()

    signals = []
    failed = 0

    print(f"  扫描 {len(symbols)} 个币种 (周期={interval})...")

    for i, symbol in enumerate(symbols):
        try:
            df = fetch_klines(client, symbol, interval=interval, limit=min_candles + 10)
            signal = strategy.check_signal(df)

            if signal is not None:
                price = float(df["close"].iloc[-1])
                signals.append({
                    "symbol": symbol,
                    "signal": signal,
                    "price": price,
                    "strategy": strategy_name,
                })
                tag = "金叉买入" if signal == "buy" else "死叉卖出"
                print(f"    [{len(signals)}] {symbol} {tag} @ {price}")

        except Exception as e:
            failed += 1
            if failed <= 5:
                print(f"    [WARN] {symbol} 扫描失败: {e}")

        if (i + 1) % 100 == 0:
            print(f"  进度: {i + 1}/{len(symbols)} (已发现 {len(signals)} 个信号)")

    print(f"  [OK] 扫描完成: {len(signals)} 个信号, {failed} 个失败")
    return signals
