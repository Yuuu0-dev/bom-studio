# -*- coding: utf-8 -*-
"""pywebview 窗口与生命周期。

选 pywebview 而非 eel：原生窗口 + JS↔Python 桥直连 Service，无需自启 HTTP
服务；Web resources 随 PyInstaller 一起打包（add-data）。
GUI 组件缺失时 main.py 会提示使用 CLI/拖入 .bat，交付不阻塞。
"""

from __future__ import annotations

import sys
from pathlib import Path
from app.errors import AppError, ErrorCode
from app.logging_conf import get_logger
from app.ui.api import JsApi
from app.version import APP_TITLE

logger = get_logger("webview_app")


def resource_path(relative: str) -> str:
    """兼容源码运行与 PyInstaller onefile 的资源路径。"""
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        return str(Path(bundled) / relative)
    return str(Path(__file__).resolve().parent / relative)


def create_api() -> JsApi:
    """构造 JS 桥对象。"""
    return JsApi()


def run() -> int:
    """启动 WebView 主窗口；返回进程退出码。"""
    try:
        import webview
    except Exception as exc:  # noqa: BLE001
        logger.warning("webview_import_failed")
        raise AppError(
            ErrorCode.E5001_EXPORT_WRITE_FAILED,
            detail={"stage": "webview_unavailable"},
        ) from exc

    index = Path(resource_path("web/index.html"))
    if not index.is_file():
        raise AppError(ErrorCode.E0001_FILE_NOT_FOUND, detail={"stage": "web_resources"})

    api = JsApi()
    try:
        webview.create_window(
            APP_TITLE,
            url=str(index),
            js_api=api,
            width=1120,
            height=780,
            min_size=(900, 620),
            text_select=True,
            confirm_close=False,
        )
        webview.start(debug=False)
    except Exception as exc:  # noqa: BLE001
        logger.exception("webview_start_failed")
        raise AppError(
            ErrorCode.E5001_EXPORT_WRITE_FAILED,
            detail={"stage": "webview_start"},
        ) from exc
    return 0
