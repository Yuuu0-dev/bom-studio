# -*- coding: utf-8 -*-
"""JsApi：WebView 前端与 BomStudioService 的桥接层。

所有异常都在本层转成中文文案 dict，绝不把 traceback 抛给 JS。
公开方法同时提供 snake_case 与 camelCase 别名，兼容不同 pywebview 版本
对 JS 桥方法名的暴露方式。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.pipeline import BomStudioService
from app.errors import AppError, ErrorCode
from app.logging_conf import get_logger
from app.models import ProcessOptions, ProcessResult, RowType, Side
from app.version import version_text

logger = get_logger("api")


class JsApi:
    """暴露给 JavaScript 的 API 对象。"""

    def __init__(self) -> None:
        self.options = ProcessOptions()
        self.service = BomStudioService(self.options)
        self.current_path: str = ""
        self.last_result: Optional[ProcessResult] = None
        self.status: str = "就绪"

    # ---------- 文件 ----------
    def pick_file(self) -> str:
        """打开原生文件对话框；不可用时返回空串由前端提示兜底。"""
        try:
            import webview
        except Exception as exc:  # noqa: BLE001
            logger.warning("file_dialog_unavailable")
            return ""

        try:
            selection = webview.open_file_dialog(
                title="选择 BOM 文件（xls/xlsx）",
                multiple=False,
                file_types=("Excel 文件 (*.xls;*.xlsx)", "所有文件 (*.*)"),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("file_dialog_failed")
            return ""
        if not selection:
            return ""
        path = str(selection[0] if isinstance(selection, (list, tuple)) else selection)
        self.current_path = path
        self.status = f"已选择：{Path(path).name}"
        return path

    def handle_drop(self, file_path: str) -> Dict[str, Any]:
        """HTML5 拖拽回调；路径无效时返回明确文案，前端降级为"选择文件"。"""
        path = str(file_path or "").strip().strip('"')
        if not path or not os.path.isfile(path):
            return {
                "ok": False,
                "message": "浏览器未能提供本地路径，请点击「选择文件」或使用「拖入整理.bat」",
            }
        self.current_path = path
        self.status = f"已拖入：{Path(path).name}"
        return {"ok": True, "path": path, "message": self.status}

    # ---------- 处理 ----------
    def set_options(self, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """更新选项（默认全开）。"""
        self.options = ProcessOptions.from_dict(options)
        self.service.options = self.options
        return {"ok": True, "options": self.options.to_dict()}

    def process(self, path: str = "", options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """执行整理并返回可序列化的预览、警告与统计。"""
        try:
            if options is not None:
                self.set_options(options)
            target = str(path or self.current_path or "").strip()
            if not target:
                raise AppError(ErrorCode.E0001_FILE_NOT_FOUND, detail={"stage": "api_process"})
            self.current_path = target

            def on_progress(stage: str, percent: int, message: str) -> None:
                self.status = f"{message}（{percent}%）"
                logger.info("progress stage=%s percent=%d", stage, percent)

            result = self.service.process(target, on_progress)
            self.last_result = result
            return {
                "ok": True,
                "source_path": target,
                "preview": self._preview(result),
                "warnings": result.warnings,
                "stats": result.stats,
                "message": self.status,
            }
        except AppError as exc:
            logger.warning("process_failed code=%s", exc.code.value)
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            logger.exception("process_unexpected")
            return {
                "ok": False,
                "code": "E9999",
                "message": "内部错误，请查看日志",
            }

    def export(self, output_dir: str = "") -> Dict[str, Any]:
        """导出 xlsx；未整理过时给出明确提示。"""
        try:
            if self.last_result is None:
                raise AppError(ErrorCode.E5001_EXPORT_WRITE_FAILED, detail={"stage": "no_result"})
            written = self.service.export(self.last_result, str(output_dir or ""))
            self.status = f"已导出：{Path(written).name}"
            return {"ok": True, "path": written, "message": self.status}
        except AppError as exc:
            logger.warning("export_failed code=%s", exc.code.value)
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            logger.exception("export_unexpected")
            return {"ok": False, "code": "E9999", "message": "内部错误，请查看日志"}

    def version(self) -> str:
        """返回版本串。"""
        return version_text()

    def get_status(self) -> str:
        """返回最近状态文案。"""
        return self.status

    # ---------- camelCase 别名（兼容不同 pywebview 版本） ----------
    def pickFile(self) -> str:  # noqa: N802 - JS 桥命名要求
        return self.pick_file()

    def handleDrop(self, file_path: str) -> Dict[str, Any]:  # noqa: N802
        return self.handle_drop(file_path)

    def setOptions(self, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:  # noqa: N802
        return self.set_options(options)

    def exportFile(self, output_dir: str = "") -> Dict[str, Any]:  # noqa: N802
        return self.export(output_dir)

    def getVersion(self) -> str:  # noqa: N802
        return self.version()

    def getStatus(self) -> str:  # noqa: N802
        return self.get_status()

    # ---------- 预览序列化 ----------
    @staticmethod
    def _preview(result: ProcessResult) -> List[Dict[str, Any]]:
        """只输出前端表格需要的 9 个字段，不泄漏内部对象。"""
        if result.document is None:
            return []
        preview: List[Dict[str, Any]] = []
        for row in result.document.rows:
            preview.append(
                {
                    "side": row.side.value if row.side is not Side.UNKNOWN else "未分面",
                    "seq": row.seq if row.row_type is RowType.MAIN else "",
                    "refdes": row.refdes_text,
                    "code": row.code,
                    "unit": row.unit,
                    "name": row.name,
                    "spec": row.spec,
                    "note": row.note,
                    "qty": row.qty if row.row_type is RowType.MAIN else "",
                    "row_type": row.row_type.value,
                }
            )
        return preview
