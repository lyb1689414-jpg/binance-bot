# -*- coding: utf-8 -*-
"""
信号测试脚本（只出信号，不下单）
验证策略能否正确检测买卖信号
"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from src.config_loader import load_config
from src.binance_client import create_client, test_connection
from src.data_fetcher import get_all_symbols
from src.signal_engine import run_signal_scan
from src.strategy.ma_crossover import MACrossoverStrategy
from src.notification import send_signal_notification, send_startup_notification


def main():
    TEST_SYMBOL_COUNT = 0  # 0 = 扫描全部币种，>0 = 只扫描前 N 个

    print("=" * 50)
    print("  信号引擎测试（只出信号，不下单）")
    print("=" * 50)

    # 1. 加载配置
    print("\n[1] 加载配置...")
    config = load_config(strict=False)
    print(f"  策略: {config['strategy']['name']}")
    print(f"  参数: {config['strategy']['params']}")

    # 2. 连接
    print("\n[2] 连接币安...")
    client = create_client(config)
    if not test_connection(client):
        sys.exit(1)

    # 3. 获取币种
    print("\n[3] 获取币种...")
    all_symbols = get_all_symbols(client)
    # 测试时只用少量
    test_symbols = all_symbols if TEST_SYMBOL_COUNT == 0 else all_symbols[:TEST_SYMBOL_COUNT]
    print(f"  测试范围: 前 {len(test_symbols)} 个币种")

    # 4. 创建策略
    print("\n[4] 创建策略...")
    params = config["strategy"].get("params", {})
    strategy = MACrossoverStrategy(params)
    print(f"  短期均线: MA{strategy.short_period}")
    print(f"  长期均线: MA{strategy.long_period}")

    # 5. 运行信号扫描
    print(f"\n[5] 扫描信号...")
    signals = run_signal_scan(client, test_symbols, strategy, config)

    # 6. 汇总
    print("\n" + "=" * 50)
    print(f"  扫描结果汇总")
    print("=" * 50)
    buy_signals = [s for s in signals if s["signal"] == "buy"]
    sell_signals = [s for s in signals if s["signal"] == "sell"]
    print(f"  总币种数:    {len(test_symbols)}")
    print(f"  金叉买入信号: {len(buy_signals)}")
    print(f"  死叉卖出信号: {len(sell_signals)}")
    print(f"  无信号:       {len(test_symbols) - len(signals)}")

    if buy_signals:
        print(f"\n  买入信号明细:")
        for s in buy_signals:
            print(f"    {s['symbol']} @ {s['price']}")
            _notify_signal(config, s)

    if sell_signals:
        print(f"\n  卖出信号明细:")
        for s in sell_signals:
            print(f"    {s['symbol']} @ {s['price']}")
            _notify_signal(config, s)

    # 7. 飞书通知汇总
    webhook = config["feishu"].get("webhook_url", "")
    if webhook and "xxxxx" not in webhook:
        print(f"\n[7] 飞书通知已发送 (共 {len(signals)} 条)")
    else:
        print(f"\n[7] 飞书 Webhook 未配置，跳过通知")

    print(f"\n  [OK] 信号测试完成")


def _notify_signal(config, s):
    """发送单个信号通知到飞书"""
    webhook = config["feishu"].get("webhook_url", "")
    if not webhook or "xxxxx" in webhook:
        return
    if not config["feishu"].get("notify_on_signal", True):
        return

    send_signal_notification(
        webhook_url=webhook,
        symbol=s["symbol"],
        signal=s["signal"],
        price=s["price"],
        strategy_name=s["strategy"],
        params=config["strategy"].get("params"),
    )


if __name__ == "__main__":
    main()
