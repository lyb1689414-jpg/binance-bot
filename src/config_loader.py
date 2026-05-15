# -*- coding: utf-8 -*-
"""
配置加载模块
读取 config.yaml 并校验必填项，提供默认值
"""
import os
import sys
import yaml

# Windows 控制台 UTF-8 支持
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 默认配置文件路径
CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")


def load_config(path: str = None, strict: bool = False) -> dict:
    """加载并校验配置文件

    strict=False: 只检查结构和格式（setup 时用）
    strict=True:  还检查 API Key 等真实值（运行交易时用）
    """
    path = path or CONFIG_PATH

    if not os.path.exists(path):
        raise FileNotFoundError(f"配置文件不存在: {path}\n请先创建 config.yaml（参考 docs/04-配置说明.md）")

    with open(path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    if config is None:
        raise ValueError("配置文件为空，请填入有效配置")

    _validate(config, strict=strict)
    _set_defaults(config)
    return config


def _validate(config: dict, strict: bool = False):
    """校验配置结构（strict 模式还检查 API 密钥等敏感值是否真实填写）"""
    errors = []
    warnings = []

    # 币安配置
    binance = config.get("binance", {})
    if not binance:
        errors.append("缺少 [binance] 配置节")
    else:
        api_key = binance.get("api_key", "")
        api_secret = binance.get("api_secret", "")
        if strict:
            if not api_key or api_key == "你的API_KEY":
                errors.append("binance.api_key 未设置，请填入你的币安 API Key")
            if not api_secret or api_secret == "你的API_SECRET":
                errors.append("binance.api_secret 未设置，请填入你的币安 API Secret")
        else:
            if not api_key or api_key == "你的API_KEY":
                warnings.append("binance.api_key 还是默认值，连接币安前请填入真实 Key")
            if not api_secret or api_secret == "你的API_SECRET":
                warnings.append("binance.api_secret 还是默认值，连接币安前请填入真实 Secret")

    # 交易配置
    if "trading" not in config:
        errors.append("缺少 [trading] 配置节")

    # 策略配置
    if "strategy" not in config:
        errors.append("缺少 [strategy] 配置节")
    else:
        if not config["strategy"].get("name"):
            errors.append("strategy.name 未设置")

    # 飞书配置
    feishu = config.get("feishu", {})
    if not feishu:
        errors.append("缺少 [feishu] 配置节")
    else:
        url = feishu.get("webhook_url", "")
        if strict:
            if not url or "xxxxx" in url:
                errors.append("feishu.webhook_url 未设置，请填入你的飞书 Webhook 地址")
        else:
            if not url or "xxxxx" in url:
                warnings.append("feishu.webhook_url 还是默认值，接收通知前请填入真实地址")

    if warnings:
        print("  [WARN] 提醒:")
        for w in warnings:
            print(f"    - {w}")

    if errors:
        raise ValueError("配置校验失败:\n  - " + "\n  - ".join(errors))


def _set_defaults(config: dict):
    """为可选字段填充默认值"""
    config.setdefault("trading", {})
    config["trading"].setdefault("symbols", "ALL")
    config["trading"].setdefault("kline_interval", "15m")
    config["trading"].setdefault("position_size", 100)
    config["trading"].setdefault("leverage", 1)

    config.setdefault("risk", {})
    config["risk"].setdefault("stop_loss_pct", 0.05)
    config["risk"].setdefault("take_profit_pct", 0.10)
    config["risk"].setdefault("max_positions", 5)

    config["strategy"].setdefault("params", {})

    config.setdefault("feishu", {})
    config["feishu"].setdefault("notify_on_signal", True)
    config["feishu"].setdefault("notify_on_trade", True)
    config["feishu"].setdefault("notify_on_sl_tp", True)

    config.setdefault("schedule", {})
    config["schedule"].setdefault("check_interval_minutes", 1)
