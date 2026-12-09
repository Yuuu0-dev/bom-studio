# -*- coding: utf-8 -*-
"""BomStudioService：串联检测→读取→合并→推断→分面→关联→重排→校验。

无状态服务：输入即真相，输出仅依赖当前输入，故增删改后重跑天然幂等。
CLI 与 GUI 共用本服务，避免两套实现漂移。
"""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.config import DEFAULT_OUTPUT_DIR, META_PATTERN, OUTPUT_SUFFIX
from app.errors import AppError, ErrorCode
from app.logging_conf import get_logger
from app.models import (
    BomDocument,
    BomRow,
    ColumnMap,
    ProcessOptions,
    ProcessResult,
    RawSheet,
    RefDesSet,
    RowType,
)
from app.core.alt_linker import AltLinker
from app.core.column_inferencer import ColumnInferencer
from app.core.constraints import ConstraintEngine
from app.core.format_detector import FormatDetector
from app.core.merged_resolver import MergedResolver
from app.core.renumber import Renumberer
from app.core.sheet_reader import SheetReader
from app.core.side_segmenter import SideSegmenter

logger = get_logger("pipeline")

ProgressCallback = Callable[..., None]


def _emit(progress: Optional[ProgressCallback], stage: str, percent: int, message: str) -> None:
    """向 UI 回报进度；兼容 3 参/1 参/0 参回调，回调异常不影响主流程。"""
    if progress is None:
        return
    for args in ((stage, percent, message), (message,), ()):
        try:
            progress(*args)
            return
        except TypeError:
            continue
        except Exception:  # noqa: BLE001 - 进度展示失败不能中断整理
            return


