# -*- coding: utf-8 -*-
"""序号重排与用量重算：两者都是派生字段，永不信任输入值。

无论源表中间/两头增删改行，每次 process() 都从零重算：
主供行按面序 A→B、面内保持源行序 -> seq=1..N；qty := refdes.count()。
替代行不占序号、不分配用量。
"""

from __future__ import annotations

import re
import unicodedata
from typing import List

from app.logging_conf import get_logger
from app.models import BomDocument, RowType

logger = get_logger("renumber")


def _spec_family(spec: str) -> str:
    """规格"族"：去掉数值后的封装/精度模板。

    例如 ``220Ω-0603,5%,1/10W`` 与 ``120Ω-0603,5%,1/10W`` 同族
    ``-0603,5%,1/10W``；只有同族行之间才按数值排序，避免打乱不同器件。
    """
    text = unicodedata.normalize("NFKC", str(spec or "")).strip().lower()
    # 去掉开头的数值+单位（100Ω / 2.2k / 0Ω / 49.9Ω）
    text = re.sub(r"^\s*\d+(?:\.\d+)?\s*(?:ω|Ω|k|m|r)?\s*", "", text)
    return re.sub(r"\s+", "", text)


def _spec_value(spec: str) -> float:
    """规格开头的数值归一化成欧姆，用于同族升序。解析不到返回 -1（排最后）。"""
    text = unicodedata.normalize("NFKC", str(spec or "")).strip().lower()
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(ω|Ω|k|m|r)?", text)
    if not m:
        return -1.0
    value = float(m.group(1))
    unit = (m.group(2) or "").lower()
    if unit == "k":
        value *= 1000
    elif unit == "m":
        value *= 1_000_000
    return value


class Renumberer:
    """序号/用量重算器。"""

    def renumber(self, doc: BomDocument) -> None:
        """主供行确定性重排。"""
        main_rows = [row for row in doc.rows if row.row_type is RowType.MAIN]
        side_split = bool(doc.meta.get("side_split", True))
        if side_split:
            ordered = sorted(
                main_rows,
                key=lambda row: (row.side.rank, row.source_index),
            )
        else:
            ordered = sorted(main_rows, key=lambda row: row.source_index)

        for sequence, row in enumerate(ordered, start=1):
            row.seq = sequence
        for row in doc.rows:
            if row.row_type is not RowType.MAIN:
                row.seq = 0
        logger.info("renumbered count=%d side_split=%s", len(ordered), side_split)

    def sort_by_spec_value(self, doc: BomDocument) -> None:
        """问题2：同规格族内按数值升序（100Ω→120Ω→220Ω）。

        只重排"连续相邻、规格族相同"的主供行块，替代料跟随其主供整体移动，
        不同族/不同面保持原顺序，避免把清单按数值全局打乱。
        """
        rows = doc.rows
        # 主供行索引序列（保持面分段：只在同一 side 内做连续块排序）。
        i = 0
        moved = 0
        while i < len(rows):
            row = rows[i]
            if row.row_type is not RowType.MAIN:
                i += 1
                continue
            family = _spec_family(row.spec)
            if not family:
                i += 1
                continue
            # 找连续主供块：后续主供同族同面，中间可夹替代料。
            block: List[int] = []
            j = i
            last_main = i
            while j < len(rows):
                cur = rows[j]
                if cur.row_type is RowType.MAIN:
                    if _spec_family(cur.spec) != family or cur.side != row.side:
                        break
                    last_main = j
                    block.append(j)
                j += 1
            if len(block) >= 2:
                # 每块 = 主供 + 其后的替代料；按规格数值升序重排块。
                units: List[List[int]] = []
                for pos, main_idx in enumerate(block):
                    end = block[pos + 1] if pos + 1 < len(block) else last_main + 1
                    # 块终点：下一个主供之前（含其替代料）。
                    if pos + 1 < len(block):
                        end = block[pos + 1]
                    else:
                        end = main_idx + 1
                        while end < len(rows) and rows[end].row_type is not RowType.MAIN:
                            end += 1
                    units.append(list(range(main_idx, end)))
                order = sorted(
                    range(len(units)),
                    key=lambda k: (_spec_value(rows[units[k][0]].spec), units[k][0]),
                )
                new_rows: List[object] = []
                for k in order:
                    new_rows.extend(rows[idx] for idx in units[k])
                start = units[0][0]
                end = units[-1][-1] + 1
                rows[start:end] = new_rows
                moved += len(units)
                i = end
            else:
                i += 1
        logger.info("spec_sorted units=%d", moved)

    def recompute_qty(self, doc: BomDocument) -> None:
        """用量 = 位号数；替代行置 0。"""
        for row in doc.rows:
            if row.row_type is RowType.MAIN:
                # 线路板行无位号但按 1 块计（对齐规范清单模板 R86）。
                row.qty = 1.0 if row.name == "线路板" else float(row.refdes.count())
            else:
                row.qty = 0.0
        logger.info("qty_recomputed main=%d", sum(1 for row in doc.rows if row.row_type is RowType.MAIN))


def renumber_rows(doc: BomDocument) -> None:
    """函数式入口。"""
    Renumberer().renumber(doc)


def recompute_quantities(doc: BomDocument) -> None:
    """函数式入口。"""
    Renumberer().recompute_qty(doc)
