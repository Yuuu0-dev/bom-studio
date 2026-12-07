# -*- coding: utf-8 -*-
"""xlsx 写出：标准 9 列静态版 + B/I/J/K/L/M/N/O 公式增强版。

列布局严格对齐 ARCH §4.3C（I=基本用量，J-O 为校验列）：
A 面别 | B 序号 | C 代号 | D 子件编码 | E 计量单位 | F 子件名称
G 子件规格 | H 备注 | I 基本用量 | J 令牌数 | K 区间补偿
L 位号数校验 | M 用量校验 | N 变更哨兵 | O 代号原值(隐藏)

输出不复制合并区，统一平铺值，从根上避免合并导致的列错位。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import (
    FIRST_DATA_ROW,
    FORMULA_HEADERS,
    SHEET_NAME,
    STANDARD_HEADERS,
    V11_HEADERS,
    V11_MERGE_COLUMNS,
)
from app.version import APP_TITLE
from app.core.constraints import ConstraintEngine
from app.errors import AppError, ErrorCode
from app.logging_conf import get_logger
from app.models import BomDocument, BomRow, RowType, Side

# _write_row 是静态方法，Alignment 必须在其作用域可见，不能只放在 _write 的局部导入里。
try:
    from openpyxl.styles import Alignment
except ImportError:  # pragma: no cover - 环境已安装 openpyxl
    Alignment = None  # type: ignore[assignment]

logger = get_logger("bom_writer")

COLUMN_WIDTHS: Dict[str, float] = {
    "A": 10, "B": 8, "C": 24, "D": 16, "E": 10, "F": 22, "G": 26, "H": 18,
    "I": 12, "J": 14, "K": 12, "L": 16, "M": 14, "N": 26, "O": 24,
}


class BomWriter:
    """BOM 写出器。"""

    def write_v11(self, doc: BomDocument, path: str, meta: Dict[str, Any] | None = None) -> str:
        """v1.1 标准输出：严格 8 列、无面别、用量整数、替代料纵向合并。

        列序（对齐规范清单样本）：
            A 序号 | B 代号 | C 子件编码 | D 基本用量 | E 计量单位
            F 子件名称 | G 子件规格 | H 备注
        规则：
            - 前 2 行元信息（公司/文件编号/版本），第 3 行表头，第 4 行起数据；
            - 主供行占序号与用量；替代料行序号/代号/用量/单位留空，名称/规格/编码各写各的；
            - 主供与其紧随的替代料在 A/B/D/E 列纵向合并（对齐样本 54 个合并区）；
            - 基本用量输出整数（去小数点，N6）；
            - 面别不写入任何可见列（N5），仅保留在 doc 内部供分段。
        """
        target = str(path or "").strip()
        if not target.lower().endswith(".xlsx"):
            target += ".xlsx"

        source_abs = os.path.normcase(os.path.abspath(doc.source_path))
        target_abs = os.path.normcase(os.path.abspath(target))
        if source_abs == target_abs:
            raise AppError(ErrorCode.E5002_OUTPUT_PATH_INVALID, detail={"same_path": True})

        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Border, Font, PatternFill, Side as BorderSide
            from openpyxl.utils import get_column_letter
        except ImportError as exc:  # pragma: no cover
            raise AppError(ErrorCode.E5001_EXPORT_WRITE_FAILED, detail={"dep": "openpyxl"}) from exc

        info = dict(meta or {})
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = SHEET_NAME

        # 元信息 2 行：优先用外部（规范清单）传入的写法，缺省给通用值。
        company = str(info.get("company", "技术文件"))
        drawing = str(info.get("drawing", Path(doc.source_path).stem))
        version = str(info.get("version", ""))
        doc_no = str(info.get("doc_no", ""))
        page = str(info.get("page", "第1页共1页"))
        worksheet.cell(row=1, column=1, value=company)
        if doc_no:
            worksheet.cell(row=1, column=5, value=f"文件编号：{doc_no}")
        worksheet.cell(row=2, column=1, value=drawing)
        if version:
            worksheet.cell(row=2, column=4, value=f"版本：{version}")
        worksheet.cell(row=2, column=6, value=page)

        header_row = FIRST_DATA_ROW - 1  # 3
        header_fill = PatternFill("solid", fgColor="D9E1F2")
        thin = BorderSide(style="thin", color="808080")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        for col_index, title in enumerate(V11_HEADERS, start=1):
            cell = worksheet.cell(row=header_row, column=col_index, value=title)
            cell.font = Font(bold=True)
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

        # 数据行：按"主供 + 其后续替代料"分块，每块在 A/B/D/E 列纵向合并一次。
        first_data_row = FIRST_DATA_ROW
        merge_ranges: List[tuple] = []      # (col, start_row, end_row)
        block_start: Optional[int] = None   # 当前块主供行（1-based）
        block_end: Optional[int] = None     # 当前块最后一行（含替代料）
        for offset, row in enumerate(doc.rows):
            r = first_data_row + offset
            is_main = row.row_type is RowType.MAIN
            qty_value: Any = ""
            if is_main:
                qty_value = int(round(float(row.qty)))
            # 问题2：序号用规范清单模板原公式，按代号列非空计数。
            # Excel 中删/增任意行后自动连续（删掉某行代号即不再计数）。
            seq_value: Any = (
                f'=IF(B{r}="","",COUNTIF($B${first_data_row}:B{r},"<>"))' if is_main else ""
            )
            values: List[Any] = [
                seq_value,
                row.refdes_text if is_main else "",
                row.code,
                qty_value,
                row.unit,
                row.name,
                row.spec,
                row.note,
            ]
            for col_index, value in enumerate(values, start=1):
                cell = worksheet.cell(row=r, column=col_index, value=value)
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                cell.border = border
            if is_main:
                # 遇到新主供：先把上一块封口（起点/终点不同才合并）。
                if block_start is not None and block_end is not None and block_end > block_start:
                    for col in V11_MERGE_COLUMNS:
                        merge_ranges.append((col, block_start, block_end))
                block_start = r
                block_end = r
            else:
                # 替代料行：只把当前块终点往后推，不逐个合并。
                if block_end is not None:
                    block_end = r

        # 最后一块封口。
        if block_start is not None and block_end is not None and block_end > block_start:
            for col in V11_MERGE_COLUMNS:
                merge_ranges.append((col, block_start, block_end))
        for col, start, end in merge_ranges:
            rng = f"{get_column_letter(col)}{start}:{get_column_letter(col)}{end}"
            try:
                worksheet.merge_cells(rng)
            except Exception:  # noqa: BLE001 - 合并失败不影响数据
                logger.warning("v11_merge_failed range=%s", rng)

        last_data_row = first_data_row + len(doc.rows) - 1
        # 签字行（对齐样本末行）。
        signature_row = last_data_row + 1
        worksheet.merge_cells(
            start_row=signature_row, start_column=1, end_row=signature_row, end_column=8
        )
        worksheet.cell(row=signature_row, column=1, value="编制：                校核：")

        widths = {"A": 8, "B": 42, "C": 14, "D": 10, "E": 9, "F": 20, "G": 52, "H": 12}
        for letter, width in widths.items():
            worksheet.column_dimensions[letter].width = width
        worksheet.freeze_panes = f"C{first_data_row}"
        worksheet.auto_filter.ref = f"A{header_row}:H{last_data_row}"
        workbook.properties.title = APP_TITLE
        workbook.properties.subject = "BOM 清单整理结果（v1.1 标准 8 列）"

        try:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            workbook.save(target)
        except Exception as exc:  # noqa: BLE001
            raise AppError(ErrorCode.E5001_EXPORT_WRITE_FAILED, detail={"stage": "save_v11"}) from exc
        finally:
            try:
                workbook.close()
            except Exception:  # noqa: BLE001
                pass

        logger.info("bom_written_v11 rows=%d cols=%d", len(doc.rows), len(V11_HEADERS))
        return target

    def write_static(self, doc: BomDocument, path: str) -> str:
        """只写标准 9 列，不含公式增强列。"""
        return self._write(doc, path, enhanced=False)

    def write_formula_enhanced(self, doc: BomDocument, path: str) -> str:
        """写标准 9 列 + J/K/L/M/N/O 公式与校验规则。"""
        return self._write(doc, path, enhanced=True)

    def _write(self, doc: BomDocument, path: str, enhanced: bool) -> str:
        """两种模式共用写出骨架。"""
        target = str(path or "").strip()
        if not target.lower().endswith(".xlsx"):
            target += ".xlsx"

        source_abs = os.path.normcase(os.path.abspath(doc.source_path))
        target_abs = os.path.normcase(os.path.abspath(target))
        if source_abs == target_abs:
            raise AppError(ErrorCode.E5002_OUTPUT_PATH_INVALID, detail={"same_path": True})
        assert source_abs != target_abs, "硬断言：输出路径不得等于源文件路径"

        try:
            from openpyxl import Workbook
            from openpyxl.formatting.rule import FormulaRule
            from openpyxl.styles import Font, PatternFill
            from openpyxl.utils import get_column_letter
            from openpyxl.worksheet.datavalidation import DataValidation
        except ImportError as exc:  # pragma: no cover - 环境已安装
            raise AppError(ErrorCode.E5001_EXPORT_WRITE_FAILED, detail={"dep": "openpyxl"}) from exc

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = SHEET_NAME

        # 前两行为说明区，第 3 行表头，第 4 行起数据（ARCH §4.3C）。
        worksheet.cell(row=1, column=1, value=APP_TITLE)
        worksheet.cell(
            row=2,
            column=1,
            value=f"来源：{Path(doc.source_path).name}",
        )
        header_row = FIRST_DATA_ROW - 1
        headers = list(STANDARD_HEADERS)
        if enhanced:
            headers.extend(FORMULA_HEADERS)
        for col_index, title in enumerate(headers, start=1):
            worksheet.cell(row=header_row, column=col_index, value=title)

        header_fill = PatternFill("solid", fgColor="1F4E79")
        header_font = Font(color="FFFFFF", bold=True)
        for col_index in range(1, len(headers) + 1):
            cell = worksheet.cell(row=header_row, column=col_index)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for offset, row in enumerate(doc.rows):
            row_number = FIRST_DATA_ROW + offset
            self._write_row(worksheet, row_number, row, enhanced)

        spec: Dict[str, Any] = {}
        if enhanced:
            spec = ConstraintEngine().formula_spec(doc)
            self._apply_formula_spec(
                worksheet, spec, FormulaRule, Font, PatternFill, DataValidation
            )

        for letter, width in COLUMN_WIDTHS.items():
            worksheet.column_dimensions[letter].width = width
        worksheet.freeze_panes = f"C{FIRST_DATA_ROW}"
        worksheet.auto_filter.ref = (
            f"A{header_row}:{get_column_letter(len(headers))}"
            f"{max(header_row, FIRST_DATA_ROW + len(doc.rows) - 1)}"
        )
        workbook.properties.title = APP_TITLE
        workbook.properties.subject = "BOM 清单整理结果"

        try:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            workbook.save(target)
        except Exception as exc:  # noqa: BLE001 - 第三方写出异常统一转 AppError
            raise AppError(
                ErrorCode.E5001_EXPORT_WRITE_FAILED,
                detail={"stage": "save"},
            ) from exc
        finally:
            try:
                workbook.close()
            except Exception:  # noqa: BLE001
                pass

        logger.info(
            "bom_written enhanced=%s rows=%d cols=%d",
            enhanced, len(doc.rows), len(headers),
        )
        return target

    @staticmethod
    def _write_row(worksheet: Any, row_number: int, row: BomRow, enhanced: bool) -> None:
        """写一行数据；替代行不占序号、不分配用量。"""
        is_main = row.row_type is RowType.MAIN
        side_text = row.side.value if row.side is not Side.UNKNOWN else "未分面"
        qty_value: Any = ""
        if is_main:
            qty_value = int(row.qty) if float(row.qty).is_integer() else row.qty
        values: List[Any] = [
            side_text,
            row.seq if is_main else "",
            row.refdes_text if is_main else "",
            row.code,
            row.unit,
            row.name,
            row.spec,
            row.note,
            qty_value,
        ]
        for col_index, value in enumerate(values, start=1):
            cell = worksheet.cell(row=row_number, column=col_index, value=value)
            cell.alignment = Alignment(vertical="center")
        worksheet.cell(row=row_number, column=9).number_format = "0.##"

        if enhanced:
            # O 列保存导出瞬间的代号文本，供 N 列 EXACT 哨兵比对。
            worksheet.cell(
                row=row_number,
                column=15,
                value=row.refdes_text if is_main else "",
            )

    @staticmethod
    def _apply_formula_spec(
        worksheet: Any,
        spec: Dict[str, Any],
        formula_rule_type: Any,
        font_type: Any,
        fill_type: Any,
        validation_type: Any,
    ) -> None:
        """写入单元格公式、数据验证、条件格式与隐藏列。"""
        for address, value in spec.get("cells", {}).items():
            worksheet[address] = value
        for column in spec.get("hidden_columns", []):
            worksheet.column_dimensions[column].hidden = True

        for rule in spec.get("data_validations", []):
            validation = validation_type(
                type=rule.get("type", "whole"),
                operator=rule.get("operator", "greaterThanOrEqual"),
                formula1=rule.get("formula1", "0"),
                allow_blank=True,
            )
            validation.showInputMessage = True
            validation.promptTitle = rule.get("prompt_title", "")
            validation.prompt = rule.get("prompt", "")
            validation.errorTitle = "用量必须为不小于 0 的整数"
            validation.showErrorMessage = True
            worksheet.add_data_validation(validation)
            validation.add(rule.get("sqref", ""))

        red_fill = fill_type("solid", fgColor="FFC7CE")
        yellow_font = font_type(color="9C6500", bold=True)
        for rule in spec.get("conditional_formats", []):
            worksheet.conditional_formatting.add(
                rule.get("sqref", ""),
                formula_rule_type(
                    formula=[rule.get("formula", 'LEFT(A1,1)="⚠"')],
                    fill=red_fill,
                    font=yellow_font,
                ),
            )


def write_v11(doc: BomDocument, path: str, meta: Dict[str, Any] | None = None) -> str:
    """v1.1 标准 8 列函数式入口。"""
    return BomWriter().write_v11(doc, path, meta)


def write_static(doc: BomDocument, path: str) -> str:
    """函数式入口。"""
    return BomWriter().write_static(doc, path)


def write_formula_enhanced(doc: BomDocument, path: str) -> str:
    """函数式入口。"""
    return BomWriter().write_formula_enhanced(doc, path)
