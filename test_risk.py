# -*- coding: utf-8 -*-
"""
风控测试脚本
开一笔小单，验证止损止盈监控逻辑
"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(__file__))

from src.config_loader import load_config
from src.binance_client import create_client, test_connection, init_markets_cache
from src.trade_executor import open_market_order, close_market_order, get_open_positions
from src.trade_recorder import add_trade, update_trade_exit, get_open_positions as get_db_open
from src.risk_manager import check_position_risk, monitor_positions
from src.notification import send_trade_open_notification, send_trade_close_notification


def main():
    print("=" * 60)
    print("  风控测试（止损止盈验证）")
    print("=" * 60)

    config = load_config(strict=False)

    if not config["binance"].get("testnet", True):
        print("\n  [FAIL] 必须在测试网模式下运行！")
        sys.exit(1)

    sl_pct = config["risk"]["stop_loss_pct"]
    tp_pct = config["risk"]["take_profit_pct"]
    print(f"\n  止损: {sl_pct*100}% | 止盈: {tp_pct*100}%")

    # 连接
    print("\n[1] 连接币安测试网...")
    client = create_client(config)
    if not test_connection(client):
        sys.exit(1)
    init_markets_cache(client)

    symbol = "BTC/USDT:USDT"
    amount = config["trading"]["position_size"]
    leverage = config["trading"]["leverage"]
    webhook = config["feishu"].get("webhook_url", "")
    has_feishu = webhook and "xxxxx" not in webhook

    # 先平掉已有 BTC 持仓
    print("\n[2] 清理已有持仓...")
    positions = get_open_positions(client)
    for p in positions:
        if p["symbol"] == symbol:
            side = "long" if float(p.get("contracts", 0)) > 0 else "short"
            qty = abs(float(p.get("contracts", 0)))
            close_market_order(client, symbol, side, qty)
            time.sleep(2)

    # 开仓
    print(f"\n[3] 开仓测试 (BTC 做多, {amount} USDT)...")
    result = open_market_order(client, symbol, "buy", amount, leverage)
    if not result:
        print("  [FAIL] 开仓失败")
        sys.exit(1)

    trade_id = add_trade(
        symbol=result["symbol"],
        side=result["side"],
        entry_price=result["entry_price"],
        quantity=result["quantity"],
        strategy=config["strategy"]["name"],
    )

    if has_feishu:
        send_trade_open_notification(webhook, result["symbol"], result["side"],
                                     result["entry_price"], result["quantity"],
                                     amount, config["strategy"]["name"])

    entry_price = result["entry_price"]
    sl_price = entry_price * (1 - sl_pct)
    tp_price = entry_price * (1 + tp_pct)
    print(f"  开仓价: {entry_price}")
    print(f"  止损价: {sl_price:.2f} (跌 {sl_pct*100}%)")
    print(f"  止盈价: {tp_price:.2f} (涨 {tp_pct*100}%)")

    # 监控几次，展示盈亏变化
    print(f"\n[4] 监控盈亏（每 3 秒一次，共 3 次）...")
    for i in range(3):
        db_positions = get_db_open()
        if db_positions:
            pos = db_positions[0]
            from src.risk_manager import _get_current_price, _calc_pnl_pct
            current = _get_current_price(client, symbol)
            if current:
                pnl_pct = _calc_pnl_pct(pos["entry_price"], current, pos["side"])
                tag = ""
                action = check_position_risk(pos["entry_price"], current, pos["side"], config)
                if action == "stop_loss":
                    tag = "[STOP LOSS]"
                elif action == "take_profit":
                    tag = "[TAKE PROFIT]"
                print(f"  [{i+1}] 当前价={current} | 盈亏={pnl_pct*100:.2f}% {tag}")
        time.sleep(3)

    # 运行正式风控监控
    print(f"\n[5] 运行风控监控...")
    closed = monitor_positions(client, config)
    if closed:
        print(f"  已触发平仓: {len(closed)} 笔")
        for c in closed:
            print(f"    {c['symbol']} {c['reason']} PnL={c['pnl_pct']*100:.2f}%")
    else:
        print(f"  未触发止损/止盈（正常）")

    # 平仓清理
    print(f"\n[6] 清理测试持仓...")
    positions = get_open_positions(client)
    for p in positions:
        if p["symbol"] == symbol:
            side = "long" if float(p.get("contracts", 0)) > 0 else "short"
            qty = abs(float(p.get("contracts", 0)))
            close_result = close_market_order(client, symbol, side, qty)
            if close_result:
                update_trade_exit(trade_id, close_result["exit_price"], "signal")
                print(f"  已平仓 @ {close_result['exit_price']}")

    print("\n" + "=" * 60)
    print(f"  [OK] 风控测试完成")
    print(f"  止损价={sl_price:.2f} | 止盈价={tp_price:.2f}")
    print(f"  当前价格若触及这些价位，将自动平仓")
    print("=" * 60)


if __name__ == "__main__":
    main()
