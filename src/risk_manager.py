# -*- coding: utf-8 -*-
"""
风险控制模块
监控持仓盈亏，触发止损止盈自动平仓
"""
import sys
import ccxt

from .trade_executor import close_market_order, get_open_positions, get_position_for_symbol
from .trade_recorder import get_open_positions as get_db_open_positions
from .trade_recorder import update_trade_exit
from .notification import send_trade_close_notification
from .data_fetcher import fetch_klines

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _get_current_price(client: ccxt.Exchange, symbol: str) -> float | None:
    """获取当前价格（用最新 1m K 线收盘价）"""
    try:
        ohlcv = client.fetch_ohlcv(symbol, "1m", limit=1)
        if ohlcv and len(ohlcv) > 0:
            return float(ohlcv[0][4])
    except Exception as e:
        print(f"  [WARN] 获取价格失败 {symbol}: {e}")
    return None


def _calc_pnl_pct(entry_price: float, current_price: float, side: str) -> float:
    """计算持仓盈亏百分比"""
    if side == "long":
        return (current_price - entry_price) / entry_price
    else:
        return (entry_price - current_price) / entry_price


def check_position_risk(entry_price: float, current_price: float,
                        side: str, config: dict) -> str | None:
    """检查单个持仓是否触发止损或止盈

    返回: "stop_loss" / "take_profit" / None
    """
    sl_pct = config["risk"]["stop_loss_pct"]
    tp_pct = config["risk"]["take_profit_pct"]
    pnl_pct = _calc_pnl_pct(entry_price, current_price, side)

    if pnl_pct <= -sl_pct:
        return "stop_loss"
    if pnl_pct >= tp_pct:
        return "take_profit"
    return None


def monitor_positions(client: ccxt.Exchange, config: dict) -> list[dict]:
    """监控所有持仓，触发止损止盈后自动平仓

    返回本次平仓列表: [{symbol, reason, pnl, ...}, ...]
    """
    webhook = config["feishu"].get("webhook_url", "")
    has_feishu = webhook and "xxxxx" not in webhook

    # 从数据库获取开仓记录（有 entry_price）
    db_positions = get_db_open_positions()
    if not db_positions:
        return []

    # 从交易所获取当前持仓
    exchange_positions = get_open_positions(client)
    exchange_map = {p["symbol"]: p for p in exchange_positions if float(p.get("contracts", 0)) != 0}

    closed = []

    for db_pos in db_positions:
        symbol = db_pos["symbol"]
        side = db_pos["side"]
        entry_price = db_pos["entry_price"]
        trade_id = db_pos["id"]

        # 检查交易所是否还有该持仓
        if symbol not in exchange_map:
            continue

        # 获取当前价格
        current_price = _get_current_price(client, symbol)
        if current_price is None:
            continue

        # 检查风险
        action = check_position_risk(entry_price, current_price, side, config)
        if action is None:
            continue

        # 计算盈亏展示
        pnl_pct = _calc_pnl_pct(entry_price, current_price, side)

        # 获取持仓数量
        exchange_pos = exchange_map[symbol]
        pos_qty = abs(float(exchange_pos.get("contracts", 0)))
        if pos_qty <= 0:
            continue

        # 执行平仓
        print(f"  [{action.upper()}] {symbol} 盈亏={pnl_pct*100:.2f}% 触发平仓...")
        result = close_market_order(client, symbol, side, pos_qty)

        if result is None:
            print(f"  [FAIL] {symbol} {action} 平仓失败")
            continue

        # 更新数据库
        update_trade_exit(trade_id, result["exit_price"], action)

        # 飞书通知
        if has_feishu:
            send_trade_close_notification(
                webhook_url=webhook,
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                exit_price=result["exit_price"],
                pnl=round(pnl_pct * entry_price * pos_qty, 4),
                pnl_pct=pnl_pct,
                reason=action,
            )

        closed.append({
            "symbol": symbol,
            "side": side,
            "entry_price": entry_price,
            "exit_price": result["exit_price"],
            "pnl_pct": pnl_pct,
            "reason": action,
        })

    return closed
