# -*- coding: utf-8 -*-
"""
交易测试脚本（测试网，使用模拟资金）
首次测试：BTC 小额开仓 → 立即平仓，验证完整交易链路
"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(__file__))

from src.config_loader import load_config
from src.binance_client import create_client, test_connection, init_markets_cache
from src.trade_executor import (
    open_market_order, close_market_order, get_open_positions, get_position_for_symbol
)
from src.trade_recorder import add_trade, update_trade_exit
from src.notification import (
    send_trade_open_notification, send_trade_close_notification,
    send_startup_notification
)


def main():
    print("=" * 60)
    print("  交易测试（测试网模拟盘）")
    print("=" * 60)

    config = load_config(strict=False)

    # 安全检查：必须是测试网
    if not config["binance"].get("testnet", True):
        print("\n  [FAIL] 安全拦截：交易测试必须在测试网模式下运行！")
        print("  请在 config.yaml 中确保 testnet: true")
        sys.exit(1)

    print(f"\n  模式: 测试网（模拟资金，无真实风险）")
    print(f"  交易币种: BTC/USDT:USDT")
    print(f"  金额: {config['trading']['position_size']} USDT")

    # 连接
    print("\n[1] 连接币安测试网...")
    client = create_client(config)
    if not test_connection(client):
        sys.exit(1)

    # 预加载市场缓存（避免 SAPI 请求被墙）
    init_markets_cache(client)

    # 发送启动通知
    webhook = config["feishu"].get("webhook_url", "")
    has_feishu = webhook and "xxxxx" not in webhook
    if has_feishu:
        send_startup_notification(webhook, config)

    symbol = "BTC/USDT:USDT"
    amount = config["trading"]["position_size"]
    leverage = config["trading"]["leverage"]

    # 检查现有持仓
    print("\n[2] 检查现有持仓...")
    positions = get_open_positions(client)
    print(f"  当前持仓: {len(positions)} 个")
    for p in positions:
        print(f"    {p['symbol']} {p['side']} qty={p['contracts']}")

    # 如果有 BTC 持仓，先平掉
    btc_pos = get_position_for_symbol(client, symbol)
    if btc_pos:
        print(f"\n  [WARN] BTC 已有持仓，先平仓...")
        pos_side = "long" if float(btc_pos.get("contracts", 0)) > 0 else "short"
        pos_qty = abs(float(btc_pos.get("contracts", 0)))
        result = close_market_order(client, symbol, pos_side, pos_qty)
        if result:
            print(f"  [OK] 已平仓，等待 2 秒...")
            time.sleep(2)

    # 开仓
    print(f"\n[3] BTC 市价开仓 (做多, {amount} USDT)...")
    result = open_market_order(client, symbol, "buy", amount, leverage)

    if not result:
        print("\n  [FAIL] 开仓失败，终止测试")
        sys.exit(1)

    # 记录到数据库
    trade_id = add_trade(
        symbol=result["symbol"],
        side=result["side"],
        entry_price=result["entry_price"],
        quantity=result["quantity"],
        strategy=config["strategy"]["name"],
    )
    print(f"  [OK] 已记录到数据库 id={trade_id}")

    # 飞书通知
    if has_feishu:
        send_trade_open_notification(
            webhook_url=webhook,
            symbol=result["symbol"],
            side=result["side"],
            price=result["entry_price"],
            quantity=result["quantity"],
            amount=amount,
            strategy_name=config["strategy"]["name"],
        )

    # 等 3 秒让订单成交
    print(f"\n[4] 等待 3 秒后平仓...")
    time.sleep(3)

    # 平仓
    print(f"\n[5] BTC 市价平仓...")
    close_result = close_market_order(
        client, symbol, result["side"], result["quantity"]
    )

    if not close_result:
        print("\n  [FAIL] 平仓失败，请手动处理持仓")
        print(f"  持仓信息: {symbol} qty={result['quantity']}")
        sys.exit(1)

    # 更新数据库
    update_trade_exit(trade_id, close_result["exit_price"], "signal")
    print(f"  [OK] 数据库已更新 id={trade_id}")

    # 飞书通知
    if has_feishu:
        # 计算盈亏展示用
        from src.trade_recorder import get_connection
        conn = get_connection()
        row = conn.execute("SELECT * FROM trades WHERE id=?", (trade_id,)).fetchone()
        conn.close()
        if row:
            send_trade_close_notification(
                webhook_url=webhook,
                symbol=row["symbol"],
                side=row["side"],
                entry_price=row["entry_price"],
                exit_price=row["exit_price"],
                pnl=row["pnl"] or 0,
                pnl_pct=row["pnl_pct"] or 0,
                reason="signal",
            )

    print("\n" + "=" * 60)
    print("  [OK] 交易测试完成！")
    print(f"  开仓: {result['entry_price']}, 平仓: {close_result['exit_price']}")
    print(f"  请检查飞书通知和 data/trades.db")
    print("=" * 60)


if __name__ == "__main__":
    main()
