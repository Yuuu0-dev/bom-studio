# -*- coding: utf-8 -*-
"""CLI 通道：.bat 拖入目标与打包 exe 的 --cli 模式共用。

CLI 不 import pywebview，GUI 组件缺失时仍可完整整理导出。
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from app.core.pipeline import BomStudioService
from app.errors import AppError
from app.logging_conf import get_logger
from app.models import ProcessOptions, ProcessResult
from app.version import version_text

logger = get_logger("cli")


def _configure_stdout() -> None:
    """Windows 控制台统一 UTF-8，避免中文文案乱码。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass


def build_parser() -> argparse.ArgumentParser:
    """构造命令行解析器。"""
    parser = argparse.ArgumentParser(
        prog="BOMStudio",
        description="通用 BOM 清单整理工具（拖入/--cli 两种通道）",
    )
    parser.add_argument("--cli", dest="file", metavar="FILE", help="要整理的 xls/xlsx 文件")
    parser.add_argument("--out", dest="out", metavar="DIR", help="输出目录或输出 xlsx 路径")
    parser.add_argument("--no-formula", action="store_true", help="关闭公式增强列，只输出标准 9 列")
    parser.add_argument("--version", action="store_true", help="显示版本信息")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI 入口；返回进程退出码。"""
    _configure_stdout()
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.version:
        print(version_text())
        return 0

    if not args.file:
        parser.print_help()
        return 0

    options = ProcessOptions(formula_enhanced=not args.no_formula, output_dir=str(args.out or ""))
    service = BomStudioService(options)

    def progress(stage: str, percent: int, message: str) -> None:
        print(f"[{percent:3d}%] {message}")

    try:
        result: ProcessResult = service.process(str(args.file), progress)
        written = service.export(result, str(args.out or ""))
    except AppError as exc:
        print("处理失败：" + exc.to_user_message(), file=sys.stderr)
        logger.warning("cli_failed code=%s", exc.code.value)
        return 1
    except Exception as exc:  # noqa: BLE001
        logger.exception("cli_unexpected")
        print("处理失败：内部错误，请查看日志", file=sys.stderr)
        return 2

    stats = result.stats
    print("整理完成：主供 {main_rows} 行，替代 {alt_rows} 行，跳过签字 {skipped_signature} 行".format(**stats))
    print("分段数：{segments}，提示数：{warnings}".format(**stats))
    for item in result.warnings:
        print("提示 [{code}] {message}".format(**item))
    print("已导出：" + written)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
