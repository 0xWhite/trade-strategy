# pragma pylint: disable=missing-docstring, invalid-name, pointless-string-statement
# flake8: noqa: F401
# isort: skip_file
# --- 不要删除这些导入 ---
import numpy as np
import pandas as pd
from datetime import datetime, timedelta, timezone
from pandas import DataFrame
from typing import Optional, Union

from freqtrade.strategy import (
    IStrategy,
    Trade,
    Order,
    PairLocks,
    informative,  # @informative decorator
    # Hyperopt Parameters
    BooleanParameter,
    CategoricalParameter,
    DecimalParameter,
    IntParameter,
    RealParameter,
    # timeframe helpers
    timeframe_to_minutes,
    timeframe_to_next_date,
    timeframe_to_prev_date,
    # Strategy helper functions
    merge_informative_pair,
    stoploss_from_absolute,
    stoploss_from_open,
)

# --------------------------------
# 在此处添加您的库导入
import talib.abstract as ta
from technical import qtpylib


class EMA12ShortStrategy(IStrategy):
    """
    EMA12做空策略：
    - 在价格下穿EMA12时做空
    - 在价格上穿EMA12时平仓
    """

    # 策略接口版本
    INTERFACE_VERSION = 3

    # 此策略是否可以做空？
    can_short: bool = True

    # 为策略设计的最小投资回报率
    minimal_roi = {
        "60": 0.01,
        "30": 0.02,
        "0": 0.04,
    }

    # 为策略设计的最优止损
    stoploss = -0.10

    # 追踪止损
    trailing_stop = False

    # 策略的最优时间框架
    timeframe = "15m"

    # 仅在新K线时运行"populate_indicators()"
    process_only_new_candles = True

    # 这些值可以在配置中覆盖
    use_exit_signal = True
    exit_profit_only = False
    ignore_roi_if_entry_signal = False

    # 超参数优化参数
    ema12_period = IntParameter(low=8, high=20, default=12, space="buy", optimize=True, load=True)
    ema5_period = IntParameter(low=3, high=8, default=5, space="buy", optimize=True, load=True)

    # 策略在产生有效信号前需要的K线数量
    startup_candle_count: int = 30

    # 可选的订单类型映射
    order_types = {
        "entry": "limit",
        "exit": "limit",
        "stoploss": "market",
        "stoploss_on_exchange": False,
    }

    # 可选的订单有效时间
    order_time_in_force = {"entry": "GTC", "exit": "GTC"}

    plot_config = {
        "main_plot": {
            "ema5": {"color": "red"},
            "ema12": {"color": "blue"},
        },
        "subplots": {},
    }

    def informative_pairs(self):
        """
        定义从交易所缓存的额外信息性交易对/时间间隔组合。
        """
        return []

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        添加EMA5和EMA12指标
        """
        # EMA5 - 5周期指数移动平均线
        dataframe["ema5"] = ta.EMA(dataframe, timeperiod=self.ema5_period.value)
        
        # EMA12 - 12周期指数移动平均线
        dataframe["ema12"] = ta.EMA(dataframe, timeperiod=self.ema12_period.value)
        
        return dataframe

    def custom_stoploss(self, pair: str, trade: 'Trade', current_time: datetime,
                       current_rate: float, current_profit: float, **kwargs) -> float:
        """
        动态止损：设置为进场K线的最高价
        """
        if trade.is_short:
            # 对于做空交易，止损价格应该高于开仓价格
            # 获取进场时的K线数据来确定最高价
            dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
            
            # 找到进场时间对应的K线
            entry_time = trade.open_date_utc.replace(tzinfo=None)
            entry_candle = dataframe[dataframe['date'] <= entry_time].iloc[-1] if len(dataframe[dataframe['date'] <= entry_time]) > 0 else None
            
            if entry_candle is not None:
                # 止损价格设为进场K线的最高价
                stop_price = entry_candle['high']
                # 计算止损百分比（相对于开仓价格）
                stoploss_pct = (stop_price - trade.open_rate) / trade.open_rate
                return stoploss_pct
        
        # 如果无法获取数据，使用默认止损
        return self.stoploss

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        基于EMA5和EMA12的入场信号：
        - 价格下穿EMA12时做空
        - EMA5必须向下倾斜
        """
        # 做空信号：价格从上方下穿EMA12且EMA5向下
        dataframe.loc[
            (
                # 当前价格低于EMA12
                (dataframe["close"] < dataframe["ema12"])
                # 前一根K线价格高于EMA12（确保是下穿）
                & (dataframe["close"].shift(1) >= dataframe["ema12"].shift(1))
                # EMA5向下倾斜（当前EMA5低于前两根EMA5）
                & (dataframe["ema5"] < dataframe["ema5"].shift(1))
                & (dataframe["ema5"] < dataframe["ema5"].shift(2))
                # 确保有成交量
                & (dataframe["volume"] > 0)
            ),
            "enter_short",
        ] = 1

        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        基于EMA12的出场信号：
        - 价格上穿EMA12时平仓
        """
        # 平仓信号：价格从下方上穿EMA12
        dataframe.loc[
            (
                # 当前价格高于EMA12
                (dataframe["close"] > dataframe["ema12"])
                # 前一根K线价格低于EMA12（确保是上穿）
                & (dataframe["close"].shift(1) <= dataframe["ema12"].shift(1))
                # 确保有成交量
                & (dataframe["volume"] > 0)
            ),
            "exit_short",
        ] = 1

        return dataframe