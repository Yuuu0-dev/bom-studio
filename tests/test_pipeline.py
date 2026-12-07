# -*- coding: utf-8 -*-
"""端到端回归（ARCH §10 R01/R02/R04/R05/R06/R07/R09/R10/R11）。

用构造样本 tests/synthetic_BOM_cases.xls 跑 BomStudioService.process()：
验证 9 主供行 / 1 替代行 / A-B 分段 / 位号规范 / 用量=位号数 /
序号 1..N / 公式列齐全；再验证 --no-formula 静态模式只写 9 列；
最后验证魔数识别：文件名前导空格、后缀写错仍按内容识别。
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.config import FORMULA_HEADERS, STANDARD_HEADERS
from app.core.format_detector import FormatDetector
from app.core.pipeline import BomStudioService
from app.errors import AppError, ErrorCode
from app.models import ProcessOptions, ProcessResult, RowType, Side


@pytest.fixture
def processed(synthetic_xls):
    """默认（公式增强）流水线处理结果。"""
    return BomStudioService(ProcessOptions()).process(str(synthetic_xls))


class TestEndToEnd:
    """构造样本全链路结果核对。"""

    def test_row_counts(self, processed):
        assert isinstance(processed, ProcessResult)
        assert processed.ok is True
        assert processed.stats["main_rows"] == 9
        assert processed.stats["alt_rows"] == 1
        assert processed.stats["skipped_signature"] == 1

    def test_a_b_segments(self, processed):
        sides = {seg.side for seg in processed.document.segments}
        assert Side.A in sides and Side.B in sides
        # A 面在前，B 面在后
        first_a = next(i for i, s in enumerate(processed.document.segments) if s.side is Side.A)
        first_b = next(i for i, s in enumerate(processed.document.segments) if s.side is Side.B)
        assert first_a < first_b

    def test_main_sequence_is_one_to_n(self, processed):
        mains = [r for r in processed.document.rows if r.row_type is RowType.MAIN]
        assert [r.seq for r in mains] == list(range(1, 10))
        # A 面 7 条主供，B 面 2 条主供，面序 A→B
        assert [r.side for r in mains] == [Side.A] * 7 + [Side.B] * 2

    def test_refdes_canonical_and_english_comma(self, processed):
        by_code = {r.code: r.refdes_text for r in processed.document.rows if r.row_type is RowType.MAIN}
        assert by_code["C001"] == "R1,R2"        # 连续 2 个保留逗号
        assert by_code["C002"] == "R5-R7"        # 连续 3 个合并区间
        assert by_code["C003"] == "R9,R10"       # 空序号行仍为主供
        assert by_code["C004"] == "C1-C3"        # 中文逗号/顿号 → 规范区间
        assert by_code["C005"] == "C10-C12,C15"  # 区间 + 单号
        for text in by_code.values():
            assert "，" not in text and "、" not in text and "　" not in text

    def test_qty_equals_refdes_count(self, processed):
        for row in processed.document.rows:
            if row.row_type is RowType.MAIN:
                assert int(row.qty) == row.refdes.count()
            else:
                assert row.qty == 0.0

    def test_alt_linked_to_previous_main(self, processed):
        alts = [r for r in processed.document.rows if r.row_type is RowType.ALT]
        assert len(alts) == 1
        assert alts[0].code == "C006"
        assert alts[0].seq == 0
        mains = [r for r in processed.document.rows if r.row_type is RowType.MAIN]
        owner = next(r for r in mains if r.code == "C005")
        assert [m.code for m in owner.alternatives] == ["C006"]

    def test_warnings_include_signature_skipped(self, processed):
        codes = {w["code"] for w in processed.warnings}
        assert ErrorCode.W9004_SIGNATURE_SKIPPED.value in codes


class TestExportModes:
    """导出：公式增强版列齐全；静态版只写 9 列。"""

    def test_formula_enhanced_headers_complete(self, processed, out_dir):
        service = BomStudioService(ProcessOptions())
        target = service.export(processed, str(out_dir))
        assert Path(target).is_file()

        wb = load_workbook(target, data_only=False)
        ws = wb.active
        header_row = 3  # 表头在第 3 行（1-based），数据从第 4 行开始
        headers = [ws.cell(row=header_row, column=c).value for c in range(1, 16)]
        assert headers == list(STANDARD_HEADERS) + list(FORMULA_HEADERS)
        # 数据行数 = 主供 + 替代 = 10
        assert ws.cell(row=4, column=3).value == "R1,R2"
        # B/I/J/K/L/M/N/O 至少出现公式/校验内容
        assert str(ws.cell(row=4, column=2).value).startswith("=")  # B 序号公式
        assert str(ws.cell(row=4, column=10).value).startswith("=")  # J 令牌公式
        assert str(ws.cell(row=4, column=12).value).startswith("=")  # L 校验值
        assert str(ws.cell(row=4, column=14).value).startswith("=")  # N 变更哨兵
        wb.close()

    def test_no_formula_static_only_nine_columns(self, synthetic_xls, out_dir):
        opts = ProcessOptions(formula_enhanced=False)
        service = BomStudioService(opts)
        result = service.process(str(synthetic_xls))
        target = service.export(result, str(out_dir / "static"))

        wb = load_workbook(target, data_only=False)
        ws = wb.active
        headers = [ws.cell(row=3, column=c).value for c in range(1, 16)]
        assert headers[:9] == list(STANDARD_HEADERS)
        assert headers[9:] == [None] * 6  # 公式增强列不存在
        assert ws.cell(row=4, column=3).value == "R1,R2"
        wb.close()

    def test_export_never_overwrites_source(self, synthetic_xls, processed, out_dir):
        # 输出路径显式指向源文件 → E5002
        service = BomStudioService(ProcessOptions())
        with pytest.raises(AppError) as exc:
            service.export(processed, str(synthetic_xls))
        assert exc.value.code is ErrorCode.E5002_OUTPUT_PATH_INVALID


class TestFormatMagicDetection:
    """魔数识别（R11）：文件名前导空格、后缀写错仍按内容识别。"""

    def test_leading_and_trailing_spaces_in_filename(self, copied_sample):
        spaced = copied_sample("   synthetic_BOM_cases.xls   ")
        assert FormatDetector().detect(str(spaced)) == "xls"

    def test_wrong_suffix_detected_by_magic(self, copied_sample):
        # 内容实为 xls，后缀写成 .xlsx，仍判为 xls
        mislabeled = copied_sample("mislabeled.xlsx")
        assert FormatDetector().detect(str(mislabeled)) == "xls"

    def test_end_to_end_with_mislabeled_suffix(self, copied_sample, out_dir):
        mislabeled = copied_sample("mislabeled.xlsx")
        result = BomStudioService(ProcessOptions()).process(str(mislabeled))
        assert result.document.format == "xls"
        assert result.stats["main_rows"] == 9

    def test_non_excel_file_rejected(self, out_dir):
        fake = out_dir / "not_excel.xlsx"
        fake.write_text("this is not an excel file", encoding="utf-8")
        with pytest.raises(AppError) as exc:
            FormatDetector().detect(str(fake))
        assert exc.value.code is ErrorCode.E0002_UNSUPPORTED_FORMAT

    def test_missing_file_error(self, out_dir):
        with pytest.raises(AppError) as exc:
            FormatDetector().detect(str(out_dir / "missing.xls"))
        assert exc.value.code is ErrorCode.E0001_FILE_NOT_FOUND


class TestCLI:
    """CLI 通道与 GUI 共用同一服务，--no-formula 走静态模式。"""

    @pytest.mark.parametrize("no_formula", [False, True])
    def test_cli_process_and_export(self, synthetic_xls, out_dir, no_formula):
        import sys

        from app.cli import main as cli_main

        out = out_dir / ("static" if no_formula else "enhanced")
        argv = ["--cli", str(synthetic_xls), "--out", str(out)]
        if no_formula:
            argv.append("--no-formula")
        code = cli_main(argv)
        assert code == 0

        produced = list(out.glob("*.xlsx"))
        assert len(produced) == 1
        wb = load_workbook(produced[0], data_only=False)
        ws = wb.active
        headers = [ws.cell(row=3, column=c).value for c in range(1, 16)]
        if no_formula:
            assert headers[:9] == list(STANDARD_HEADERS)
            assert headers[9] is None
        else:
            assert headers == list(STANDARD_HEADERS) + list(FORMULA_HEADERS)
        wb.close()


class TestRealSampleRegression:
    """真实标准样本回归（只读原件，输出写 tests/out/）。

    样本：XT-2631-X1（七寸屏）显示板材料清单.xls
    验收基准（team-lead 冒烟）：84 主供 / 7 替代 / 5 签字 / A-B 两段 /
    序号 1..84 / 位号区间与用量正确。
    若文件不存在则 skip，保证套件在任意环境可运行。
    """

    @pytest.fixture
    def real_result(self, real_sample_xls):
        if real_sample_xls is None:
            pytest.skip("真实样本不存在（可用 BOMSTUDIO_REAL_SAMPLE 指定路径）")
        return BomStudioService(ProcessOptions()).process(str(real_sample_xls))

    def test_real_row_counts(self, real_result):
        stats = real_result.stats
        # v1.2：板子信息行（线路板/拼板尺寸）作为独立物料行保留在编制行前一行。
        assert stats["main_rows"] == 85  # 原 84 + 线路板 1 行
        assert stats["alt_rows"] == 7
        assert stats["skipped_signature"] == 5

    def test_real_ab_segments(self, real_result):
        segments = real_result.document.segments
        titled = [s for s in segments if s.source == "title"]
        assert [s.side for s in titled] == [Side.A, Side.B]
        # R1→A 面标题（0-based 第 1 行），R81→B 面标题（0-based 第 81 行）
        assert titled[0].start_row == 1
        assert titled[1].start_row == 81

    def test_real_sequence_one_to_84(self, real_result):
        mains = [r for r in real_result.document.rows if r.row_type is RowType.MAIN]
        assert [r.seq for r in mains] == list(range(1, 86))  # 含线路板行
        # 线路板行不分面（Side.UNKNOWN），其余物料行含 A/B 面。
        assert {Side.A, Side.B} <= {r.side for r in mains}
        assert {r.side for r in mains} <= {Side.A, Side.B, Side.UNKNOWN}

    def test_real_qty_equals_refdes_count(self, real_result):
        for row in real_result.document.rows:
            if row.row_type is RowType.MAIN:
                # 线路板行无位号，按 1 块计（对齐规范清单模板）。
                expected = 1 if row.name == "线路板" else row.refdes.count()
                assert int(row.qty) == expected
            else:
                assert row.qty == 0.0

    def test_real_range_refdes_preserved(self, real_result):
        """样本中 C9,C30,C41-C45=7；R67-R70,R73,R74=6。"""
        by_code = {
            r.code: r.refdes_text
            for r in real_result.document.rows
            if r.row_type is RowType.MAIN
        }
        assert by_code["031180"] == "C9,C30,C41-C45"
        assert by_code["011016"] == "R67-R70,R73,R74"

    def test_real_alt_linked_to_main(self, real_result):
        alts = [r for r in real_result.document.rows if r.row_type is RowType.ALT]
        mains = [r for r in real_result.document.rows if r.row_type is RowType.MAIN]
        assert len(alts) == 7
        assert all(r.qty == 0.0 and r.seq == 0 for r in alts)
        # 7 条替代料全部挂到主供，无归属不明
        assert sum(len(m.alternatives) for m in mains) == 7
        assert all("替代料归属待复核" not in r.note for r in alts)

    def test_real_export_to_tests_out(self, real_result, real_sample_xls):
        """导出新文件到 tests/out/，绝不覆盖只读原件。"""
        out_dir = Path(__file__).resolve().parent / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        service = BomStudioService(ProcessOptions(formula_enhanced=False))
        target = service.export(real_result, str(out_dir))
        assert Path(target).is_file()
        assert Path(target).resolve() != Path(real_sample_xls).resolve()
        wb = load_workbook(target, data_only=False)
        ws = wb.active
        headers = [ws.cell(row=3, column=c).value for c in range(1, 10)]
        assert headers == list(STANDARD_HEADERS)
        wb.close()

