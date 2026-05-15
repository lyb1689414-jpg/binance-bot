# -*- coding: utf-8 -*-
"""
飞书通知模块
通过 Webhook 发送交易信号、成交、止损止盈通知
"""
import json
import requests
from datetime import datetime, timezone


# 当天已发送信号计数（防刷屏）
_signal_count_today = 0
_signal_date = ""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _send_card(webhook_url: str, title: str, color: str, content: str):
    """发送飞书卡片消息"""
    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": color,
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {"tag": "lark_md", "content": content},
                }
            ],
        },
    }
    try:
        resp = requests.post(webhook_url, json=payload, timeout=10)
        if resp.status_code != 200:
            print(f"  [WARN] 飞书通知 HTTP 错误: {resp.status_code} {resp.text[:100]}")
            return
        # 飞书 webhook 返回 code=0 表示成功
        result = resp.json()
        if result.get("code") != 0:
            print(f"  [WARN] 飞书通知 API 错误: code={result.get('code')} msg={result.get('msg', '')}")
    except Exception as e:
        print(f"  [WARN] 飞书通知异常: {e}")


def _send_text(webhook_url: str, text: str):
    """发送飞书纯文本消息（兜底）"""
    payload = {"msg_type": "text", "content": {"text": text}}
    try:
        requests.post(webhook_url, json=payload, timeout=10)
    except Exception as e:
        print(f"  [WARN] 飞书通知异常: {e}")


def send_signal_notification(webhook_url: str, symbol: str, signal: str,
                             price: float, strategy_name: str, params: dict = None):
    """发送交易信号通知（每天最多 20 条，防刷屏）"""
    global _signal_count_today, _signal_date

    today = _today()
    if _signal_date != today:
        _signal_count_today = 0
        _signal_date = today

    _signal_count_today += 1
    if _signal_count_today > 20:
        return  # 超过每日上限，跳过

    icon = "🔴 金叉买入" if signal == "buy" else "🟢 死叉卖出"
    direction = "做多" if signal == "buy" else "做空"
    now = _now()

    content = (
        f"**币种**: {symbol}\n"
        f"**信号**: {icon}\n"
        f"**方向**: {direction}\n"
        f"**当前价格**: {price} USDT\n"
        f"**策略**: {strategy_name}"
    )
    if params:
        content += f"\n**参数**: {json.dumps(params, ensure_ascii=False)}"

    content += f"\n**时间**: {now}"

    color = "red" if signal == "buy" else "green"
    title = f"📡 交易信号 #{_signal_count_today}"
    _send_card(webhook_url, title, color, content)


def send_trade_open_notification(webhook_url: str, symbol: str, side: str,
                                 price: float, quantity: float, amount: float,
                                 strategy_name: str):
    """发送开仓通知"""
    direction = "做多" if side == "long" else "做空"
    now = _now()
    content = (
        f"**币种**: {symbol}\n"
        f"**方向**: {direction}\n"
        f"**价格**: {price} USDT\n"
        f"**数量**: {quantity}\n"
        f"**金额**: {amount:.2f} USDT\n"
        f"**策略**: {strategy_name}\n"
        f"**时间**: {now}"
    )
    _send_card(webhook_url, "🚀 开仓成交", "red", content)


def send_trade_close_notification(webhook_url: str, symbol: str, side: str,
                                  entry_price: float, exit_price: float,
                                  pnl: float, pnl_pct: float, reason: str):
    """发送平仓通知"""
    direction = "做多" if side == "long" else "做空"
    reason_map = {
        "signal": "策略信号",
        "stop_loss": "止损",
        "take_profit": "止盈",
        "manual": "手动",
    }
    reason_text = reason_map.get(reason, reason)
    now = _now()

    emoji = "📊"
    title = "📊 平仓成交"
    if reason == "stop_loss":
        emoji = "🛑"
        title = "🛑 止损触发"
    elif reason == "take_profit":
        emoji = "✅"
        title = "✅ 止盈触发"

    sign = "+" if pnl >= 0 else ""
    content = (
        f"**币种**: {symbol}\n"
        f"**方向**: {direction}\n"
        f"**开仓价**: {entry_price} -> **平仓价**: {exit_price}\n"
        f"**盈亏**: {sign}{pnl:.2f} USDT ({sign}{pnl_pct*100:.2f}%)\n"
        f"**原因**: {reason_text}\n"
        f"**时间**: {now}"
    )
    _send_card(webhook_url, title, "blue", content)


def send_startup_notification(webhook_url: str, config: dict):
    """发送程序启动通知"""
    content = (
        f"**模式**: {'测试网' if config['binance']['testnet'] else '实盘'}\n"
        f"**策略**: {config['strategy']['name']}\n"
        f"**周期**: {config['trading']['kline_interval']}\n"
        f"**仓位**: {config['trading']['position_size']} USDT\n"
        f"**时间**: {_now()}"
    )
    _send_card(webhook_url, "🤖 交易机器人已启动", "blue", content)


def send_error_notification(webhook_url: str, error_msg: str):
    """发送错误通知"""
    content = f"**错误**: {error_msg}\n**时间**: {_now()}"
    _send_card(webhook_url, "⚠️ 运行异常", "yellow", content)
