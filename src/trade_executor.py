# -*- coding: utf-8 -*-
"""
交易执行模块
负责币安合约的开仓、平仓、持仓查询
"""
import sys
import ccxt

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def get_open_positions(client: ccxt.Exchange) -> list[dict]:
    """获取当前所有持仓（数量不为0的）"""
    try:
        positions = client.fetch_positions()
        active = [p for p in positions if float(p.get("contracts", 0)) != 0]
        return active
    except Exception as e:
        print(f"  [WARN] 获取持仓失败: {e}")
        return []


def get_position_for_symbol(client: ccxt.Exchange, symbol: str) -> dict | None:
    """获取指定币种的持仓，无持仓返回 None"""
    positions = get_open_positions(client)
    for p in positions:
        if p["symbol"] == symbol and float(p.get("contracts", 0)) != 0:
            return p
    return None


def set_leverage(client: ccxt.Exchange, symbol: str, leverage: int):
    """设置杠杆倍数"""
    try:
        client.set_leverage(leverage, symbol)
    except Exception as e:
        # 如果已经是该杠杆倍数，忽略错误
        if "leverage not modified" not in str(e).lower():
            print(f"  [WARN] 设置杠杆失败 {symbol}: {e}")


def _get_market_precision(client: ccxt.Exchange, symbol: str) -> tuple[float, float]:
    """获取该币种的数量精度和最小名义价值"""
    market = client.market(symbol)
    amount_min = market.get("limits", {}).get("amount", {}).get("min", 0) or 0
    amount_step = market.get("precision", {}).get("amount") or market.get("contractSize") or 0.001
    # 最小名义价值（币安要求每笔 >= 5 USDT）
    min_notional = 5.0
    return amount_min, amount_step, min_notional


def _round_quantity(quantity: float, step: float, min_qty: float) -> float:
    """按精度取整数量"""
    if step <= 0:
        return quantity
    precision = len(str(step).rstrip("0").split(".")[-1]) if "." in str(step) else 0
    qty = round(max(quantity, min_qty) // step * step, precision)
    return qty if qty >= min_qty else 0


def open_market_order(client: ccxt.Exchange, symbol: str, side: str,
                      amount_usdt: float, leverage: int = 1) -> dict | None:
    """市价开仓

    参数:
        side: "buy"=做多, "sell"=做空
        amount_usdt: 开仓金额（USDT）
    返回: 订单信息字典，失败返回 None
    """
    try:
        # 设置杠杆
        set_leverage(client, symbol, leverage)

        # 用最新 K 线收盘价（fetch_ticker 在测试网有 bug）
        ohlcv = client.fetch_ohlcv(symbol, "1m", limit=1)
        if not ohlcv or len(ohlcv) == 0:
            print(f"  [FAIL] {symbol} 获取价格失败")
            return None
        price = float(ohlcv[0][4])
        if price <= 0:
            print(f"  [FAIL] {symbol} 价格为0")
            return None

        # 计算数量
        quantity = amount_usdt / price
        amount_min, amount_step, min_notional = _get_market_precision(client, symbol)
        quantity = _round_quantity(quantity, amount_step, amount_min)

        if quantity <= 0:
            print(f"  [FAIL] {symbol} 计算数量为0 (金额={amount_usdt}, 价格={price})")
            return None

        # 检查最小名义价值
        if quantity * price < min_notional:
            print(f"  [FAIL] {symbol} 名义价值不足: {quantity * price:.2f} < {min_notional}")
            return None

        # 下单
        order = client.create_order(
            symbol=symbol,
            type="market",
            side=side,
            amount=quantity,
        )

        # 获取实际成交价
        avg_price = order.get("average") or order.get("price") or price
        if avg_price is None:
            avg_price = price

        print(f"  [OK] 开仓成功: {symbol} {side} qty={quantity} price~{avg_price}")

        return {
            "order_id": order.get("id", ""),
            "symbol": symbol,
            "side": "long" if side == "buy" else "short",
            "quantity": quantity,
            "entry_price": float(avg_price),
            "amount_usdt": amount_usdt,
        }

    except Exception as e:
        print(f"  [FAIL] 开仓失败 {symbol}: {e}")
        return None


def close_market_order(client: ccxt.Exchange, symbol: str, side: str,
                       quantity: float) -> dict | None:
    """市价平仓

    参数:
        side: 持仓方向 "long" 则平仓用 "sell", "short" 则用 "buy"
        quantity: 平仓数量
    """
    try:
        close_side = "sell" if side == "long" else "buy"

        # 用最新 K 线收盘价
        ohlcv = client.fetch_ohlcv(symbol, "1m", limit=1)
        if not ohlcv or len(ohlcv) == 0:
            print(f"  [FAIL] {symbol} 获取价格失败")
            return None
        price = float(ohlcv[0][4])

        # 取整数量
        amount_min, amount_step, _ = _get_market_precision(client, symbol)
        quantity = _round_quantity(quantity, amount_step, amount_min)

        if quantity <= 0:
            print(f"  [FAIL] {symbol} 平仓数量为0")
            return None

        order = client.create_order(
            symbol=symbol,
            type="market",
            side=close_side,
            amount=quantity,
            params={"reduceOnly": True},
        )

        avg_price = order.get("average") or order.get("price") or price
        if avg_price is None:
            avg_price = price

        print(f"  [OK] 平仓成功: {symbol} qty={quantity} price~{avg_price}")

        return {
            "order_id": order.get("id", ""),
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "exit_price": float(avg_price),
        }

    except Exception as e:
        print(f"  [FAIL] 平仓失败 {symbol}: {e}")
        return None


def open_trade_if_signal(client: ccxt.Exchange, symbol: str, signal: str,
                         config: dict) -> dict | None:
    """根据信号开仓（封装了检查、下单等完整流程）"""
    # 检查是否已有该币种持仓
    existing = get_position_for_symbol(client, symbol)
    if existing:
        print(f"  [SKIP] {symbol} 已有持仓，跳过")
        return None

    # 检查当前持仓数量
    positions = get_open_positions(client)
    max_pos = config["risk"].get("max_positions", 5)
    if len(positions) >= max_pos:
        print(f"  [SKIP] {symbol} 已达最大持仓数 {max_pos}")
        return None

    # 开仓方向
    side = "buy" if signal == "buy" else "sell"
    amount = config["trading"]["position_size"]
    leverage = config["trading"]["leverage"]

    return open_market_order(client, symbol, side, amount, leverage)
