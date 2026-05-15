# -*- coding: utf-8 -*-
"""
均线金叉死叉策略
- 短期均线上穿长期均线 → 金叉买入信号
- 短期均线下穿长期均线 → 死叉卖出信号
"""
import pandas as pd
import ta

from .base import BaseStrategy


class MACrossoverStrategy(BaseStrategy):
    """均线金叉死叉策略"""

    def __init__(self, params: dict = None):
        super().__init__(params)
        self.short_period = int(self.params.get("short_period", 10))
        self.long_period = int(self.params.get("long_period", 30))

    def get_min_candles(self) -> int:
        # 需要 long_period + 1 根 K 线才能判断交叉
        return self.long_period + 2

    def check_signal(self, df: pd.DataFrame) -> str | None:
        min_len = self.get_min_candles()
        if len(df) < min_len:
            return None

        # 计算均线
        close = df["close"]
        short_ma = ta.trend.sma_indicator(close, window=self.short_period)
        long_ma = ta.trend.sma_indicator(close, window=self.long_period)

        # 当前值和前一根的值
        curr_short = short_ma.iloc[-1]
        curr_long = long_ma.iloc[-1]
        prev_short = short_ma.iloc[-2]
        prev_long = long_ma.iloc[-2]

        # 检查是否有 NaN
        if pd.isna(curr_short) or pd.isna(curr_long) or pd.isna(prev_short) or pd.isna(prev_long):
            return None

        # 金叉：前一根短 <= 长，当前短 > 长
        if prev_short <= prev_long and curr_short > curr_long:
            return "buy"

        # 死叉：前一根短 >= 长，当前短 < 长
        if prev_short >= prev_long and curr_short < curr_long:
            return "sell"

        return None
