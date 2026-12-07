# -*- coding: utf-8 -*-
"""A/B 面分段：标题行（段级）→ 备注列（行级）→ PCB 层兜底。

冲突时标题行优先并发 W9002（Q2）；签字行/伪行不参与物料统计；
"四层板"判为多层板但行侧别保持 UNKNOWN，单面板不强行分面。
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from app.config import PCB_LAYER_PATTERN, SIDE_A_PATTERN, SIDE_B_PATTERN
from app.errors import ErrorCode, warning
from app.logging_conf import get_logger
from app.models import ColumnMap, RawSheet, Segment, Side

logger = get_logger("side_segmenter")


class SideSegmenter:
    """面别分段器。"""

    def segment(self, raw: RawSheet, cmap: ColumnMap) -> List[Segment]:
        """计算分段并写入 ``raw.meta``：
        - ``row_sides``: {0-based 行号: Side}
        - ``row_conflicts``: {行号: {"context": ..., "note": ...}}
        - ``multilayer_rows``: [行号]
        - ``warnings``: [dict]（W9002）
        """
        side_of_title: Dict[int, Side] = {}
        for row_index in raw.title_rows:
            side = self._side_from_text(self._row_text(raw, row_index))
            if side is not Side.UNKNOWN:
                side_of_title[row_index] = side

        # 未分面前导段（例如只有备注列写 B 面的文件）。
        first_title = min(side_of_title) if side_of_title else len(raw.values)
        segments: List[Segment] = []
        if first_title > 0:
            segments.append(Segment(Side.UNKNOWN, 0, max(0, first_title - 1), "preamble"))

        ordered_titles = sorted(side_of_title)
        for order, title_row in enumerate(ordered_titles):
            end_row = (
                ordered_titles[order + 1] - 1
                if order + 1 < len(ordered_titles)
                else len(raw.values) - 1
            )
            segments.append(
                Segment(side_of_title[title_row], title_row, end_row, "title")
            )

        excluded = set(raw.title_rows) | set(raw.signature_rows) | set(raw.meta_rows)
        note_col = cmap.get("NOTE")
        name_col = cmap.get("NAME")
        spec_col = cmap.get("SPEC")

        row_sides: Dict[int, Side] = {}
        row_conflicts: Dict[int, Dict[str, str]] = {}
        multilayer_rows: List[int] = []
        warnings: List[Dict[str, object]] = []

        for row_index in range(len(raw.values)):
            if row_index in excluded:
                continue
            row = raw.values[row_index]
            if not any(cell for cell in row):
                continue

            context_side = self._context_side(row_index, ordered_titles, side_of_title)
            note_side = self._note_side(row, note_col)
            side = context_side

            if context_side is not Side.UNKNOWN and note_side is not Side.UNKNOWN:
                if context_side is not note_side:
                    # 标题优先；W9002 只报一次/行，避免同一冲突重复刷屏。
                    row_conflicts[row_index] = {
                        "context": context_side.value or "UNKNOWN",
                        "note": note_side.value or "UNKNOWN",
                    }
                    warnings.append(
                        warning(
                            ErrorCode.W9002_SIDE_CONFLICT,
                            {"source_index": row_index, "kept": context_side.value},
                        )
                    )
            elif context_side is Side.UNKNOWN and note_side is not Side.UNKNOWN:
                side = note_side

            if side is Side.UNKNOWN and self._is_multilayer(row, name_col, spec_col):
                multilayer_rows.append(row_index)
                # 多层板只做标注，不臆造面别；单面板同理保持 UNKNOWN。

            row_sides[row_index] = side

        raw.meta["row_sides"] = row_sides
        raw.meta["row_conflicts"] = row_conflicts
        raw.meta["multilayer_rows"] = multilayer_rows
        raw.meta["warnings"] = warnings
        logger.info(
            "side_segmented segments=%d rows=%d conflicts=%d multilayer=%d",
            len(segments), len(row_sides), len(warnings), len(multilayer_rows),
        )
        return segments

    @staticmethod
    def _row_text(raw: RawSheet, row_index: int) -> str:
        if row_index < 0 or row_index >= len(raw.values):
            return ""
        return " ".join(cell for cell in raw.values[row_index] if cell)

    @staticmethod
    def _side_from_text(text: str) -> Side:
        """从标题文字识别面别；A/B 同时出现时按顺序取先出现的。"""
        if not text:
            return Side.UNKNOWN
        upper = text.upper()
        a_match = re.search(SIDE_A_PATTERN, upper, re.IGNORECASE)
        b_match = re.search(SIDE_B_PATTERN, upper, re.IGNORECASE)
        if a_match and b_match:
            return Side.A if a_match.start() <= b_match.start() else Side.B
        if a_match:
            return Side.A
        if b_match:
            return Side.B
        return Side.UNKNOWN

    @staticmethod
    def _context_side(
        row_index: int, titles: List[int], mapping: Dict[int, Side]
    ) -> Side:
        """取当前行之前最近的标题行面别（段级上下文）。"""
        context = Side.UNKNOWN
        for title_row in titles:
            if title_row <= row_index:
                context = mapping[title_row]
            else:
                break
        return context

    @staticmethod
    def _note_side(row: List[str], note_col: Optional[int]) -> Side:
        """备注列行级面别提示。"""
        if note_col is None or note_col >= len(row):
            return Side.UNKNOWN
        return SideSegmenter._side_from_text(row[note_col])

    @staticmethod
    def _is_multilayer(row: List[str], name_col: Optional[int], spec_col: Optional[int]) -> bool:
        """规格/名称含层别关键词时判为多层板信号。"""
        parts: List[str] = []
        for col in (name_col, spec_col):
            if col is not None and 0 <= col < len(row):
                parts.append(row[col])
        text = " ".join(parts)
        return bool(re.search(PCB_LAYER_PATTERN, text, re.IGNORECASE))


def segment_sides(raw: RawSheet, cmap: ColumnMap) -> List[Segment]:
    """函数式入口。"""
    return SideSegmenter().segment(raw, cmap)
