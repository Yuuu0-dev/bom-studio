# -*- coding: utf-8 -*-
"""按文件魔数识别真实格式（L04 第 3 条 / R11）。

文件名前导空格、大小写、后缀写错都不得影响判定：先读文件头，
OLE2 -> xls，ZIP -> xlsx/xlsm；魔数不符一律 E0002，不靠后缀猜。
"""

from __future__ import annotations

from pathlib import Path

from app.config import OLE2_MAGIC, READ_CHUNK, ZIP_MAGICS
from app.errors import AppError, ErrorCode
from app.logging_conf import get_logger

logger = get_logger("format_detector")


class FormatDetector:
    """Excel 文件格式探测器。"""

    def detect(self, path: str) -> str:
        """返回 ``"xls"`` 或 ``"xlsx"``。

        Raises:
            AppError: E0001 文件不存在/不可读；E0002 魔数不支持；E0003 读取异常。
        """
        file_path = Path(str(path or "").strip())
        if not file_path.exists() or not file_path.is_file():
            raise AppError(ErrorCode.E0001_FILE_NOT_FOUND, detail={"path_kind": "missing"})
        try:
            with file_path.open("rb") as handle:
                head = handle.read(READ_CHUNK)
        except OSError as exc:
            raise AppError(
                ErrorCode.E0001_FILE_NOT_FOUND,
                detail={"path_kind": "unreadable", "errno": getattr(exc, "errno", 0)},
            ) from exc

        import os
        if os.environ.get("BOMSTUDIO_DEBUG_MAGIC"):
            print(
                "DEBUG detect cwd=%r path=%r abs=%r size=%r head=%r"
                % (
                    os.getcwd(),
                    str(file_path),
                    str(file_path.absolute()),
                    file_path.stat().st_size,
                    head[:16],
                ),
                file=__import__("sys").stderr,
            )
        if head.startswith(OLE2_MAGIC):
            logger.info("format_detected fmt=xls")
            return "xls"
        if any(head.startswith(magic) for magic in ZIP_MAGICS):
            logger.info("format_detected fmt=xlsx")
            return "xlsx"

        # 后缀仅兜底提示，不能改变"内容不对就是不对"的结论。
        raise AppError(
            ErrorCode.E0002_UNSUPPORTED_FORMAT,
            detail={"magic_head": head[:4].hex()},
        )
