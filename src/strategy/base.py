# -*- coding: utf-8 -*-
"""
策略基类
所有交易策略都继承此类，实现 check_signal() 方法
"""
import pandas as pd


class BaseStrategy:
    """策略基类"""

    def __init__(self, params: dict = None):
        self.params = params or {}

    def check_signal(self, df: pd.DataFrame) -> str | None:
        """检测交易信号

        参数:
            df: K线 DataFrame，包含 open, high, low, close, volume 列
        返回:
            "buy"  - 买入信号（做多）
            "sell" - 卖出信号（平多 / 做空）
            None   - 无信号
        """
        raise NotImplementedError("子类必须实现 check_signal()")

    def get_min_candles(self) -> int:
        """返回策略需要的最少 K 线数量（子类可覆盖）"""
        return 30

    @property
    def name(self) -> str:
        return self.__class__.__name__
