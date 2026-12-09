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
    HIDDEN_COMPENSATION_COLUMN,
    HIDDEN_COMPENSATION_HEADER,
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
        """v1.3.0 标准 8 列输出：完整复刻 2631 样本样式 + D 列公式联动 + A/B 面分段。

        可见列仍严格 8 列：序号/代号/子件编码/基本用量/计量单位/子件名称/子件规格/备注。
        隐藏列 I 保存区间补偿，D 列基本用量为随代号自动重算的公式。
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

        thin = BorderSide(style="thin", color="808080")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        white = PatternFill("solid", fgColor="FFFFFFFF")
        font_meta = Font(name="WPS灵秀黑", size=12)
        font_data = Font(name="宋体", size=11)

        def _style(cell: Any, font: Font, hor: str = "center", wrap: bool = True) -> None:
            cell.font = font
            cell.fill = white
            cell.border = border
            cell.alignment = Alignment(horizontal=hor, vertical="center", wrap_text=wrap)

        def _triple(row: int, a: str, b: str, c: str, font: Font) -> None:
            worksheet.cell(row=row, column=1, value=a)
            worksheet.cell(row=row, column=4, value=b)
            worksheet.cell(row=row, column=6, value=c)
            worksheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
            worksheet.merge_cells(start_row=row, start_column=4, end_row=row, end_column=5)
            worksheet.merge_cells(start_row=row, start_column=6, end_row=row, end_column=8)
            for col in range(1, 9):
                _style(worksheet.cell(row=row, column=col), font,
                       hor=("left" if col in (2, 6) else "center"))
            worksheet.row_dimensions[row].height = 28

        company = str(info.get("company", "技术文件"))
        drawing = str(info.get("drawing", Path(doc.source_path).stem))
        version = str(info.get("version", ""))
        doc_no = str(info.get("doc_no", ""))
        page = str(info.get("page", "第1页共1页"))

        # 第 1 行元信息 + 第 2 行 A 面标题（对齐 2631 样本 0/1 行）
        _triple(1, company, f"版本：{version}", f"文件编号：{doc_no}", font_meta)
        _triple(2, f"{drawing}（A面）\n材料清单(满足ROHS要求)", "修改码：00", f"页码：{page}", font_meta)

        header_row = FIRST_DATA_ROW - 1  # 3
        for col_index, title in enumerate(V11_HEADERS, start=1):
            cell = worksheet.cell(row=header_row, column=col_index, value=title)
            _style(cell, font_meta, hor="left" if col_index in (2, 6, 7) else "center")
        worksheet.row_dimensions[header_row].height = 28
        worksheet.cell(row=header_row, column=9, value=HIDDEN_COMPENSATION_HEADER)
        worksheet.column_dimensions[HIDDEN_COMPENSATION_COLUMN].hidden = True

        token_formula = (
            'IF(TRIM(B{r})="",0,'
            'LEN(TRIM(B{r}))-LEN(SUBSTITUTE('
            'SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(TRIM(B{r}),",",""),'
            '"，","")," ",""),"　",""))+1)'
        )
        seq_formula = '=IF(TRIM(B{r})="","",COUNTIF($B${first}:B{r},"<>"))'
        qty_formula = '=IF(TRIM(B{r})="","",' + token_formula + '+${col}{r})'

        current = FIRST_DATA_ROW
        first_data_row = current
        block_start: Optional[int] = None
        block_end: Optional[int] = None
        last_side: Any = None
        merge_ranges: List[tuple] = []

        def _close_block() -> None:
            nonlocal block_start, block_end
            if block_start is not None and block_end is not None and block_end > block_start:
                for col in V11_MERGE_COLUMNS:
                    merge_ranges.append((col, block_start, block_end))
            block_start = None
            block_end = None

        for row in doc.rows:
            if last_side is not None and row.side is Side.B and last_side is not Side.B:
                _close_block()
                # B 面分段：元信息行 + 标题行（不重复表头，对齐样本）
                _triple(current, company, f"版本：{version}", f"文件编号：{doc_no}", font_meta)
                _triple(current + 1,
                        f"{drawing}（B面）\n材料清单(满足ROHS要求)",
                        "修改码：00", f"页码：{page}", font_meta)
                current += 2
            last_side = row.side

            r = current
            current += 1
            is_main = row.row_type is RowType.MAIN
            if is_main:
                if row.name == "线路板" and not row.refdes_text.strip():
                    qty_value: Any = int(round(float(row.qty))) if row.qty else 1
                else:
                    compensation = int(round(float(row.qty))) - ConstraintEngine._token_count(row.refdes_text)
                    worksheet.cell(row=r, column=9, value=compensation)
                    qty_value = qty_formula.format(r=r, first=first_data_row,
                                                         col=HIDDEN_COMPENSATION_COLUMN)
                seq_value: Any = seq_formula.format(r=r, first=first_data_row)
                ref_value: Any = row.refdes_text
                code_value: Any = row.code
                unit_value: Any = row.unit
            else:
                seq_value = ""
                ref_value = ""
                qty_value = ""
                code_value = row.code
                unit_value = ""

            note_value = row.note
            if row.side is Side.B and "B面" not in str(note_value or ""):
                note_value = "B面"
            values: List[Any] = [
                seq_value, ref_value, code_value, qty_value,
                unit_value, row.name, row.spec, note_value,
            ]
            for col_index, value in enumerate(values, start=1):
                cell = worksheet.cell(row=r, column=col_index, value=value)
                hor = {
                    1: "center", 2: "left", 3: "center", 4: "center",
                    5: "center", 6: "left", 7: "left", 8: "center",
                }[col_index]
                _style(cell, font_data, hor=hor, wrap=col_index in (2, 7, 8))

            if is_main:
                _close_block()
                block_start = r
                block_end = r
            elif block_end is not None:
                block_end = r

        _close_block()
        for col, start, end in merge_ranges:
            rng = f"{get_column_letter(col)}{start}:{get_column_letter(col)}{end}"
            try:
                worksheet.merge_cells(rng)
            except Exception:  # noqa: BLE001
                logger.warning("v11_merge_failed range=%s", rng)

        last_data_row = current - 1

        # 更改记录行 + 签字行（对齐样本 78/79 行）
        change_row = current
        worksheet.cell(row=change_row, column=1, value="更改标记：")
        worksheet.cell(row=change_row, column=3, value="数量")
        worksheet.cell(row=change_row, column=6, value="更改单号")
        worksheet.cell(row=change_row, column=7, value="签名")
        worksheet.cell(row=change_row, column=8, value="日期")
        worksheet.merge_cells(start_row=change_row, start_column=1, end_row=change_row, end_column=2)
        worksheet.merge_cells(start_row=change_row, start_column=3, end_row=change_row, end_column=5)
        for col in range(1, 9):
            _style(worksheet.cell(row=change_row, column=col), font_data, hor="center")

        signature_row = change_row + 1
        worksheet.cell(row=signature_row, column=1,
                       value="编制：                    校核：                    复核：                    审核：                    批准：")
        worksheet.merge_cells(start_row=signature_row, start_column=1,
                              end_row=signature_row, end_column=8)
        for col in range(1, 9):
            _style(worksheet.cell(row=signature_row, column=col), font_data, hor="center")

        widths = {"A": 8, "B": 24, "C": 14, "D": 10, "E": 9,
                  "F": 18, "G": 52, "H": 14}
        for letter, width in widths.items():
            worksheet.column_dimensions[letter].width = width
        worksheet.freeze_panes = f"C{first_data_row}"
        worksheet.auto_filter.ref = f"A{header_row}:H{last_data_row}"
        workbook.calculation.fullCalcOnLoad = True
        workbook.properties.title = APP_TITLE
        workbook.properties.subject = "BOM 清单整理结果（v1.3.0 标准 8 列 / 2631 样式）"

        try:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            workbook.save(target)
        except Exception as exc:  # noqa: BLE001
            raise AppError(ErrorCode.E5001_EXPORT_WRITE_FAILED,
                           detail={"stage": "save_v11"}) from exc
        finally:
            try:
                workbook.close()
            except Exception:  # noqa: BLE001
                pass

        logger.info("bom_written_v11 rows=%d cols=%d sections=%d",
                    len(doc.rows), len(V11_HEADERS), 2)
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
