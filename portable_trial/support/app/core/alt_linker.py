# -*- coding: utf-8 -*-
"""替代料关联：只认"空序号 + 空代号 + 编码非空"的跟随行。

为什么不用"序号为空"单独判定：签字行 R78-R80 同样空序号空代号，
但它们有签字关键词且无子件编码；两者必须严格区分（ARCH §4.3A）。
"""

from __future__ import annotations

import re
from typing import List, Optional

from app.config import SIGNATURE_PATTERN
from app.errors import ErrorCode, warning
from app.logging_conf import get_logger
from app.models import AltMaterial, BomRow, ColumnMap, RowType

logger = get_logger("alt_linker")


class AltLinker:
    """主供 -> 替代料关联状态机。"""

    def link(self, rows: List[BomRow], cmap: ColumnMap) -> List[BomRow]:
        """就地标记 ALT 行并挂到最近主供，返回同一列表。

        替代行不占序号、不分配用量；连续多个 ALT 行按出现顺序作为二供/三供。
        """
        last_main: Optional[BomRow] = None
        linked_count = 0
        uncertain_count = 0

        for row in rows:
            if row.row_type in (RowType.TITLE, RowType.SIGNATURE, RowType.META):
                continue
            if self._is_alt_row(row, cmap, last_main):
                row.row_type = RowType.ALT
                row.qty = 0.0
                row.refdes_text = ""
                material = AltMaterial(
                    code=row.code,
                    name=row.name,
                    spec=row.spec,
                    order=len(last_main.alternatives) if last_main is not None else 0,
                )
                if last_main is None:
                    # 没有主供可挂：保留为 ALT 但显式告警，绝不偷偷当主供占号。
                    uncertain_count += 1
                    row.note = self._append_warning_note(row.note)
                else:
                    last_main.alternatives.append(material)
                    linked_count += 1
                continue

            row.row_type = RowType.MAIN
            last_main = row

        if uncertain_count:
            logger.warning("alt_link_uncertain count=%d", uncertain_count)
        logger.info("alt_linked count=%d uncertain=%d", linked_count, uncertain_count)
        return rows

    @staticmethod
    def _is_alt_row(row: BomRow, cmap: ColumnMap, last_main: Optional[BomRow]) -> bool:
        """判定替代行：无独立位号 + 编码非空 + 序号空或重复主供序号。

        构造样本是"空序号 + 空代号 + 有编码"；真实 AD 样本把替代行与主供行
        放在同一个合并区，序号列重复主供序号、代号列是纯数字（流水线已归一为空）。
        两种形态都满足"不占独立序号、不分配用量"这一语义，故统一识别。
        签字行不带编码且已被流水线排除，不会混入。
        """
        seq_text = str(row.source_seq_text or "").strip()
        seq_empty = not seq_text
        seq_duplicate = bool(
            seq_text
            and last_main is not None
            and seq_text == str(last_main.source_seq_text or "").strip()
        )
        refdes_empty = not str(row.source_refdes_text or "").strip()
        # v1.1：规范清单中大量替代料行的子件编码也为空（如 r33/r35/r47/r66），
        # 不能再以"编码非空"作为硬性条件。判定改为"无独立序号 + 无独立位号 +
        # 有物料内容"，但必须排除签字/表头文字（这些即使无编码也不是替代料）。
        code_col = cmap.get("CODE")
        name_text = str(row.name or "").strip()
        spec_text = str(row.spec or "").strip()
        signature_like = bool(re.search(SIGNATURE_PATTERN, name_text)) or bool(
            re.search(SIGNATURE_PATTERN, spec_text)
        )
        has_material = any(str(value or "").strip() for value in (row.code, row.name, row.spec))
        return (
            (seq_empty or seq_duplicate)
            and refdes_empty
            and has_material
            and not signature_like
            and code_col is not None
        )

    @staticmethod
    def _append_warning_note(note: str) -> str:
        """归属不明时在备注提示人工复核，不写物料明细到日志。"""
        marker = "替代料归属待复核"
        if marker in note:
            return note
        return f"{note}；{marker}" if note else marker

    def warnings(self, rows: List[BomRow]) -> List[dict]:
        """为归属不明的 ALT 行生成 W9003（每行只报一次）。"""
        result: List[dict] = []
        for row in rows:
            if row.row_type is RowType.ALT and "替代料归属待复核" in row.note:
                result.append(
                    warning(ErrorCode.W9003_ALT_LINK_UNCERTAIN, {"source_index": row.source_index})
                )
        return result


def link_alternatives(rows: List[BomRow], cmap: ColumnMap) -> List[BomRow]:
    """函数式入口。"""
    return AltLinker().link(rows, cmap)
