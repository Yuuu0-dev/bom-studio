# -*- coding: utf-8 -*-
"""唯一入口：无参数启动 GUI，--cli/--version 走命令行。

GUI 仅在需要时延迟 import webview，保证 --cli 通道零 GUI 依赖。
"""

from __future__ import annotations

import sys
from typing import List

from app.version import version_text


def main(argv: List[str] | None = None) -> int:
    """分发入口。"""
    args = list(sys.argv[1:] if argv is None else argv)

    if "--version" in args:
        print(version_text())
        return 0

    if "--cli" in args or "--out" in args or "--no-formula" in args:
        from app.cli import main as cli_main

        return cli_main(args)

    try:
        from app.ui.webview_app import run
    except Exception as exc:  # noqa: BLE001
        print("GUI 组件不可用，请改用：python main.py --cli 文件.xls", file=sys.stderr)
        return 1

    try:
        return run()
    except Exception as exc:  # noqa: BLE001
        # AppError.to_user_message() 的语义由 UI 层处理，这里给 CLI 可读提示。
        message = getattr(exc, "to_user_message", None)
        print(
            "GUI 启动失败：" + (message() if callable(message) else "请改用命令行通道"),
            file=sys.stderr,
        )
        print("示例：python main.py --cli 材料清单.xls --out 输出目录", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
