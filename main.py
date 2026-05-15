# -*- coding: utf-8 -*-
"""
币安自动交易机器人 — 主程序
python main.py 启动，Ctrl+C 安全退出
"""
import sys
import os
import time
import signal
import traceback

sys.path.insert(0, os.path.dirname(__file__))

from src.config_loader import load_config
from src.binance_client import create_client, test_connection, init_markets_cache
from src.data_fetcher import get_all_symbols
from src.signal_engine import run_signal_scan
from src.trade_executor import (
    open_market_order, close_market_order,
    get_open_positions, get_position_for_symbol,
)
from src.trade_recorder import add_trade, update_trade_exit, get_open_positions as get_db_open
from src.risk_manager import monitor_positions
from src.notification import (
    send_startup_notification, send_trade_open_notification,
    send_trade_close_notification, send_error_notification,
    send_signal_notification,
)

# 全局退出标志
_shutdown = False


def _on_shutdown(sig, frame):
    global _shutdown
    print("\n  收到退出信号，安全关闭中...")
    _shutdown = True


def main():
    global _shutdown

    print("=" * 55)
    print("  币安自动交易机器人")
    print("=" * 55)

    # ── 加载配置 ──
    print("\n[启动] 加载配置...")
    try:
        config = load_config(strict=True)
    except Exception as e:
        print(f"  [FAIL] 配置校验失败: {e}")
        print(f"  请先编辑 config.yaml")
        sys.exit(1)

    testnet = config["binance"]["testnet"]
    symbol_filter = config["trading"]["symbols"]
    interval = config["trading"]["kline_interval"]
    check_minutes = config["schedule"]["check_interval_minutes"]
    max_pos = config["risk"]["max_positions"]
    strategy_name = config["strategy"]["name"]

    print(f"  模式: {'测试网' if testnet else '实盘'}")
    print(f"  策略: {strategy_name} | 周期: {interval} | 仓位: {config['trading']['position_size']} USDT")
    print(f"  轮询间隔: {check_minutes} 分钟 | 最大持仓: {max_pos}")
    if not testnet:
        print(f"  [WARN] 实盘模式！")

    # ── 连接 ──
    print("\n[启动] 连接币安...")
    client = create_client(config)
    if not test_connection(client):
        sys.exit(1)
    init_markets_cache(client)

    # ── 加载策略 ──
    print("\n[启动] 加载策略...")
    try:
        strategy_module = __import__(f"src.strategy.{strategy_name}", fromlist=[strategy_name])
        strategy_class = getattr(strategy_module, _find_strategy_class(strategy_name))
        strategy = strategy_class(config["strategy"].get("params", {}))
        print(f"  [OK] {strategy_class.__name__} 已加载 (最少需 {strategy.get_min_candles()} 根K线)")
    except Exception as e:
        print(f"  [FAIL] 策略加载失败: {e}")
        sys.exit(1)

    # ── 获取币种列表 ──
    print("\n[启动] 获取币种列表...")
    all_symbols = get_all_symbols(client)
    if symbol_filter != "ALL":
        all_symbols = [s for s in all_symbols if s in symbol_filter]
    print(f"  交易范围: {len(all_symbols)} 个币种")

    # ── 飞书启动通知 ──
    webhook = config["feishu"].get("webhook_url", "")
    has_feishu = webhook and "xxxxx" not in webhook
    if has_feishu:
        try:
            send_startup_notification(webhook, config)
        except Exception:
            pass

    # ── 注册退出信号 ──
    signal.signal(signal.SIGINT, _on_shutdown)
    signal.signal(signal.SIGTERM, _on_shutdown)

    # ═══════════════════════════════════════
    #  主循环
    # ═══════════════════════════════════════
    cycle = 0
    print("\n" + "=" * 55)
    print("  开始运行（Ctrl+C 退出）")
    print("=" * 55)

    while not _shutdown:
        cycle += 1
        cycle_start = time.time()
        print(f"\n{'─' * 40}")
        print(f"  第 {cycle} 轮 | {_now_str()}")
        print(f"{'─' * 40}")

        try:
            # ── 1. 扫描信号 ──
            print(f"  [1/4] 扫描信号...")
            signals = run_signal_scan(client, all_symbols, strategy, config)

            buy_signals = [s for s in signals if s["signal"] == "buy"]
            sell_signals = [s for s in signals if s["signal"] == "sell"]
            print(f"  买入信号: {len(buy_signals)} | 卖出信号: {len(sell_signals)}")

            # ── 2. 执行交易 ──
            print(f"  [2/4] 执行交易...")
            trades_opened = 0

            for s in buy_signals:
                if _shutdown:
                    break
                symbol = s["symbol"]
                # 检查是否已有持仓
                if get_position_for_symbol(client, symbol):
                    continue
                # 检查最大持仓限制
                positions = get_open_positions(client)
                if len(positions) >= max_pos:
                    print(f"  [SKIP] 已达最大持仓 {max_pos}")
                    break

                result = open_market_order(client, symbol, "buy",
                                           config["trading"]["position_size"],
                                           config["trading"]["leverage"])
                if result:
                    trade_id = add_trade(symbol, "long", result["entry_price"],
                                         result["quantity"], strategy_name)
                    if has_feishu and config["feishu"].get("notify_on_trade", True):
                        send_trade_open_notification(
                            webhook, symbol, "long", result["entry_price"],
                            result["quantity"], config["trading"]["position_size"],
                            strategy_name,
                        )
                    trades_opened += 1

            # 卖出信号 → 平多仓
            for s in sell_signals:
                if _shutdown:
                    break
                symbol = s["symbol"]
                pos = get_position_for_symbol(client, symbol)
                if pos is None:
                    continue
                side = "long" if float(pos.get("contracts", 0)) > 0 else "short"
                qty = abs(float(pos.get("contracts", 0)))
                if qty <= 0:
                    continue

                result = close_market_order(client, symbol, side, qty)
                if result:
                    # 更新数据库
                    db_positions = get_db_open()
                    for dp in db_positions:
                        if dp["symbol"] == symbol:
                            update_trade_exit(dp["id"], result["exit_price"], "signal")
                            # 飞书通知
                            if has_feishu and config["feishu"].get("notify_on_trade", True):
                                # 计算盈亏
                                pnl = (result["exit_price"] - dp["entry_price"]) * dp["quantity"] if side == "long" else (dp["entry_price"] - result["exit_price"]) * dp["quantity"]
                                pnl_pct = pnl / (dp["entry_price"] * dp["quantity"])
                                send_trade_close_notification(
                                    webhook, symbol, side,
                                    dp["entry_price"], result["exit_price"],
                                    pnl, pnl_pct, "signal",
                                )
                            break

            if trades_opened == 0:
                print(f"  无新开仓")

            # ── 3. 风控检查 ──
            print(f"  [3/4] 风控检查...")
            sl_tp_closed = monitor_positions(client, config)
            if sl_tp_closed:
                print(f"  止损/止盈平仓: {len(sl_tp_closed)} 笔")
            else:
                print(f"  未触发止损止盈")

            # ── 4. 持仓汇总 ──
            print(f"  [4/4] 持仓汇总...")
            positions = get_open_positions(client)
            print(f"  当前持仓: {len(positions)} 个")
            for p in positions[:5]:
                print(f"    {p['symbol']} | qty={p['contracts']} | PnL={p.get('unrealizedPnl', 'N/A')}")

        except Exception as e:
            print(f"  [ERROR] 本轮异常: {e}")
            traceback.print_exc()
            if has_feishu:
                try:
                    send_error_notification(webhook, str(e)[:200])
                except Exception:
                    pass

        # ── 等待下一轮 ──
        elapsed = time.time() - cycle_start
        wait_sec = max(0, check_minutes * 60 - elapsed)
        print(f"\n  本轮耗时: {elapsed:.0f}s | 等待 {wait_sec:.0f}s 进入下一轮...")

        if wait_sec > 0 and not _shutdown:
            # 分段睡眠，便于响应退出信号
            for _ in range(int(wait_sec)):
                if _shutdown:
                    break
                time.sleep(1)

    # ═══════════════════════════════════════
    #  安全退出
    # ═══════════════════════════════════════
    print("\n" + "=" * 55)
    print("  正在安全退出...")

    # 最后持仓轮询
    positions = get_open_positions(client)
    if positions:
        print(f"  当前仍有 {len(positions)} 个持仓，请关注")
        for p in positions:
            print(f"    {p['symbol']} qty={p['contracts']}")

    print("  已退出，再见。")
    print("=" * 55)


def _find_strategy_class(module_name: str) -> str:
    """根据模块名找到策略类名"""
    # 约定: ma_crossover -> MACrossoverStrategy
    parts = module_name.split("_")
    # 第一部分全大写（如 MA、RSI），其余首字母大写
    class_name = parts[0].upper()
    if len(parts) > 1:
        class_name += "".join(p.capitalize() for p in parts[1:])
    class_name += "Strategy"
    return class_name


def _now_str() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


if __name__ == "__main__":
    main()