class BomStudioService:
    """应用服务层：唯一对外编排入口。"""

    def __init__(self, options: Optional[ProcessOptions] = None) -> None:
        self.options: ProcessOptions = options or ProcessOptions()

    def process(self, path: str, progress: Optional[ProgressCallback] = None) -> ProcessResult:
        """执行完整整理流水线，不写任何文件。"""
        _emit(progress, "detect", 5, "正在识别文件格式")
        fmt = FormatDetector().detect(path)

        _emit(progress, "read", 15, "正在读取工作表")
        raw = SheetReader().read(path, fmt)

        _emit(progress, "merge", 25, "正在处理合并单元格")
        raw = MergedResolver().resolve(raw)

        _emit(progress, "infer", 40, "正在识别列语义")
        cmap = ColumnInferencer().infer(raw)

        _emit(progress, "segment", 55, "正在识别正反面")
        segments = SideSegmenter().segment(raw, cmap)

        _emit(progress, "parse", 70, "正在规范化位号与关联替代料")
        rows, skipped_invalid = self._build_rows(raw, cmap)
        rows = AltLinker().link(rows, cmap) if self.options.alt_link else rows

        # v1.1：若提供现存量/仓库材料表，按 4 级链规范化子件名称与规格。
        match_stats = self._apply_material_matching(rows)

        document = BomDocument(
            source_path=str(path),
            format=fmt,
            column_map=cmap,
            segments=segments,
            rows=rows,
            meta={
                "source_path": str(path),
                "format": fmt,
                "sheet_name": raw.sheet_name,
                "side_split": self.options.side_split,
                "first_row": 4,
                # 伪行（签字 + 位号形态不合法）聚合成一条 W9004，避免逐行刷屏。
                "skipped_signature_count": len(raw.signature_rows) + skipped_invalid,
                "merged_filled_cells": int(raw.meta.get("merged_filled_cells", 0)),
                "material_match": match_stats,
                # 问题6：板子信息行（单板尺寸/板材），保持原格式并写到编制行前一行。
                "board_info": self._extract_board_info(raw),
            },
        )

        # 先按「器件类型 → 参数值升序 → 封装升序」分组排序，替代料跟随主供；
        # 再按最终行序重排序号，保证序号与清单顺序一致。
        Renumberer().sort_by_component(document)
        if self.options.renumber:
            Renumberer().renumber(document)
        if self.options.qty_recompute:
            Renumberer().recompute_qty(document)

        _emit(progress, "validate", 85, "正在校验序号与用量")
        warnings: List[Dict[str, Any]] = []
        warnings.extend(self._collect_meta_warnings(raw))
        warnings.extend(AltLinker().warnings(rows))
        warnings.extend(ConstraintEngine().validate(document))
        warnings = self._dedupe_warnings(warnings)

        stats = self._build_stats(raw, document, warnings, skipped_invalid)
        _emit(progress, "done", 100, f"整理完成：{stats['main_rows']} 条主供行")
        logger.info(
            "process_done rows=%d main=%d alt=%d warnings=%d",
            stats["total_rows"], stats["main_rows"], stats["alt_rows"], len(warnings),
        )
        return ProcessResult(document=document, warnings=warnings, stats=stats, ok=True)

    def export(self, result: ProcessResult, path: str = "", standard_v11: bool = False,
               meta: Optional[Dict[str, Any]] = None) -> str:
        """把结果写出为新 xlsx；绝不覆盖原件。

        standard_v11=True 走 v1.1 标准 8 列（无面别/用量整数/替代料合并）；
        默认 False 保留 v1.0 路径，确保既有回归测试不受影响。
        """
        if result.document is None:
            raise AppError(ErrorCode.E5001_EXPORT_WRITE_FAILED, detail={"stage": "no_document"})

        from app.export.bom_writer import BomWriter

        target = self._resolve_output_path(result.document.source_path, path)
        source_abs = os.path.normcase(os.path.abspath(result.document.source_path))
        output_abs = os.path.normcase(os.path.abspath(target))
        # 硬断言：只写新文件，任何情况下都不得回到只读原件。
        if source_abs == output_abs:
            raise AppError(ErrorCode.E5002_OUTPUT_PATH_INVALID, detail={"same_path": True})
        assert source_abs != output_abs, "输出路径不得等于源文件路径"

        try:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise AppError(ErrorCode.E5002_OUTPUT_PATH_INVALID, detail={"stage": "mkdir"}) from exc
        if not os.access(str(Path(target).parent), os.W_OK):
            raise AppError(ErrorCode.E5002_OUTPUT_PATH_INVALID, detail={"stage": "not_writable"})

        writer = BomWriter()
        try:
            if standard_v11:
                written = writer.write_v11(result.document, target, meta)
            elif self.options.formula_enhanced:
                written = writer.write_formula_enhanced(result.document, target)
            else:
                written = writer.write_static(result.document, target)
        except AppError:
            raise
        except OSError as exc:
            raise AppError(ErrorCode.E5001_EXPORT_WRITE_FAILED, detail={"stage": "save"}) from exc

        result.output_path = written
        logger.info("export_done bytes_hint=%d", len(written))
        return written

    # ---------- 内部实现 ----------
    def _apply_material_matching(self, rows: List[BomRow]) -> Dict[str, int]:
        """v1.1：按 4 级链规范化每行的子件名称/子件规格。

        仅在显式提供 stock_path / catalog_path 时启用；否则原样返回（v1.0 行为）。
        主供行与替代料行都参与匹配（替代料也有自己的编码/规格）。
        """
        stats = {"enabled": 0, "l1": 0, "l2": 0, "l3": 0, "l4": 0}
        stock_path = str(getattr(self.options, "stock_path", "") or "").strip()
        catalog_path = str(getattr(self.options, "catalog_path", "") or "").strip()
        # 即使没有现存量/仓库表，也要走第 4 级基本类型兜底：
        # 任意清单都要能把英文 Description、Cadence Comment/Footprint 规范成
        # 「子件名称 + 子件规格」，不能原样输出 Capacitor / 104 / 0603C。
        try:
            from app.core.format_detector import FormatDetector
            from app.core.sheet_reader import SheetReader
            from app.core.material_matcher import (
                StockIndex, CatalogIndex, match_material,
            )

            stock: Optional[Any] = None
            catalog: Optional[Any] = None
            if stock_path:
                sraw = SheetReader().read(stock_path, FormatDetector().detect(stock_path))
                stock = StockIndex.from_raw_values(sraw.values, header_row=1)
            if catalog_path:
                # 仓库材料表 xlsx：按内容特征选含「存货编码」且数据行最多的 sheet。
                craw = self._read_catalog_sheet(catalog_path)
                if craw is not None:
                    catalog = CatalogIndex.from_raw_values(craw)
        except Exception as exc:  # noqa: BLE001 - 匹配源异常不阻断主整理
            logger.warning("material_match_index_failed err=%s", type(exc).__name__)
            return stats

        stats["enabled"] = 1
        for row in rows:
            if row.row_type not in (RowType.MAIN, RowType.ALT):
                continue
            result = match_material(
                row.code, row.name, row.spec, stock, catalog,
                hint=self._refdes_hint(row.refdes_text),
            )
            # 只覆盖名称/规格；编码保持源值不动。
            row.name = result.name
            row.spec = result.spec
            key = f"l{result.level}"
            if key in stats:
                stats[key] += 1
        logger.info(
            "material_matched l1=%d l2=%d l3=%d l4=%d",
            stats["l1"], stats["l2"], stats["l3"], stats["l4"],
        )
        return stats

    @staticmethod
    def _read_catalog_sheet(path: str) -> Optional[List[List[str]]]:
        """读取仓库材料表中含「存货编码」且数据行最多的 sheet（按内容特征定位）。"""
        try:
            from openpyxl import load_workbook
            wb = load_workbook(filename=str(path), read_only=True, data_only=True)
            best: Optional[List[List[str]]] = None
            try:
                for ws in wb.worksheets:
                    values: List[List[str]] = []
                    hit = False
                    for row in ws.iter_rows(values_only=True):
                        cells = ["" if v is None else str(v).strip() for v in row]
                        values.append(cells)
                        if any("存货编码" in c for c in cells) and len(values) <= 5:
                            hit = True
                    if hit and (best is None or len(values) > len(best)):
                        best = values
            finally:
                wb.close()
            return best
        except Exception as exc:  # noqa: BLE001
            logger.warning("catalog_read_failed err=%s", type(exc).__name__)
            return None

    def _build_rows(self, raw: RawSheet, cmap: ColumnMap) -> Tuple[List[BomRow], int]:
        """把原始单元格转成 BomRow；返回 (行列表, 因位号形态非法跳过的伪行数)。"""
        rows: List[BomRow] = []
        skipped_invalid = 0
        excluded = (
            set(raw.title_rows)
            | set(raw.signature_rows)
            | set(raw.meta_rows)
        )
        row_sides: Dict[int, Any] = dict(raw.meta.get("row_sides", {}))
        multilayer = set(raw.meta.get("multilayer_rows", []))
        # v1.1：合并带下来的虚值坐标。规范清单里替代料行的序号/代号与主供行
        # 纵向合并（A25:A26/B25:B26），填充后的值不是该行自身的，必须还原为空，
        # 才能被 AltLinker 判为替代料并做 A/B/D/E 合并。
        filled_coords = set(raw.meta.get("merged_filled_coords", set()))
        header_row = cmap.header_row

        # 表头之前的所有行（公司名/版本/文件编号/A 面标题）都不是物料行。
        # 只靠 meta_rows 标记不够：真实样本元信息行多列非空，必须按表头位置硬切。
        start = header_row + 1 if header_row >= 0 else 0
        for index in range(start, len(raw.values)):
            # 问题6：板子信息行（线路板+单板尺寸）是真实物料行，模板里作为
            # "线路板"独立成行放在编制前一行；从 meta 排除集里放行它。
            is_board = self._is_board_row(raw.values[index]) if index in excluded else False
            if index in excluded and not is_board:
                continue
            values = raw.values[index]
            if not any(cell for cell in values):
                continue

            def cell(role: str) -> str:
                col = cmap.get(role)
                if col is None or col < 0 or col >= len(values):
                    return ""
                return values[col]

            code = cell("CODE")
            # 问题4：编码列不得混入位号（源文件"TVS2,"/"LED1"占了编码位）。
            # 形态像位号（字母+数字，可带尾逗号）的编码一律清空，保持格式留白。
            if self._looks_like_refdes_code(code):
                code = ""
            refdes_text = cell("REF_DES")
            # 合并虚值还原：代号/序号列若是被合并填充的，视为该行无自身位号/序号。
            refdes_col = cmap.get("REF_DES")
            seq_col = cmap.get("SEQ")
            if refdes_col is not None and (index, refdes_col) in filled_coords:
                refdes_text = ""
            seq_text_source = cell("SEQ")
            if seq_col is not None and (index, seq_col) in filled_coords:
                seq_text_source = ""
            name = cell("NAME")
            param = cell("PARAM")
            package = cell("PACKAGE")
            spec = cell("SPEC")
            # 参数值与封装合并进子件规格：Cadence 的 Comment/Footprint 分列，
            # 输出只有一列规格，必须把「参数值-封装」拼回去，且不重复封装。
            if not spec:
                spec = param
            if package:
                spec_key = re.sub(r"[\s\-_./]", "", spec).upper()
                package_key = re.sub(r"[\s\-_./]", "", package).upper()
                if package_key and package_key not in spec_key:
                    spec = f"{spec}-{package}" if spec else package
            note = self._clean_note(cell("NOTE"))

            if self._is_repeated_header(code, refdes_text):
                continue
            # 板子行代号是整机型号，会被伪行判据误伤；它已在后面特判，这里放行。
            if not is_board and self._is_pseudo_row(refdes_text, code, name, note):
                continue
            if not any((code, refdes_text, name, spec)):
                continue
            # 非物料标记行（MARK 点 / QC / ROHS / LOGO / 高压标识 / 版本丝印二维码）
            # 不是可采购元器件，保留会污染「子件名称」并出现“贴片元件”。
            if not is_board and self._is_non_material_marker(refdes_text, name, spec):
                skipped_invalid += 1
                continue

            # 合并单元格可能把"序号"数字填进位号列：纯数字不算位号，归一为空。
            if is_board:
                # 板子行代号列是整机型号（XT-2620-Z VER1.1），不是位号；
                # 名称统一"线路板"，规格保留整板说明原格式（对齐模板 R86）。
                refdes = RefDesSet()
                refdes_text = ""
                name = "线路板"
                spec = self._extract_board_info(raw)
                code = ""
            elif re.fullmatch(r"\d+(?:\.\d+)?", refdes_text):
                refdes = RefDesSet()
                refdes_text = ""
            elif not self._refdes_shape_valid(refdes_text):
                # 位号形态校验：中文说明/页脚/合并错位文本是伪行，跳过并计数，
                # 不能让一行脏数据让整份清单失败（跨源原则第 6 条）。
                skipped_invalid += 1
                continue
            else:
                try:
                    refdes = RefDesSet.from_text(refdes_text)
                except AppError as exc:
                    if exc.code is ErrorCode.E3001_REFDES_PARSE_ERROR:
                        skipped_invalid += 1
                        continue
                    # 区间起止非法（C45-C41）是真实数据错误，必须显式报错。
                    raise

            from app.models import parse_number

            row = BomRow(
                source_index=index,
                row_type=RowType.MAIN,
                code=code,
                qty=0.0,
                unit=cell("UNIT"),
                name=name,
                spec=spec,
                note=note,
                source_seq_text=seq_text_source,
                source_refdes_text=refdes_text,
                source_qty=parse_number(cell("QTY")) or 0.0,
            )
            row.refdes = refdes
            row.refdes_text = self._format_refdes(refdes)
            row.side = row_sides.get(index, row.side)
            row.is_multilayer = index in multilayer
            rows.append(row)
        return rows, skipped_invalid

    @staticmethod
    def _refdes_hint(refdes_text: str) -> str:
        """取位号前缀作为器件类型提示：R11,R37 -> R；C1-C9 -> C。"""
        match = re.match(r"^\s*([A-Za-z]+)", str(refdes_text or ""))
        return match.group(1) if match else ""

    @staticmethod
    def _looks_like_refdes_code(code: str) -> bool:
        """问题4：子件编码列里混入的位号（TVS2, / LED1 / D8）判据。

        仅识别"字母前缀+数字（可带尾逗号/空格）"的纯位号形态；
        真编码（纯数字料号 011106 / 113032-1 / AB12CD）不受影响。
        """
        text = unicodedata.normalize("NFKC", str(code or "").strip()).strip(" ,，")
        if not text:
            return False

        def is_refdes_token(token: str) -> bool:
            m = re.fullmatch(r"([A-Za-z]{1,4})(\d{1,5})([A-Za-z]?)", token)
            if m is None:
                return False
            digits = m.group(2)
            # 前导零定长码（C001/C006）是真编码，不是位号（对齐 ColumnInferencer）。
            if len(digits) > 1 and digits.startswith("0"):
                return False
            return True

        if is_refdes_token(text):
            return True
        tokens = [t.strip() for t in re.split(r"[,，、;；]", text) if t.strip()]
        if len(tokens) >= 2 and all(is_refdes_token(t) for t in tokens):
            return True
        return False

    @staticmethod
    def _clean_note(note: str) -> str:
        """问题4：备注只保留说明性文字，剔除编码/规格片段等不相干内容。

        典型脏值：``113116  36CA``（料号+规格片段重复）。判据：
        - 全是数字/料号/规格符号且无汉字 -> 空；
        - 含汉字但只是规格型号大段重复 -> 保留（用户可自行判断），不做删除。
        """
        text = str(note or "").strip()
        if not text:
            return ""
        # 纯编码/料号/规格符号（无汉字）视为不相干，清空。
        if not re.search(r"[\u4e00-\u9fff]", text):
            if re.fullmatch(r"[0-9A-Za-z\s,\-—_./%Ω]+", text):
                return ""
        return text

    @staticmethod
    def _refdes_shape_valid(text: str) -> bool:
        """位号形态闸门：只放行"字母+数字"及其分隔符/区间组合。

        纯数字由调用方按合并伪行处理；中文表头/元信息/页脚在这里被拦下，
        从根上避免把说明文字送进 RefDesSet 抛 E3001。
        """
        value = unicodedata.normalize("NFKC", str(text or "").strip())
        if not value:
            return True
        # 顿号/全角分号/波浪区间都由 RefDesSet 负责归一，这里只拦非位号文字。
        if not re.fullmatch(r"[A-Za-z0-9,，、;；\-–—~/\s]+", value):
            return False
        return bool(re.search(r"[A-Za-z]+\d+", value))

    def _format_refdes(self, refdes: RefDesSet) -> str:
        """统一输出口径：默认合并区间且只输出英文逗号。"""
        from app.config import MERGE_THRESHOLD

        if self.options.merge_ranges:
            text = refdes.to_ranges(MERGE_THRESHOLD)
        else:
            text = refdes.canonical_expanded()
        if not self.options.english_comma:
            text = text.replace(",", "，")  # 仅供用户对照，默认永远关闭
        return text

    def _resolve_output_path(self, source_path: str, requested: str) -> str:
        """决定新文件路径：默认 <原文件名去空格>_整理_v1.xlsx。"""
        source = Path(str(source_path))
        stem = re.sub(r"[\s\u3000]+", "", source.stem) or "BOM"
        filename = f"{stem}{OUTPUT_SUFFIX}"

        if requested:
            candidate = Path(str(requested).strip())
            if candidate.suffix.lower() == ".xlsx":
                target = candidate
            else:
                target = candidate / filename
        else:
            output_dir = self.options.output_dir or DEFAULT_OUTPUT_DIR
            target = Path(output_dir) / filename
        return str(target)

    # 非物料标记行的位号前缀：测试点/标记/质检/环保/LOGO/高压/版本丝印。
    _NON_MATERIAL_PREFIXES = {
        "TP", "MARK", "QC", "ROHS", "LOGO", "FID",
        "HV", "HIGHVOLTAGE", "TIP", "QRCODE", "LABEL",
    }
    _NON_MATERIAL_KEYWORDS = (
        "MARK点", "对准标志", "版本丝印", "QRCODE", "LOGO",
        "HIGHVOLTAGE", "HIGH VOLTAGE", "测试点",
    )

    @classmethod
    def _is_non_material_marker(cls, refdes_text: str, name: str, spec: str) -> bool:
        """判断是否为非物料标记行（不是可采购元器件）。

        只按位号前缀或明确的标记关键词判断，避免误伤真实器件；
        板子信息行（单板尺寸/FR-4）不在此列，由 ``_is_board_row`` 单独处理。
        """
        match = re.match(r"^\s*([A-Za-z]+)", str(refdes_text or ""))
        prefix = match.group(1).upper() if match else ""
        if prefix in cls._NON_MATERIAL_PREFIXES:
            return True
        text = " ".join((str(name or ""), str(spec or ""))).upper()
        return any(keyword in text for keyword in cls._NON_MATERIAL_KEYWORDS)

    @staticmethod
    def _is_repeated_header(code: str, refdes_text: str) -> bool:
        """B 面段可能重复表头行，不能当物料行。"""
        return "子件编码" in code or (
            "代号" in refdes_text and "位号" in refdes_text
        )

    @staticmethod
    def _is_pseudo_row(refdes_text: str, code: str, name: str, note: str) -> bool:
        """过滤页脚/标题类伪行（跨源原则第 6 条）。

        典型 ``XT-2620-Z VER1.1``：含 VER 版本号且不是标准位号形态。
        """
        text = " ".join((refdes_text, code, name, note))
        if not re.search(META_PATTERN, text, re.IGNORECASE):
            return False
        return not bool(re.fullmatch(r"[A-Za-z]+\d+", refdes_text.strip()))

    @staticmethod
    def _collect_meta_warnings(raw: RawSheet) -> List[Dict[str, Any]]:
        """收集分面阶段产生的 W9002（每行只报一次）。"""
        result: List[Dict[str, Any]] = []
        for item in raw.meta.get("warnings", []) or []:
            if isinstance(item, dict):
                result.append(item)
        return result

    @staticmethod
    def _dedupe_warnings(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """同一 (code, source_index) 只保留一条。"""
        seen: set = set()
        result: List[Dict[str, Any]] = []
        for item in items:
            detail = item.get("detail") or {}
            key = (item.get("code", ""), detail.get("source_index", -1))
            if key in seen:
                continue
            seen.add(key)
            result.append(item)
        return result

    @staticmethod
    def _is_board_row(values: List[str]) -> bool:
        """是否板子信息行（代号列是型号、规格列含单板尺寸，名称列是整板说明）。"""
        joined = " ".join(str(v or "") for v in values)
        return bool(re.search(r"单板尺寸|加工艺边|FR-?4|绿油白字", joined, re.IGNORECASE))

    @staticmethod
    def _extract_board_info(raw: RawSheet) -> str:
        """提取板子信息行（含"单板尺寸"/"FR-4"等），保持原文本原格式。

        该行在源文件里是 meta_row（序号+代号+用量+单位+整板说明），
        不作为物料行参与整理，但要原样写到"编制"行前一行（问题6）。
        """
        for index in sorted(set(raw.meta_rows) | set(raw.title_rows)):
            if index < 0 or index >= len(raw.values):
                continue
            joined = " ".join(str(v or "") for v in raw.values[index])
            if not re.search(r"单板尺寸|加工艺边|FR-?4|绿油|板材", joined, re.IGNORECASE):
                continue
            # 优先取含"单板尺寸/FR-4"的最长文本单元格，保留换行原格式。
            candidates = [str(v).strip() for v in raw.values[index] if v and
                          re.search(r"单板尺寸|FR-?4|绿油|板材", str(v), re.IGNORECASE)]
            if candidates:
                return max(candidates, key=len)
        return ""

    @staticmethod
    def _build_stats(
        raw: RawSheet,
        document: BomDocument,
        warnings: List[Dict[str, Any]],
        skipped_invalid: int = 0,
    ) -> Dict[str, Any]:
        main_count = sum(1 for row in document.rows if row.row_type is RowType.MAIN)
        alt_count = sum(1 for row in document.rows if row.row_type is RowType.ALT)
        by_code: Dict[str, int] = {}
        for item in warnings:
            code = str(item.get("code", ""))
            by_code[code] = by_code.get(code, 0) + 1
        return {
            "total_rows": len(document.rows),
            "main_rows": main_count,
            "alt_rows": alt_count,
            "skipped_signature": len(raw.signature_rows),
            "skipped_invalid_refdes": skipped_invalid,
            "skipped_meta": len(raw.meta_rows),
            "segments": len(document.segments),
            "warnings": len(warnings),
            "warnings_by_code": by_code,
        }
