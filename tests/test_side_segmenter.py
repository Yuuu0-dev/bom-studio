# -*- coding: utf-8 -*-
"""A/B 面分段单测（ARCH §10 R10 / §4.3A）。

覆盖：标题行（段级最高优先）、备注列（行级辅助）、PCB 层兜底三级信号；
标题 vs 备注冲突 W9002（标题优先）；签字行排除；四层板判多层但不臆造面别。
"""

from __future__ import annotations

import pytest

from app.core.side_segmenter import SideSegmenter
from app.models import Side


def _segment(raw_factory, rows, cmap, *, title_rows=None, signature_rows=None):
    raw = raw_factory(
        rows, title_rows=title_rows, signature_rows=signature_rows
    )
    segments = SideSegmenter().segment(raw, cmap)
    return raw, segments


class TestTitlePriority:
    """标题行定义段级上下文，优先级最高。"""

    def test_title_rows_define_a_and_b_segments(self, raw_factory, cmap_factory):
        rows = [
            ["（A面）材料清单", "", "", "", "", "", "", ""],
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "R1", "C001", "1", "只", "电阻", "CASE01", ""],
            ["2", "R2", "C002", "1", "只", "电阻", "CASE02", ""],
            ["（B面）材料清单", "", "", "", "", "", "", ""],
            ["3", "C1", "C003", "1", "只", "电容", "CASE03", "B面"],
        ]
        cmap = cmap_factory({"NOTE": 7, "NAME": 5, "SPEC": 6}, header_row=1)
        raw, segments = _segment(raw_factory, rows, cmap, title_rows=[0, 4])

        assert {seg.side for seg in segments} >= {Side.A, Side.B}
        row_sides = raw.meta["row_sides"]
        assert row_sides[2] is Side.A
        assert row_sides[3] is Side.A
        assert row_sides[5] is Side.B
        # 标题行本身不参与物料行侧别字典
        assert 0 not in row_sides and 4 not in row_sides

    def test_top_bottom_english_titles(self, raw_factory, cmap_factory):
        rows = [
            ["Top Side BOM", "", "", "", "", "", "", ""],
            ["1", "R1", "C001", "1", "只", "电阻", "CASE01", ""],
            ["Bottom Side BOM", "", "", "", "", "", "", ""],
            ["2", "R2", "C002", "1", "只", "电阻", "CASE02", ""],
        ]
        cmap = cmap_factory({"NOTE": 7, "NAME": 5, "SPEC": 6})
        raw, _ = _segment(raw_factory, rows, cmap, title_rows=[0, 2])
        assert raw.meta["row_sides"][1] is Side.A
        assert raw.meta["row_sides"][3] is Side.B


class TestNoteSide:
    """备注列为行级辅助判据。"""

    def test_note_side_used_without_title(self, raw_factory, cmap_factory):
        rows = [
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "R1", "C001", "1", "只", "电阻", "CASE01", "B面"],
            ["2", "R2", "C002", "1", "只", "电阻", "CASE02", "B面"],
        ]
        cmap = cmap_factory({"NOTE": 7, "NAME": 5, "SPEC": 6}, header_row=0)
        raw, _ = _segment(raw_factory, rows, cmap)
        assert raw.meta["row_sides"][1] is Side.B
        assert raw.meta["row_sides"][2] is Side.B


class TestConflict:
    """标题与备注冲突：标题优先，发 W9002，每行只报一次。"""

    def test_title_wins_and_warns_once(self, raw_factory, cmap_factory):
        rows = [
            ["（A面）材料清单", "", "", "", "", "", "", ""],
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "R1", "C001", "1", "只", "电阻", "CASE01", "B面"],
            ["2", "R2", "C002", "1", "只", "电阻", "CASE02", "B面"],
        ]
        cmap = cmap_factory({"NOTE": 7, "NAME": 5, "SPEC": 6}, header_row=1)
        raw, _ = _segment(raw_factory, rows, cmap, title_rows=[0])

        # 标题优先：两行都保持 A
        assert raw.meta["row_sides"][2] is Side.A
        assert raw.meta["row_sides"][3] is Side.A
        conflicts = raw.meta["row_conflicts"]
        assert conflicts[2] == {"context": "A", "note": "B"}
        assert len(raw.meta["warnings"]) == 2
        assert all(w["code"] == "W9002" for w in raw.meta["warnings"])

    def test_no_conflict_when_note_matches_title(self, raw_factory, cmap_factory):
        rows = [
            ["（B面）材料清单", "", "", "", "", "", "", ""],
            ["1", "R1", "C001", "1", "只", "电阻", "CASE01", "B面"],
        ]
        cmap = cmap_factory({"NOTE": 7, "NAME": 5, "SPEC": 6})
        raw, _ = _segment(raw_factory, rows, cmap, title_rows=[0])
        assert raw.meta["row_sides"][1] is Side.B
        assert raw.meta["warnings"] == []


class TestSignatureAndSignature:
    """签字行/伪行排除；多层板只标注不臆造面别。"""

    def test_signature_rows_excluded(self, raw_factory, cmap_factory):
        rows = [
            ["（A面）材料清单", "", "", "", "", "", "", ""],
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "R1", "C001", "1", "只", "电阻", "CASE01", ""],
            ["编制：测试  审核：测试", "", "", "", "", "", "", ""],
            ["2", "R2", "C002", "1", "只", "电阻", "CASE02", ""],
        ]
        cmap = cmap_factory({"NOTE": 7, "NAME": 5, "SPEC": 6}, header_row=1)
        raw, _ = _segment(
            raw_factory, rows, cmap, title_rows=[0], signature_rows=[3]
        )
        assert 3 not in raw.meta["row_sides"]
        assert raw.meta["row_sides"][2] is Side.A
        assert raw.meta["row_sides"][4] is Side.A

    def test_multilayer_board_marked_but_side_unknown(self, raw_factory, cmap_factory):
        rows = [
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "R1", "C001", "1", "块", "线路板", "四层板 CASE01", ""],
            ["2", "R2", "C002", "1", "只", "电阻", "CASE02", ""],
        ]
        cmap = cmap_factory({"NOTE": 7, "NAME": 5, "SPEC": 6}, header_row=0)
        raw, _ = _segment(raw_factory, rows, cmap)
        assert 1 in raw.meta["multilayer_rows"]
        # 多层板信号只做标注，行侧别保持 UNKNOWN（不强行分面）
        assert raw.meta["row_sides"][1] is Side.UNKNOWN
        assert raw.meta["row_sides"][2] is Side.UNKNOWN


class TestSideTextRecognition:
    """标题文本识别：中文/英文/正反义，A/B 同时出现取先出现者。"""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("（A面）材料清单", Side.A),
            ("(B面) BOM", Side.B),
            ("Top Side", Side.A),
            ("Bottom Layer", Side.B),
            ("顶层清单", Side.A),
            ("反面清单", Side.B),
            ("XT-2620-Z VER1.1", Side.UNKNOWN),
            ("A面 B面 混排", Side.A),
        ],
    )
    def test_side_from_text(self, text, expected):
        assert SideSegmenter._side_from_text(text) is expected
