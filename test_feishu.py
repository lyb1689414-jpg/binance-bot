# -*- coding: utf-8 -*-
"""
飞书 Webhook 快速测试
发送一条测试消息到飞书群
"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from src.config_loader import load_config
from src.notification import send_signal_notification, send_startup_notification


def main():
    print("=" * 50)
    print("  飞书 Webhook 测试")
    print("=" * 50)

    config = load_config(strict=False)
    webhook = config["feishu"].get("webhook_url", "")

    if not webhook or "xxxxx" in webhook or "hook" not in webhook:
        print("  [FAIL] 飞书 Webhook URL 未正确配置")
        print("  请在 config.yaml 的 feishu.webhook_url 中填入真实地址")
        sys.exit(1)

    print(f"  Webhook 地址: {webhook[:50]}...")

    # 测试启动通知
    print("\n  发送启动通知...")
    send_startup_notification(webhook, config)
    print("  [OK] 启动通知已发送")

    # 测试信号通知
    print("\n  发送模拟信号通知...")
    send_signal_notification(
        webhook_url=webhook,
        symbol="BTC/USDT:USDT",
        signal="buy",
        price=80601.20,
        strategy_name="ma_crossover",
        params={"short_period": 10, "long_period": 30},
    )
    print("  [OK] 模拟买入信号已发送")

    send_signal_notification(
        webhook_url=webhook,
        symbol="ETH/USDT:USDT",
        signal="sell",
        price=2254.50,
        strategy_name="ma_crossover",
        params={"short_period": 10, "long_period": 30},
    )
    print("  [OK] 模拟卖出信号已发送")

    print("\n  [OK] 飞书测试完成，请检查飞书群是否收到 3 条消息")


if __name__ == "__main__":
    main()
