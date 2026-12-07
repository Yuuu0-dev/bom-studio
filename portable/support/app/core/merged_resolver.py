# -*- coding: utf-8 -*-
"""合并单元格填充 + TITLE/SIGNATURE 行标记。

为什么"只填空不覆盖"：AD 导出的样本存在重叠合并区（签字行与下一行标题行
共享 0-3 列），若把左上角值强灌进每个格子，会把「（B面）材料清单」覆盖成
「编制：…」，导致 B 面整段丢失。因此仅填充区域内原本为空的单元格。
"""

from __future__ import annotations

import re
from typing import List, Set

from app.config import META_PATTERN, SIDE_A_PATTERN, SIDE_B_PATTERN, SIGNATURE_PATTERN
from app.logging_conf import get_logger
from app.models import RawSheet

logger = get_logger("merged_resolver")


class MergedResolver:
    """合并区解析器。"""

    def resolve(self, raw: RawSheet) -> RawSheet:
        """返回填充并标记后的新 RawSheet（不修改入参）。"""
        values = [list(row) for row in raw.values]
        width = max((len(row) for row in values), default=0)
        values = [row + [""] * (width - len(row)) for row in values]

        filled_cells = 0
        # v1.1：记录被合并"带下来"的虚值坐标 (row, col)。这些值不是该行自身的
        # 序号/位号，pipeline 需据此把 source_seq_text/source_refdes_text 置空，
        # 否则规范清单里的替代料行（A/B 列与主供合并）会被误判成主供行。
        filled_coords: Set[tuple] = set()
        for rlo, rhi, clo, chi in raw.merged_ranges:
            top = rlo
            left = clo
            if not (0 <= top < len(values) and 0 <= left < width):
                continue
            anchor = values[top][left]
            if not anchor:
                continue
            for row_index in range(max(0, rlo), min(rhi + 1, len(values))):
                for col_index in range(max(0, clo), min(chi + 1, width)):
                    if row_index == top and col_index == left:
                        continue
                    # 非空单元格保留原值：重叠合并区里往往藏着真正的标题文本。
                    if not values[row_index][col_index]:
                        values[row_index][col_index] = anchor
                        filled_cells += 1
                        filled_coords.add((row_index, col_index))

        title_rows: Set[int] = set()
        signature_rows: Set[int] = set()
        meta_rows: Set[int] = set()

        for row_index, row in enumerate(values):
            text = " ".join(cell for cell in row if cell)
            if not text:
                continue
            non_empty = sum(1 for cell in row if cell)
            side_marker = bool(
                re.search(SIDE_A_PATTERN, text, re.IGNORECASE)
                or re.search(SIDE_B_PATTERN, text, re.IGNORECASE)
            )
            # 真正的表头行可能含"材料清单"等字样，绝不能标成元信息。
            is_header = self._is_header_row(row)
            is_signature = bool(
                re.search(SIGNATURE_PATTERN, text) and not self._has_refdes_or_number(row)
            )
            strong_meta = bool(
                re.search(
                    r"技术文件|文件编号|修改码|页码|材料清单|有限公司|VER\s*\d",
                    text,
                    re.IGNORECASE,
                )
            )
            # 合并填充后同一文本会重复出现在多列，弱元信息用"不同取值数"判定；
            # 真实 AD 清单的 R0/R1 有 8 列不同的元信息文本，必须靠强关键词识别。
            distinct = len({cell for cell in row if cell})
            weak_meta = (
                distinct <= 2
                and bool(re.search(META_PATTERN, text, re.IGNORECASE))
                and not self._has_refdes_or_number(row)
            )
            is_meta = (
                (not is_header)
                and (not is_signature)
                and (strong_meta or weak_meta)
            )

            # 标题必须先判：签字文本可能被合并填充到标题行同一行。
            # 但真实样本 R1 既是 A 面标题又含元信息，两个集合可同时包含它。
            is_title = side_marker and (
                "清单" in text or "BOM" in text.upper() or non_empty <= 3
            )
            if is_meta:
                meta_rows.add(row_index)
            if is_title:
                title_rows.add(row_index)
                continue
            if is_signature:
                signature_rows.add(row_index)
                continue

        result = RawSheet(
            values=values,
            merged_ranges=list(raw.merged_ranges),
            title_rows=sorted(title_rows),
            signature_rows=sorted(signature_rows),
            meta_rows=sorted(meta_rows),
            meta=dict(raw.meta),
            sheet_name=raw.sheet_name,
        )
        result.meta["title_rows"] = sorted(title_rows)
        result.meta["signature_rows"] = sorted(signature_rows)
        result.meta["meta_rows"] = sorted(meta_rows)
        result.meta["merged_filled_cells"] = filled_cells
        result.meta["merged_filled_coords"] = filled_coords
        logger.info(
            "merged_resolved rows=%d filled=%d titles=%d signatures=%d meta=%d",
            len(values), filled_cells, len(title_rows), len(signature_rows), len(meta_rows),
        )
        return result

    @staticmethod
    def _is_header_row(row: List[str]) -> bool:
        """表头行不能被元信息关键词（如"材料清单"）误伤。

        真实表头至少出现两个典型字段名（序号/代号/子件编码/基本用量/名称/规格）。
        """
        text = " ".join(cell for cell in row if cell)
        hits = sum(
            1
            for keyword in ("序号", "代号", "子件编码", "基本用量", "子件名称", "子件规格")
            if keyword in text
        )
        return hits >= 2

    @staticmethod
    def _has_refdes_or_number(row: List[str]) -> bool:
        """判断该行是否像物料行（有位号或独立数字）。

        签字行特征：只有说明性文字，没有可数的物料字段。
        """
        for cell in row:
            text = cell.strip()
            if not text:
                continue
            if re.fullmatch(r"[A-Za-z]+\d+", text):
                return True
            if re.fullmatch(r"\d+(?:\.\d+)?", text):
                return True
        return False
