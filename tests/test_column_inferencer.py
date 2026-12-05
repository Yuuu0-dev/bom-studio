# -*- coding: utf-8 -*-
"""列语义推断单测（ARCH §10 R14 / L04）。

四类构造用例：①任意中英命名 ②文本格式数字 ③全角字符 ④序号/单价/坐标干扰列。
断言字段身份由内容不变量决定、表头仅弱提示、数字列负向排除。
"""

from __future__ import annotations

import pytest

from app.core.column_inferencer import ColumnInferencer
from app.errors import AppError, ErrorCode
from app.models import RawSheet, parse_number


def _infer(raw_factory, rows, *, title_rows=None):
    raw = raw_factory(rows, title_rows=title_rows)
    return ColumnInferencer().infer(raw)


class TestChineseHeaders:
    """标准中文本例：关键列映射到正确列号。"""

    def test_standard_chinese_bom(self, raw_factory):
        rows = [
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "R1", "C001", "2", "只", "贴片电阻", "CASE01-0402", ""],
            ["2", "R2", "C002", "3", "只", "贴片电阻", "CASE02-0603", ""],
            ["3", "C1-C3", "C003", "3", "只", "贴片电容", "CASE03-0603", ""],
            ["4", "D1", "C004", "1", "只", "二极管", "CASE04-SOD", ""],
            ["5", "Q1", "C005", "1", "只", "三极管", "CASE05-SOT", ""],
            ["6", "IC1", "C006", "1", "只", "芯片", "CASE06-QFN", ""],
        ]
        cmap = _infer(raw_factory, rows)
        assert cmap.header_row == 0
        assert cmap.get("REF_DES") == 1
        assert cmap.get("CODE") == 2
        assert cmap.get("QTY") == 3
        assert cmap.get("SEQ") == 0
        assert cmap.get("UNIT") == 4
        assert cmap.get("NAME") == 5
        assert cmap.get("SPEC") == 6
        assert cmap.confidence["REF_DES"] >= 0.6


class TestArbitraryEnglishHeaders:
    """①任意中英命名：英文/带空格表头也命中，列序可不同。"""

    def test_english_headers_and_shuffled_order(self, raw_factory):
        rows = [
            ["Ref Des", "Qty", "Part Number", "No", "Unit", "Name", "Spec", "Remark"],
            ["R1,R2", "2", "PN-001", "1", "PCS", "Resistor", "RES-0402", "note1"],
            ["C1-C3", "3", "PN-002", "2", "PCS", "Capacitor", "CAP-0603", "note2"],
            ["D1", "1", "PN-003", "3", "PCS", "Diode", "DIO-SOD", "note3"],
            ["Q1", "1", "PN-004", "4", "PCS", "Transistor", "TRI-SOT", "note4"],
            ["IC1", "1", "PN-005", "5", "PCS", "Chip", "IC-QFN", "note5"],
        ]
        cmap = _infer(raw_factory, rows)
        assert cmap.get("REF_DES") == 0
        assert cmap.get("QTY") == 1
        assert cmap.get("CODE") == 2
        assert cmap.get("SEQ") == 3

    def test_code_column_with_leading_zero_not_refdes(self, raw_factory):
        """C001 这类前导零编码不被当成位号列（内容不变量消歧）。"""
        rows = [
            ["Designator", "Material Code", "Quantity", "Seq", "Unit", "Name", "Spec", "Note"],
            ["R1", "C001", "1", "1", "只", "电阻", "RES-0402", ""],
            ["R2", "C002", "1", "2", "只", "电阻", "RES-0402", ""],
            ["C1", "C003", "1", "3", "只", "电容", "CAP-0603", ""],
            ["C2", "C004", "1", "4", "只", "电容", "CAP-0603", ""],
        ]
        cmap = _infer(raw_factory, rows)
        assert cmap.get("REF_DES") == 0
        assert cmap.get("CODE") == 1

    @pytest.mark.parametrize(
        "codes",
        [
            ["016020", "011001", "113032", "082132"],       # 纯数字长码（含前导零）
            ["113032-1", "135450", "043099", "011001"],      # 数字码 + 连字符料号
        ],
    )
    def test_pure_numeric_long_code_column(self, raw_factory, codes):
        """纯数字长码/带连字符料号识别为 CODE，不被当成位号或用量。

        对应真实样本编码 016020 / 011001 / 113032-1 等；序号 1..N 小整数
        仍不误判为编码。
        """
        rows = [
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "R43", codes[0], "1", "只", "电阻", "CASE01", ""],
            ["2", "R1,R2", codes[1], "2", "只", "电阻", "CASE02", ""],
            ["3", "C1-C3", codes[2], "3", "只", "电容", "CASE03", ""],
            ["4", "D1", codes[3], "1", "只", "二极管", "CASE04", ""],
        ]
        cmap = _infer(raw_factory, rows)
        assert cmap.get("CODE") == 2
        assert cmap.get("REF_DES") == 1
        assert cmap.get("SEQ") == 0
        assert cmap.get("QTY") == 3


class TestTextFormattedNumbers:
    """②文本格式数字：字符串/带单位/全角数字都被 parse_number 正确解析。"""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("2", 2.0),
            ("2只", 2.0),
            ("３", 3.0),       # 全角数字
            ("１,０００", 1000.0),  # 全角数字 + 千分位
            ("2 pcs", 2.0),
            ("abc", None),
        ],
    )
    def test_parse_number_variants(self, text, expected):
        assert parse_number(text) == expected

    def test_qty_column_of_text_numbers_inferred(self, raw_factory):
        rows = [
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "R1,R2", "C001", "２只", "只", "贴片电阻", "CASE01-0402", ""],
            ["2", "R5-R7", "C002", "3只", "只", "贴片电阻", "CASE02-0603", ""],
            ["3", "C1-C3", "C003", "３", "只", "贴片电容", "CASE03-0603", ""],
            ["4", "D1", "C004", "1", "只", "二极管", "CASE04-SOD", ""],
            ["5", "Q1", "C005", "1", "只", "三极管", "CASE05-SOT", ""],
        ]
        cmap = _infer(raw_factory, rows)
        assert cmap.get("QTY") == 3
        assert cmap.get("REF_DES") == 1


