# -*- coding: utf-8 -*-
"""
统计报表模块
读取 SQLite 数据库，生成交易统计和 CSV 导出
"""
import csv
import os
import sys
from datetime import datetime

from .trade_recorder import get_connection

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _fetch_all_trades() -> list[dict]:
    """获取所有已完成的交易"""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM trades WHERE exit_price IS NOT NULL ORDER BY exit_time"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _format_pnl(value: float | None) -> str:
    if value is None:
        return "N/A"
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.4f}"


def print_summary():
    """打印交易汇总统计"""
    trades = _fetch_all_trades()
    if not trades:
        print("暂无交易记录")
        return

    total = len(trades)
    wins = [t for t in trades if (t["pnl"] or 0) > 0]
    losses = [t for t in trades if (t["pnl"] or 0) < 0]
    win_rate = len(wins) / total * 100 if total > 0 else 0

    total_pnl = sum(t["pnl"] or 0 for t in trades)
    total_volume = sum(t["entry_price"] * t["quantity"] for t in trades)

    # 盈亏比
    avg_win = sum(t["pnl"] or 0 for t in wins) / len(wins) if wins else 0
    avg_loss = sum(t["pnl"] or 0 for t in losses) / len(losses) if losses else 0

    # 最大连续亏损（简单近似）
    max_consecutive_losses = 0
    current_streak = 0
    for t in trades:
        if (t["pnl"] or 0) < 0:
            current_streak += 1
            max_consecutive_losses = max(max_consecutive_losses, current_streak)
        else:
            current_streak = 0

    print("=" * 55)
    print("  交易统计报表")
    print("=" * 55)
    print(f"  交易总数:       {total}")
    print(f"  盈利次数:       {len(wins)}")
    print(f"  亏损次数:       {len(losses)}")
    print(f"  胜率:           {win_rate:.1f}%")
    print(f"  总盈亏:         {_format_pnl(total_pnl)} USDT")
    print(f"  总交易额:       {total_volume:.2f} USDT")
    if wins and losses:
        print(f"  平均盈利:       {_format_pnl(avg_win)} USDT")
        print(f"  平均亏损:       {_format_pnl(avg_loss)} USDT")
        profit_factor = abs(avg_win / avg_loss) if avg_loss != 0 else float("inf")
        print(f"  盈亏比:         {profit_factor:.2f}")
    print(f"  最大连续亏损:   {max_consecutive_losses} 次")

    # 时间范围
    first_time = trades[0]["exit_time"] or trades[0]["entry_time"]
    last_time = trades[-1]["exit_time"] or trades[-1]["entry_time"]
    print(f"  时间范围:       {first_time[:10]} ~ {last_time[:10]}")

    # 按退出原因统计
    print(f"\n  按平仓原因:")
    reasons = {}
    for t in trades:
        r = t["exit_reason"] or "unknown"
        reasons[r] = reasons.get(r, 0) + 1
    for reason, count in sorted(reasons.items()):
        print(f"    {reason}: {count} 次")


def print_by_symbol():
    """按币种分组统计"""
    trades = _fetch_all_trades()
    if not trades:
        return

    by_symbol = {}
    for t in trades:
        sym = t["symbol"]
        if sym not in by_symbol:
            by_symbol[sym] = {"count": 0, "pnl": 0, "wins": 0}
        by_symbol[sym]["count"] += 1
        by_symbol[sym]["pnl"] += (t["pnl"] or 0)
        if (t["pnl"] or 0) > 0:
            by_symbol[sym]["wins"] += 1

    print(f"\n  按币种统计:")
    print(f"  {'币种':<30} {'交易数':>6} {'盈利':>6} {'总盈亏':>12} {'胜率':>8}")
    print(f"  {'-'*62}")
    for sym, stats in sorted(by_symbol.items(), key=lambda x: x[1]["pnl"], reverse=True):
        wr = stats["wins"] / stats["count"] * 100 if stats["count"] > 0 else 0
        print(f"  {sym:<30} {stats['count']:>6} {stats['wins']:>6} {_format_pnl(stats['pnl']):>12} {wr:>7.1f}%")


def export_csv(filepath: str = None):
    """导出交易记录到 CSV"""
    if filepath is None:
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        filepath = os.path.join(desktop, "trades_export.csv")

    trades = _fetch_all_trades()
    if not trades:
        print("暂无交易记录可导出")
        return

    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "id", "symbol", "side", "entry_price", "exit_price",
            "quantity", "pnl", "pnl_pct", "entry_time", "exit_time",
            "exit_reason", "strategy",
        ])
        writer.writeheader()
        writer.writerows(trades)

    print(f"  [OK] 已导出 {len(trades)} 条记录到: {filepath}")


def print_recent(limit: int = 10):
    """打印最近的交易明细"""
    trades = _fetch_all_trades()
    if not trades:
        print("暂无交易记录")
        return

    print(f"\n  最近 {min(limit, len(trades))} 笔交易:")
    print(f"  {'时间':<22} {'币种':<22} {'方向':>5} {'开仓':>12} {'平仓':>12} {'盈亏':>10}")
    print(f"  {'-'*83}")
    for t in trades[-limit:]:
        exit_time = (t["exit_time"] or "")[:19]
        pnl_str = _format_pnl(t["pnl"])
        print(f"  {exit_time:<22} {t['symbol']:<22} {t['side']:>5} {t['entry_price']:>12.2f} {t['exit_price'] or 0:>12.2f} {pnl_str:>10}")


def run_full_report():
    """生成完整报表（汇总 + 币种 + 明细）"""
    print_summary()
    print_by_symbol()
    print_recent()
    print()
