# -*- coding: utf-8 -*-
"""
项目初始化脚本
一键完成：检查环境 → 校验配置 → 创建数据库
"""
import sys
import os

# Windows 控制台 UTF-8 支持
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    print("=" * 50)
    print("  币安自动交易机器人 - 初始化")
    print("=" * 50)

    # 1. 检查 Python 版本
    print("\n[1/4] 检查 Python 版本...")
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 9):
        print(f"  [FAIL] Python 版本过低: {version.major}.{version.minor}")
        print(f"  需要 Python 3.9 或更高版本")
        print(f"  当前版本: {sys.version}")
        sys.exit(1)
    print(f"  [OK] Python {version.major}.{version.minor}.{version.micro}")

    # 2. 检查依赖
    print("\n[2/4] 检查依赖包...")
    missing = []
    for pkg in ["yaml", "ccxt", "pandas", "requests"]:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)

    if missing:
        print(f"  [WARN] 缺少依赖: {', '.join(missing)}")
        print(f"  请运行: pip install -r requirements.txt")
    else:
        print(f"  [OK] 所有依赖已安装")

    # 3. 校验配置
    print("\n[3/4] 校验配置文件...")
    try:
        from src.config_loader import load_config
        config = load_config()
        print(f"  [OK] 配置文件校验通过")
        testnet_label = "是" if config["binance"]["testnet"] else "否（实盘！）"
        print(f"  测试网模式: {testnet_label}")
        print(f"  策略: {config['strategy']['name']}")
        print(f"  K线周期: {config['trading']['kline_interval']}")
    except Exception as e:
        print(f"  [FAIL] 配置校验失败:")
        print(f"  {e}")
        print(f"\n  请先编辑 config.yaml 填入你的配置")
        print(f"  配置说明参考: docs/04-配置说明.md")
        sys.exit(1)

    # 4. 初始化数据库
    print("\n[4/4] 初始化数据库...")
    try:
        from src.trade_recorder import init_db
        init_db()
        print(f"  [OK] 数据库已创建: data/trades.db")
    except Exception as e:
        print(f"  [FAIL] 数据库初始化失败: {e}")
        sys.exit(1)

    print("\n" + "=" * 50)
    print("  [OK] 初始化完成！可以执行 python main.py")
    print("=" * 50)


if __name__ == "__main__":
    main()