class TestFullwidthCharacters:
    """③全角字符：全角逗号/顿号/全角数字的位号列仍被识别。"""

    def test_fullwidth_refdes_column(self, raw_factory):
        rows = [
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["1", "Ｃ１，Ｃ２、Ｃ３", "Ｃ００１", "３", "只", "贴片电容", "ＣＡＳＥ０１", "全角"],
            ["2", "Ｒ１-Ｒ３", "Ｃ００２", "３", "只", "贴片电阻", "ＣＡＳＥ０２", "全角"],
            ["3", "Ｄ１", "Ｃ００３", "１", "只", "二极管", "ＣＡＳＥ０３", "全角"],
            ["4", "Ｑ１", "Ｃ００４", "１", "只", "三极管", "ＣＡＳＥ０４", "全角"],
            ["5", "ＩＣ１", "Ｃ００５", "１", "只", "芯片", "ＣＡＳＥ０５", "全角"],
        ]
        cmap = _infer(raw_factory, rows)
        assert cmap.get("REF_DES") == 1
        assert cmap.get("QTY") == 3

    def test_fullwidth_digit_header_alias(self, raw_factory):
        """NFKC 归一后表头别名仍可命中（弱提示）。"""
        rows = [
            ["序号", "代號", "子件编码", "用量", "单位", "名称", "规格", "备注"],
            ["1", "R1", "C001", "1", "只", "电阻", "CASE01", ""],
            ["2", "R2", "C002", "1", "只", "电阻", "CASE02", ""],
            ["3", "C1", "C003", "1", "只", "电容", "CASE03", ""],
            ["4", "C2", "C004", "1", "只", "电容", "CASE04", ""],
        ]
        # 繁体"代號"内容仍全为位号，按内容不变量也应识别为 REF_DES。
        cmap = _infer(raw_factory, rows)
        assert cmap.get("REF_DES") == 1


class TestNumericDistractors:
    """④序号/单价/坐标数字列不得误判为用量。"""

    def test_price_and_coordinate_not_qty(self, raw_factory):
        rows = [
            ["序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注", "单价", "X坐标", "Y坐标"],
            ["1", "R1,R2", "C001", "2", "只", "贴片电阻", "CASE01-0402", "", "12.5", "10", "20"],
            ["2", "R5-R7", "C002", "3", "只", "贴片电阻", "CASE02-0603", "", "8.0", "11", "21"],
            ["3", "C1-C3", "C003", "3", "只", "贴片电容", "CASE03-0603", "", "5.5", "12", "22"],
            ["4", "D1", "C004", "1", "只", "二极管", "CASE04-SOD", "", "3.2", "13", "23"],
            ["5", "Q1", "C005", "1", "只", "三极管", "CASE05-SOT", "", "2.1", "14", "24"],
            ["6", "IC1", "C006", "1", "只", "芯片", "CASE06-QFN", "", "9.9", "15", "25"],
        ]
        cmap = _infer(raw_factory, rows)
        assert cmap.get("QTY") == 3
        assert cmap.get("SEQ") == 0
        assert cmap.get("REF_DES") == 1
        assert cmap.confidence["QTY"] >= 0.6


class TestErrorsAndMeta:
    """异常路径：空表、低置信度、歧义列。"""

    def test_empty_sheet_raises_e1001(self, raw_factory):
        with pytest.raises(AppError) as exc:
            _infer(raw_factory, [["", "", ""]])
        assert exc.value.code is ErrorCode.E1001_EMPTY_SHEET

    def test_no_refdes_column_raises_e2001(self, raw_factory):
        """全是文本说明、无位号/编码/用量结构 → 关键列置信度不足。"""
        rows = [
            ["说明", "描述", "备注"],
            ["这是第一段说明文字", "这是第二段描述文字", "备注信息一"],
            ["这是第三段说明文字", "这是第四段描述文字", "备注信息二"],
            ["这是第五段说明文字", "这是第六段描述文字", "备注信息三"],
        ]
        with pytest.raises(AppError) as exc:
            _infer(raw_factory, rows)
        assert exc.value.code in (
            ErrorCode.E2001_COLUMN_INFER_LOW,
            ErrorCode.E2002_AMBIGUOUS_COLUMN,
        )

    def test_two_ambiguous_refdes_columns_raise_e2002(self, raw_factory):
        """两列内容都是位号、表头别名强度相同 → 歧义 E2002。"""
        rows = [
            ["位号A", "位号B", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注"],
            ["R1", "C1", "C001", "1", "只", "电阻", "CASE01", ""],
            ["R2", "C2", "C002", "1", "只", "电阻", "CASE02", ""],
            ["R3", "C3", "C003", "1", "只", "电容", "CASE03", ""],
            ["R4", "C4", "C004", "1", "只", "电容", "CASE04", ""],
            ["R5", "C5", "C005", "1", "只", "二极管", "CASE05", ""],
        ]
        with pytest.raises(AppError) as exc:
            _infer(raw_factory, rows)
        assert exc.value.code is ErrorCode.E2002_AMBIGUOUS_COLUMN
