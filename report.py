# -*- coding: utf-8 -*-
"""
统计报表 - 独立运行
用法: python report.py          # 查看报表
      python report.py --csv    # 导出 CSV
      python report.py --recent 20  # 查看最近 20 笔
"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from src.reporter import run_full_report, export_csv, print_recent, print_summary, print_by_symbol


def main():
    args = sys.argv[1:]

    if "--csv" in args:
        export_csv()
    elif "--recent" in args:
        try:
            idx = args.index("--recent")
            limit = int(args[idx + 1]) if idx + 1 < len(args) else 10
        except (ValueError, IndexError):
            limit = 10
        print_recent(limit)
    elif "--by-symbol" in args:
        print_by_symbol()
    else:
        run_full_report()


if __name__ == "__main__":
    main()
