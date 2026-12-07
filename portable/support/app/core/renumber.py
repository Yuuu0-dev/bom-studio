# -*- coding: utf-8 -*-
"""序号重排与用量重算：两者都是派生字段，永不信任输入值。

无论源表中间/两头增删改行，每次 process() 都从零重算：
主供行按面序 A→B、面内保持源行序 -> seq=1..N；qty := refdes.count()。
替代行不占序号、不分配用量。
"""

from __future__ import annotations

from app.logging_conf import get_logger
from app.models import BomDocument, RowType

logger = get_logger("renumber")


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

    def recompute_qty(self, doc: BomDocument) -> None:
        """用量 = 位号数；替代行置 0。"""
        for row in doc.rows:
            if row.row_type is RowType.MAIN:
                row.qty = float(row.refdes.count())
            else:
                row.qty = 0.0
        logger.info("qty_recomputed main=%d", sum(1 for row in doc.rows if row.row_type is RowType.MAIN))


def renumber_rows(doc: BomDocument) -> None:
    """函数式入口。"""
    Renumberer().renumber(doc)


def recompute_quantities(doc: BomDocument) -> None:
    """函数式入口。"""
    Renumberer().recompute_qty(doc)
