# -*- coding: utf-8 -*-
"""约束引擎：工具内强校验（权威）+ Excel 公式增强规格（可选）。

路径一：validate() 比对源用量与位号数，W9001 只报一次并按位号数修正。
路径二：formula_spec() 产出 ARCH §4.3C 的 B/I/J/K/L/M/N/O 列公式与校验规则。

诚实边界：Excel 无正则，无法在公式里真正展开区间；K 列是导出时的静态补偿，
改了区间端点后 L 只作"变更检测"哨兵，真正重算必须重跑工具。
"""

from __future__ import annotations

from typing import Any, Dict, List, Set, Tuple

from app.config import FIRST_DATA_ROW, FORMULA_COLUMNS
from app.errors import ErrorCode, warning
from app.logging_conf import get_logger
from app.models import BomDocument, RowType

logger = get_logger("constraints")

QTY_TOLERANCE: float = 1e-9


class ConstraintEngine:
    """强校验与公式规格生成器。"""

    def validate(self, doc: BomDocument) -> List[Dict[str, Any]]:
        """返回去重后的警告；修正值由 renumber/recompute_qty 已写入。"""
        warnings: List[Dict[str, Any]] = []
        seen: Set[Tuple[str, int]] = set()

        for row in doc.rows:
            if row.row_type is not RowType.MAIN:
                continue
            if abs(row.source_qty - row.qty) > QTY_TOLERANCE:
                key = (ErrorCode.W9001_QTY_MISMATCH.value, row.source_index)
                if key not in seen:
                    seen.add(key)
                    warnings.append(
                        warning(
                            ErrorCode.W9001_QTY_MISMATCH,
                            {
                                "source_index": row.source_index,
                                "source_qty": row.source_qty,
                                "corrected_qty": row.qty,
                            },
                        )
                    )

        skipped = int(doc.meta.get("skipped_signature_count", 0))
        if skipped > 0:
            # 同一类差异聚合为一条，避免逐行刷屏（跨源原则第 5 条）。
            warnings.append(
                warning(ErrorCode.W9004_SIGNATURE_SKIPPED, {"skipped_count": skipped})
            )

        logger.info(
            "validated rows=%d warnings=%d qty_mismatch=%d",
            len(doc.rows), len(warnings), len(seen),
        )
        return warnings

    def formula_spec(self, doc: BomDocument) -> Dict[str, Any]:
        """生成单元格 -> 公式/校验规则字典。"""
        first_row = int(doc.meta.get("first_row", FIRST_DATA_ROW))
        columns = dict(FORMULA_COLUMNS)
        cells: Dict[str, Any] = {}
        compensation: Dict[int, int] = {}

        for offset, row in enumerate(doc.rows):
            current = first_row + offset
            ref_cell = f"{columns['refdes']}{current}"
            qty_cell = f"{columns['qty']}{current}"

            # B：代号非空才给号；COUNTIF 随插删行动态重排，替代行自动跳过。
            cells[f"{columns['seq']}{current}"] = (
                f'=IF(TRIM({ref_cell})="","",'
                f'COUNTIF(${columns["refdes"]}${first_row}:{ref_cell},"<>"))'
            )
            # J：按分隔符数统计令牌数；区间 C41-C45 仍只算 1 个令牌。
            cells[f"{columns['tokens']}{current}"] = (
                f'=IF(TRIM({ref_cell})="",0,'
                f'LEN(TRIM({ref_cell}))-LEN(SUBSTITUTE('
                f'SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(TRIM({ref_cell}),",",""),'
                f'"，","")," ",""),"　",""))+1)'
            )
            token_count = self._token_count(row.refdes_text)
            static_compensation = int(round(row.qty)) - token_count if row.row_type is RowType.MAIN else 0
            compensation[current] = static_compensation
            cells[f"{columns['compensation']}{current}"] = static_compensation
            cells[f"{columns['check']}{current}"] = (
                f"={columns['tokens']}{current}+{columns['compensation']}{current}"
            )
            cells[f"{columns['qty_check']}{current}"] = (
                f'=IF({qty_cell}={columns["check"]}{current},"OK","⚠不符")'
            )
            # N：EXACT 比较文本，覆盖"改了区间但令牌数不变"的漏检场景。
            cells[f"{columns['sentinel']}{current}"] = (
                f'=IF(EXACT({ref_cell},{columns["original"]}{current}),'
                f'"未修改","⚠已修改-请重新整理")'
            )

        last_row = first_row + max(0, len(doc.rows) - 1)
        return {
            "first_row": first_row,
            "last_row": last_row,
            "columns": columns,
            "cells": cells,
            "compensation": compensation,
            "data_validations": [
                {
                    "sqref": f"{columns['qty']}{first_row}:{columns['qty']}{last_row}",
                    "type": "whole",
                    "operator": "greaterThanOrEqual",
                    "formula1": "0",
                    "prompt_title": "基本用量",
                    "prompt": "应等于位号数(校验值)",
                }
            ],
            "conditional_formats": [
                {
                    "sqref": f"{columns['qty_check']}{first_row}:{columns['qty_check']}{last_row}",
                    "formula": f'LEFT({columns["qty_check"]}{first_row},1)="⚠"',
                },
                {
                    "sqref": f"{columns['sentinel']}{first_row}:{columns['sentinel']}{last_row}",
                    "formula": f'LEFT({columns["sentinel"]}{first_row},1)="⚠"',
                },
            ],
            "hidden_columns": [columns["original"]],
        }

    @staticmethod
    def _token_count(text: str) -> int:
        """统计规范串里的令牌数：每个分隔符 +1，区间整体算 1。"""
        value = str(text or "").strip()
        if not value:
            return 0
        # 连续分隔符不应重复计数：先统一再切分，空片段直接丢弃。
        normalized = ",".join(part for part in value.replace("，", ",").split(",") if part)
        return max(1, len(normalized.split(",")))


def validate_document(doc: BomDocument) -> List[Dict[str, Any]]:
    """函数式入口。"""
    return ConstraintEngine().validate(doc)


def build_formula_spec(doc: BomDocument) -> Dict[str, Any]:
    """函数式入口。"""
    return ConstraintEngine().formula_spec(doc)
