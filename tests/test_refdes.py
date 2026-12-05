# -*- coding: utf-8 -*-
"""位号引擎单测（ARCH §10 R02/R03/R04/R08/R09）。

覆盖：区间展开、自然序、幂等、中英文逗号/顿号/全角空格规范化、
连续阈值合并、非法输入错误码。所有用例均为构造数据。
"""

from __future__ import annotations

import pytest

from app.core.refdes import from_text, natural_sorted, to_ranges
from app.errors import AppError, ErrorCode
from app.models import RefDesSet


class TestRangeExpansion:
    """区间展开：'-'、逗号、混排均展开为独立位号集合。"""

    def test_c33_to_c35_is_three_refdes(self):
        # Arrange / Act
        refs = from_text("C33-C35")
        # Assert
        assert refs.count() == 3
        assert [str(r) for r in refs.natural_sorted()] == ["C33", "C34", "C35"]

    def test_c9_c30_c41_c45_is_seven_refdes(self):
        refs = from_text("C9,C30,C41-C45")
        assert refs.count() == 7
        assert [str(r) for r in refs.natural_sorted()] == [
            "C9", "C30", "C41", "C42", "C43", "C44", "C45",
        ]

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("C1，C2、C3", ["C1", "C2", "C3"]),  # 中文逗号 + 顿号
            ("C1　C2 C3", ["C1", "C2", "C3"]),   # 全角空格 + 半角空格
            ("C1;C2；C3", ["C1", "C2", "C3"]),   # 中英文分号
            ("R1 - R3", ["R1", "R2", "R3"]),      # 区间两侧空格
            ("C1、C2，C3-C4", ["C1", "C2", "C3", "C4"]),  # 混排
        ],
    )
    def test_mixed_separators_normalized(self, text, expected):
        assert [str(r) for r in from_text(text).natural_sorted()] == expected

    def test_duplicate_refdes_deduped(self):
        """C1 重复出现只算一次（去重）。"""
        assert from_text("C1,C1,C2,C2").count() == 2

    def test_empty_and_whitespace_yield_empty_set(self):
        assert from_text("").count() == 0
        assert from_text("  　  ").count() == 0

    def test_numeric_cell_value_is_not_refdes(self):
        """纯数字（如序号被合并进位号列）无字母前缀，解析失败。"""
        with pytest.raises(AppError) as exc:
            from_text("123")
        assert exc.value.code is ErrorCode.E3001_REFDES_PARSE_ERROR


class TestRangeGrouping:
    """to_ranges：连续 >=3 合并，恰好 2 个保留逗号列举。"""

    def test_five_consecutive_merge_into_one_range(self):
        refs = from_text("C41,C42,C43,C44,C45")
        assert to_ranges(refs) == "C41-C45"

    def test_two_consecutive_keep_comma(self):
        """样本 R73,R74 是验收基准（Q6）：2 个不合并。"""
        assert to_ranges(from_text("R73,R74")) == "R73,R74"

    def test_three_consecutive_merge(self):
        assert to_ranges(from_text("C1,C2,C3")) == "C1-C3"

    def test_non_consecutive_keep_comma(self):
        assert to_ranges(from_text("C10,C11,C15")) == "C10,C11,C15"

    def test_threshold_two_merges_pair(self):
        """显式 threshold=2 时 2 连号也合并（可配置阈值）。"""
        assert to_ranges(from_text("R73,R74"), threshold=2) == "R73-R74"

    def test_output_only_contains_ascii_comma_and_dash(self):
        text = to_ranges(from_text("C1，C2、C3　C10-C12"))
        assert "，" not in text
        assert "、" not in text
        assert "　" not in text
        assert "," in text and "-" in text
        assert text == "C1-C3,C10-C12"

    def test_empty_set_outputs_empty_string(self):
        assert to_ranges(RefDesSet()) == ""


class TestNaturalOrder:
    """自然序：字母前缀序 + 数字数值序，覆盖样本全部前缀。"""

    def test_all_sample_prefixes_sorted(self):
        text = "USB1,RF1,FPC1,CN1,LED1,IC1,Q1,R1,L1,F1,D1,C1"
        ordered = [str(r) for r in natural_sorted(from_text(text))]
        assert ordered == [
            "C1", "CN1", "D1", "F1", "FPC1", "IC1",
            "L1", "LED1", "Q1", "R1", "RF1", "USB1",
        ]

    def test_number_is_numeric_not_lexicographic(self):
        ordered = [str(r) for r in natural_sorted(from_text("C10,C2,C1,C21,C3"))]
        assert ordered == ["C1", "C2", "C3", "C10", "C21"]

    @pytest.mark.parametrize("raw", ["c1", "C1", "  C1  ", "Ｃ１"])
    def test_prefix_case_and_fullwidth_digit_normalized(self, raw):
        assert [str(r) for r in from_text(raw).natural_sorted()] == ["C1"]


class TestIdempotence:
    """幂等：规范串再次解析得到同一集合（删 '-' 加回仍一致）。"""

    @pytest.mark.parametrize(
        "text",
        [
            "C33-C35",
            "C9,C30,C41-C45",
            "C1，C2、C3",
            "R73,R74",
            "R67-R70,R73,R74",
        ],
    )
    def test_parse_format_parse_is_stable(self, text):
        first = from_text(text)
        canonical = to_ranges(first)
        second = from_text(canonical)
        assert [str(r) for r in first.natural_sorted()] == [
            str(r) for r in second.natural_sorted()
        ]
        assert to_ranges(second) == canonical

    def test_delete_and_readd_dash_same_result(self):
        """C33-C35 与逐字列举 C33,C34,C35 整理结果完全一致。"""
        assert to_ranges(from_text("C33-C35")) == to_ranges(
            from_text("C33,C34,C35")
        )

    def test_refdes_text_not_counted_in_spec(self):
        """只解析代号字段文本；规格文字不会进入位号集合。"""
        refs = from_text("R67-R70,R73,R74")
        assert refs.count() == 6
        assert to_ranges(refs) == "R67-R70,R73,R74"


class TestInvalidInput:
    """非法区间与无法识别字符抛出带码 AppError。"""

    @pytest.mark.parametrize(
        "text,code",
        [
            ("C45-C41", ErrorCode.E3002_REFDES_RANGE_INVALID),  # 尾号小于头号
            ("C1-D3", ErrorCode.E3002_REFDES_RANGE_INVALID),    # 前缀不同
            ("@@@", ErrorCode.E3001_REFDES_PARSE_ERROR),        # 无法识别字符
            ("C1-C2-C3", ErrorCode.E3001_REFDES_PARSE_ERROR),   # 多个连字符
        ],
    )
    def test_invalid_text_raises_app_error(self, text, code):
        with pytest.raises(AppError) as exc:
            from_text(text)
        assert exc.value.code is code
        assert exc.value.to_user_message()  # 中文文案非空
