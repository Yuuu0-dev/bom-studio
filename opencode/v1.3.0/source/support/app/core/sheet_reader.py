# -*- coding: utf-8 -*-
"""只读读取 xls/xlsx，统一转成 RawSheet(values: list[list[str]])。

关键约定：
- 不修改源文件，xls 必须 ``formatting_info=True`` 才能拿到 merged_cells；
- 合并区域原样上报，由 merged_resolver 负责填充（职责分离）；
- 行列统一矩形化并转字符串，下游不再关心 openpyxl/xlrd 差异。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, List, Tuple

from app.errors import AppError, ErrorCode
from app.logging_conf import get_logger
from app.models import RawSheet, normalize_cell

logger = get_logger("sheet_reader")


class SheetReader:
    """表格读取器。"""

    def read(self, path: str, fmt: str) -> RawSheet:
        """读取首个有数据的 sheet。

        Raises:
            AppError: E0003 读取异常；E1001 空表。
        """
        if fmt == "xls":
            return self._read_xls(path)
        if fmt == "xlsx":
            return self._read_xlsx(path)
        if fmt == "html_xls":
            from app.core.html_xls_reader import read_html_xls
            return read_html_xls(path)
        raise AppError(ErrorCode.E0002_UNSUPPORTED_FORMAT, detail={"fmt": str(fmt)})

    def _read_xlsx(self, path: str) -> RawSheet:
        """openpyxl 读取 xlsx/xlsm。"""
        try:
            from openpyxl import load_workbook
        except ImportError as exc:  # pragma: no cover - 环境已安装
            raise AppError(ErrorCode.E0003_FILE_CORRUPTED, detail={"dep": "openpyxl"}) from exc

        try:
            workbook = load_workbook(filename=str(path), read_only=False, data_only=True)
        except Exception as exc:  # noqa: BLE001 - 第三方库异常统一转 AppError
            raise AppError(ErrorCode.E0003_FILE_CORRUPTED, detail={"stage": "load_xlsx"}) from exc

        try:
            for worksheet in workbook.worksheets:
                values: List[List[str]] = []
                for row in worksheet.iter_rows(values_only=True):
                    values.append([normalize_cell(cell) for cell in row])
                if self._has_data(values):
                    merged = [
                        (
                            cell_range.min_row - 1,
                            cell_range.max_row - 1,
                            cell_range.min_col - 1,
                            cell_range.max_col - 1,
                        )
                        for cell_range in worksheet.merged_cells.ranges
                    ]
                    logger.info("sheet_read fmt=xlsx rows=%d cols=%d merged=%d", len(values), self._width(values), len(merged))
                    return RawSheet(
                        values=self._rectangular(values),
                        merged_ranges=merged,
                        sheet_name=str(worksheet.title),
                    )
        except Exception as exc:  # noqa: BLE001
            raise AppError(ErrorCode.E0003_FILE_CORRUPTED, detail={"stage": "iterate_xlsx"}) from exc
        finally:
            try:
                workbook.close()
            except Exception:  # noqa: BLE001 - 关闭失败不影响已读数据
                pass

        raise AppError(ErrorCode.E1001_EMPTY_SHEET, detail={"stage": "xlsx_empty"})

    def _read_xls(self, path: str) -> RawSheet:
        """xlrd 读取 xls；formatting_info=True 是合并单元格信息的前提。"""
        try:
            import xlrd
        except ImportError as exc:  # pragma: no cover - 环境已安装
            raise AppError(ErrorCode.E0003_FILE_CORRUPTED, detail={"dep": "xlrd"}) from exc

        try:
            workbook = xlrd.open_workbook(str(path), formatting_info=True)
        except Exception as exc:  # noqa: BLE001
            raise AppError(ErrorCode.E0003_FILE_CORRUPTED, detail={"stage": "load_xls"}) from exc

        try:
            for sheet in workbook.sheets():
                values: List[List[str]] = []
                for row_index in range(sheet.nrows):
                    row_values: List[str] = []
                    for col_index in range(sheet.ncols):
                        cell: Any = sheet.cell_value(row_index, col_index)
                        row_values.append(normalize_cell(cell))
                    values.append(row_values)
                if self._has_data(values):
                    raw_merged: List[Tuple[int, int, int, int]] = list(getattr(sheet, "merged_cells", []))
                    # xlrd merged_cells = (rlo, rhi, clo, chi)，闭区间；统一成同形四元组。
                    merged = [
                        (int(item[0]), int(item[1]), int(item[2]), int(item[3]))
                        for item in raw_merged
                    ]
                    logger.info("sheet_read fmt=xls rows=%d cols=%d merged=%d", len(values), self._width(values), len(merged))
                    return RawSheet(
                        values=self._rectangular(values),
                        merged_ranges=merged,
                        sheet_name=str(sheet.name),
                    )
        except AppError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise AppError(ErrorCode.E0003_FILE_CORRUPTED, detail={"stage": "iterate_xls"}) from exc

        raise AppError(ErrorCode.E1001_EMPTY_SHEET, detail={"stage": "xls_empty"})

    @staticmethod
    def _has_data(values: List[List[str]]) -> bool:
        """至少两个非空单元格才算有数据（单个水印不是工作表）。"""
        return sum(1 for row in values for cell in row if cell) >= 2

    @staticmethod
    def _width(values: List[List[str]]) -> int:
        return max((len(row) for row in values), default=0)

    @staticmethod
    def _rectangular(values: List[List[str]]) -> List[List[str]]:
        """补齐为矩形，避免下游列号越界。"""
        width = SheetReader._width(values)
        return [list(row) + [""] * (width - len(row)) for row in values]


def read_sheet(path: str, fmt: str) -> RawSheet:
    """函数式入口，方便单测直接调用。"""
    return SheetReader().read(path, fmt)


def source_basename(path: str) -> str:
    """仅用于日志/输出命名，不输出物料明细。"""
    return Path(str(path)).name
