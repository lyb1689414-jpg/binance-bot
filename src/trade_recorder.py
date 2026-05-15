"""
交易记录模块
负责 SQLite 数据库的创建和交易记录的增删改查
"""
import os
import sqlite3
from datetime import datetime, timezone


DB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
DB_PATH = os.path.join(DB_DIR, "trades.db")


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS trades (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol      TEXT    NOT NULL,
    side        TEXT    NOT NULL,
    entry_price REAL    NOT NULL,
    exit_price  REAL,
    quantity    REAL    NOT NULL,
    pnl         REAL,
    pnl_pct     REAL,
    entry_time  TEXT    NOT NULL,
    exit_time   TEXT,
    exit_reason TEXT,
    strategy    TEXT    NOT NULL
);
"""


def get_connection() -> sqlite3.Connection:
    """获取数据库连接（自动创建目录和表）"""
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    """初始化数据库：创建目录和表"""
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(CREATE_TABLE_SQL)
    conn.commit()
    conn.close()


def add_trade(symbol: str, side: str, entry_price: float, quantity: float, strategy: str) -> int:
    """记录新开仓，返回记录的 id"""
    conn = get_connection()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    cursor = conn.execute(
        """INSERT INTO trades (symbol, side, entry_price, quantity, entry_time, strategy)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (symbol, side, entry_price, quantity, now, strategy),
    )
    conn.commit()
    trade_id = cursor.lastrowid
    conn.close()
    return trade_id


def update_trade_exit(trade_id: int, exit_price: float, exit_reason: str):
    """更新平仓信息，自动计算盈亏"""
    conn = get_connection()
    row = conn.execute("SELECT * FROM trades WHERE id = ?", (trade_id,)).fetchone()
    if row is None:
        conn.close()
        raise ValueError(f"交易记录不存在: id={trade_id}")

    entry_price = row["entry_price"]
    quantity = row["quantity"]
    side = row["side"]

    if side == "long":
        pnl = (exit_price - entry_price) * quantity
    else:
        pnl = (entry_price - exit_price) * quantity

    pnl_pct = (exit_price - entry_price) / entry_price if side == "long" else (entry_price - exit_price) / entry_price

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    conn.execute(
        """UPDATE trades SET exit_price=?, pnl=?, pnl_pct=?, exit_time=?, exit_reason=?
           WHERE id=?""",
        (exit_price, round(pnl, 4), round(pnl_pct, 6), now, exit_reason, trade_id),
    )
    conn.commit()
    conn.close()


def get_open_positions() -> list[dict]:
    """获取当前所有未平仓的持仓"""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM trades WHERE exit_price IS NULL ORDER BY entry_time"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_trades(limit: int = 100) -> list[dict]:
    """获取最近的交易记录"""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM trades ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
