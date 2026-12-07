# -*- coding: utf-8 -*-
"""替代料关联单测（ARCH §10 R05 / §4.3A）。

覆盖：空序号+空代号+非空编码的行跟随最近主供；连续多替代行按二供/三供顺序；
签字行（空序号空代号但无编码/有签字关键词）不得误判为替代料；
无主供可挂的替代行保留 ALT 并发 W9003；替代行不占序号、不分配用量。
"""

from __future__ import annotations

import pytest

from app.core.alt_linker import AltLinker
from app.errors import ErrorCode
from app.models import BomRow, ColumnMap, RowType, Side


def _main(index, seq="1", refdes="Q16", code="103170", name="三极管", spec="长晶"):
    """构造主供行（有序号、有代号、有编码）。"""
    return BomRow(
        source_index=index,
        row_type=RowType.MAIN,
        side=Side.A,
        code=code,
        name=name,
        spec=spec,
        source_seq_text=seq,
        source_refdes_text=refdes,
        qty=3.0,
    )


def _candidate(index, *, seq="", refdes="", code="103200", name="三极管", spec="长晶", note=""):
    """构造待判定的跟随行（默认空序号空代号有编码 → 替代料）。"""
    return BomRow(
        source_index=index,
        row_type=RowType.MAIN,  # link 之前尚未分类，默认 MAIN
        side=Side.A,
        code=code,
        name=name,
        spec=spec,
        note=note,
        source_seq_text=seq,
        source_refdes_text=refdes,
    )


@pytest.fixture
def cmap():
    return ColumnMap(index_by_role={"CODE": 2, "SEQ": 0, "REF_DES": 1})


class TestAltFollowing:
    """空序号空代号有编码 → 挂到最近主供。"""

    def test_single_alt_follows_main(self, cmap):
        main = _main(5)
        alt = _candidate(6)
        rows = AltLinker().link([main, alt], cmap)

        assert rows[1].row_type is RowType.ALT
        assert rows[1].qty == 0.0
        assert rows[1].refdes_text == ""
        assert len(main.alternatives) == 1
        assert main.alternatives[0].code == "103200"
        assert main.alternatives[0].spec == "长晶"
        assert main.alternatives[0].order == 0

    def test_main_row_still_main(self, cmap):
        main = _main(5)
        rows = AltLinker().link([main], cmap)
        assert rows[0].row_type is RowType.MAIN
        assert rows[0].alternatives == []

    def test_multiple_alts_in_order(self, cmap):
        """连续多个替代行按出现顺序为二供、三供。"""
        main = _main(5)
        alt2 = _candidate(6, code="103200")
        alt3 = _candidate(7, code="103250", spec="华晶")
        AltLinker().link([main, alt2, alt3], cmap)

        assert [m.code for m in main.alternatives] == ["103200", "103250"]
        assert [m.order for m in main.alternatives] == [0, 1]

    def test_alt_after_main_then_new_main(self, cmap):
        """替代料只挂到紧邻前一条主供，不影响后续主供。"""
        main1 = _main(5, code="103170")
        alt = _candidate(6, code="103200")
        main2 = _main(7, seq="7", refdes="Q18", code="103300")
        AltLinker().link([main1, alt, main2], cmap)

        assert [m.code for m in main1.alternatives] == ["103200"]
        assert main2.alternatives == []
        assert main2.row_type is RowType.MAIN

    def test_main_with_empty_seq_but_refdes_not_alt(self, cmap):
        """空序号但有代号 → 仍是主供（样本 R6 空序号行）。"""
        row = _candidate(6, seq="", refdes="R9,R10", code="C003")
        rows = AltLinker().link([row], cmap)
        assert rows[0].row_type is RowType.MAIN


class TestSignatureDistinction:
    """签字行/元信息行不被误判为替代料。"""

    @pytest.mark.parametrize(
        "row_type",
        [RowType.SIGNATURE, RowType.TITLE, RowType.META],
    )
    def test_special_rows_skipped(self, cmap, row_type):
        row = _candidate(3, code="")  # 无编码的签字行
        row.row_type = row_type
        rows = AltLinker().link([row], cmap)
        assert rows[0].row_type is row_type

    def test_empty_code_row_not_alt(self, cmap):
        """v1.1：空序号+空代号+无编码但有名称/规格 → 判 ALT（规范清单替代料形态）。

        规范清单（XT-2625-Z）中 r33/r35/r47/r66 等替代料行子件编码为空，
        但保留了子件名称与规格；这类行必须判 ALT 才能在主供/替代料之间合并
        A/B/D/E 列。真正不判 ALT 的是"完全无物料内容"的空行与签字行。
        """
        row = _candidate(3, code="")
        rows = AltLinker().link([row], cmap)
        assert rows[0].row_type is RowType.ALT

    def test_fully_blank_row_not_alt(self, cmap):
        """空序号+空代号+无任何物料内容 → 不判 ALT。"""
        row = _candidate(3, code="", name="", spec="")
        rows = AltLinker().link([row], cmap)
        assert rows[0].row_type is RowType.MAIN

    def test_signature_no_code_even_with_keywords(self, cmap):
        row = _candidate(4, code="", name="编制：测试  审核：测试")
        rows = AltLinker().link([row], cmap)
        assert rows[0].row_type is RowType.MAIN


class TestUncertainAlt:
    """无主供可挂的替代料：保留 ALT、备注提示、发 W9003。"""

    def test_alt_without_main_flagged(self, cmap):
        alt = _candidate(1, code="103200")
        rows = AltLinker().link([alt], cmap)

        assert rows[0].row_type is RowType.ALT
        assert "替代料归属待复核" in rows[0].note
        warns = AltLinker().warnings(rows)
        assert len(warns) == 1
        assert warns[0]["code"] == ErrorCode.W9003_ALT_LINK_UNCERTAIN.value
        assert warns[0]["detail"]["source_index"] == 1

    def test_linked_alt_no_warning(self, cmap):
        main = _main(5)
        alt = _candidate(6)
        rows = AltLinker().link([main, alt], cmap)
        assert AltLinker().warnings(rows) == []

    def test_warning_marker_not_duplicated(self, cmap):
        alt = _candidate(1, note="替代料归属待复核")
        rows = AltLinker().link([alt], cmap)
        assert rows[0].note.count("替代料归属待复核") == 1


class TestAltNoCodeColumn:
    """编码列缺失时，任何行都不能判为替代料。"""

    def test_missing_code_column(self):
        cmap_no_code = ColumnMap(index_by_role={"SEQ": 0, "REF_DES": 1})
        alt = _candidate(6)
        rows = AltLinker().link([alt], cmap_no_code)
        assert rows[0].row_type is RowType.MAIN
