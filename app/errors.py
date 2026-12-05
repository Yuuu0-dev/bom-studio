# -*- coding: utf-8 -*-
"""统一错误码、中文文案与 AppError。

所有对外异常必须转换为 AppError，UI 边界只展示 ``to_user_message()``，
禁止裸 Exception 冒泡（ARCH §8.1/§8.3）。
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional


class ErrorCode(str, Enum):
    """错误码枚举；value 为对外短码（如 E3001）。"""

    E0001_FILE_NOT_FOUND = "E0001"
    E0002_UNSUPPORTED_FORMAT = "E0002"
    E0003_FILE_CORRUPTED = "E0003"
    E1001_EMPTY_SHEET = "E1001"
    E2001_COLUMN_INFER_LOW = "E2001"
    E2002_AMBIGUOUS_COLUMN = "E2002"
    E3001_REFDES_PARSE_ERROR = "E3001"
    E3002_REFDES_RANGE_INVALID = "E3002"
    E5001_EXPORT_WRITE_FAILED = "E5001"
    E5002_OUTPUT_PATH_INVALID = "E5002"
    W9001_QTY_MISMATCH = "W9001"
    W9002_SIDE_CONFLICT = "W9002"
    W9003_ALT_LINK_UNCERTAIN = "W9003"
    W9004_SIGNATURE_SKIPPED = "W9004"

    def __str__(self) -> str:  # pragma: no cover - 展示辅助
        return self.value


ERROR_MESSAGES: Dict[ErrorCode, str] = {
    ErrorCode.E0001_FILE_NOT_FOUND: "找不到该文件，请重新拖入",
    ErrorCode.E0002_UNSUPPORTED_FORMAT: "不是有效的 xls/xlsx 文件（按内容识别）",
    ErrorCode.E0003_FILE_CORRUPTED: "文件读取失败，可能已损坏",
    ErrorCode.E1001_EMPTY_SHEET: "工作表为空或无数据",
    ErrorCode.E2001_COLUMN_INFER_LOW: "无法可靠识别列，请检查是否为标准材料清单",
    ErrorCode.E2002_AMBIGUOUS_COLUMN: "有多列疑似同一字段，请人工确认",
    ErrorCode.E3001_REFDES_PARSE_ERROR: "代号含无法识别的字符",
    ErrorCode.E3002_REFDES_RANGE_INVALID: "位号区间起止不合法",
    ErrorCode.E5001_EXPORT_WRITE_FAILED: "导出失败，请检查文件是否被占用",
    ErrorCode.E5002_OUTPUT_PATH_INVALID: "输出目录不可写",
    ErrorCode.W9001_QTY_MISMATCH: "用量与位号数不符（已按位号数修正）",
    ErrorCode.W9002_SIDE_CONFLICT: "面别冲突（标题行与备注列不一致），已按标题行处理，建议人工复核",
    ErrorCode.W9003_ALT_LINK_UNCERTAIN: "替代料归属不确定，建议人工复核",
    ErrorCode.W9004_SIGNATURE_SKIPPED: "已跳过签字/伪行，不计入物料统计",
}


class AppError(Exception):
    """携带错误码与中文文案的应用异常。

    Args:
        code: 错误码。
        message: 可选的具体说明；为空时用错误码表默认中文文案。
        detail: 结构化上下文（只放计数/错误码/路径，禁止放物料明细）。
    """

    def __init__(
        self,
        code: ErrorCode,
        message: Optional[str] = None,
        detail: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.code: ErrorCode = code
        self.message: str = message or ERROR_MESSAGES.get(code, "处理失败")
        self.detail: Dict[str, Any] = dict(detail or {})
        super().__init__(self.message)

    def to_user_message(self) -> str:
        """返回可直接展示给用户的中文文案。"""
        base = ERROR_MESSAGES.get(self.code, self.message)
        # 自定义 message 用于补充定位信息（如行号），但永远保留标准中文语义。
        if self.message and self.message != base:
            return f"{base}（{self.message}）"
        return base

    def to_dict(self) -> Dict[str, Any]:
        """序列化给 WebView 前端。"""
        return {
            "ok": False,
            "code": self.code.value,
            "message": self.to_user_message(),
            "detail": self.detail,
        }


def warning(code: ErrorCode, detail: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """构造一条非阻断警告。

    重复类差异由调用方按 ``(code, source_index)`` 去重，避免同一问题重复刷屏
    （跨源语义等价原则第 5 条）。
    """
    return {
        "code": code.value,
        "message": ERROR_MESSAGES.get(code, code.value),
        "detail": dict(detail or {}),
    }
