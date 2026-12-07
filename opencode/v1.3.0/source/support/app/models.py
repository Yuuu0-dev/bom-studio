# -*- coding: utf-8 -*-
"""核心数据模型与文本规范化工具。

所有字段给默认值，保证构造安全；模型不依赖 UI/IO，便于纯函数式单测。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, Iterator, List, Optional, Tuple

from app.errors import AppError, ErrorCode

# 全角数字 -> 半角数字由 NFKC 统一完成，避免逐字符映射遗漏。


def normalize_cell(value: Any) -> str:
    """把任意单元格值转成去首尾空白的字符串。

    数值 1.0 转为 "1"，但字符串 "1.0" 保留原文——文本格式数字也是合法输入，
    解析层必须同时兼容（L04 第 1/5 条）。
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value).strip()


def parse_number(text: Any) -> Optional[float]:
    """解析数量/序号：兼容全角数字、单位后缀、千分位。

    返回 None 表示不是数字；解析失败不抛异常，由列推断层按特征打分。
    """
    raw = normalize_cell(text)
    if not raw:
        return None
    # NFKC 把"２"→"2"、"　"→" "、"，"→","，属于语义归一而非格式丢弃。
    value = unicodedata.normalize("NFKC", raw).strip()
    value = value.replace(" ", "").replace(",", "")
    value = re.sub(r"^(?:数量|用量|基本用量|Qty)[:：]?", "", value, flags=re.IGNORECASE)
    match = re.fullmatch(
        r"([+-]?\d+(?:\.\d+)?)\s*(?:只|个|片|件|套|条|米|m|pcs|PCS|unit)?",
        value,
    )
    if match is None:
        return None
    try:
        return float(match.group(1))
    except ValueError:  # pragma: no cover - 正则已保证可转换
        return None


class Side(str, Enum):
    """面别。继承 str 便于直接写进 xlsx 与 JSON。"""

    A = "A"
    B = "B"
    UNKNOWN = ""

    def __str__(self) -> str:
        return self.value

    @property
    def rank(self) -> int:
        """A→0、B→1、未分面→2：沿用 V41 的 side_rank 口径。"""
        if self is Side.A:
            return 0
        if self is Side.B:
            return 1
        return 2


class RowType(str, Enum):
    """行语义。"""

    MAIN = "MAIN"
    ALT = "ALT"
    TITLE = "TITLE"
    SIGNATURE = "SIGNATURE"
    META = "META"

    def __str__(self) -> str:
        return self.value


class ColumnRole(str, Enum):
    """列语义角色。"""

    SEQ = "SEQ"
    REF_DES = "REF_DES"
    CODE = "CODE"
    QTY = "QTY"
    UNIT = "UNIT"
    NAME = "NAME"
    SPEC = "SPEC"
    NOTE = "NOTE"
    SIDE_HINT = "SIDE_HINT"
    EXTRA = "EXTRA"

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class RefDes:
    """单个位号 = 字母前缀 + 数字。

    排序键固定 ``(prefix.upper(), number)``，不依赖字典插入顺序（架构 §0.3）。
    """

    prefix: str
    number: int

    def natural_key(self) -> Tuple[str, int]:
        """自然序键。"""
        return (self.prefix.upper(), self.number)

    def __str__(self) -> str:
        return f"{self.prefix}{self.number}"

    def __hash__(self) -> int:
        return hash(self.natural_key())

    def __eq__(self, other: object) -> bool:
        if isinstance(other, RefDes):
            return self.natural_key() == other.natural_key()
        return NotImplemented


@dataclass
class RefDesSet:
    """位号集合：R02/R03/R04/R08/R09 共用的唯一真相源。

    任何来自外部的文本都必须先经 ``from_text`` 变成集合，再统一输出，
    从根上杜绝"同一份位号在不同模块口径不同"。
    """

    refs: List[RefDes] = field(default_factory=list)

    @classmethod
    def from_text(cls, text: Any) -> "RefDesSet":
        """解析混排位号文本。

        兼容 ``-``、英文逗号、中文逗号 U+FF0C、顿号 U+3001、全角空格 U+3000、
        半角空格、全角数字。区间要求同前缀且尾号 >= 头号，否则 E3002。

        Raises:
            AppError: E3001（无法识别的字符）或 E3002（区间非法）。
        """
        from app.config import MAX_RANGE_SPAN, REF_PATTERN  # 延迟导入避免循环

        raw = normalize_cell(text)
        if not raw:
            return cls()

        value = unicodedata.normalize("NFKC", raw)
        # NFKC 已把 ，/　／全角数字归一化；顿号、分号、斜杠仍需显式映射。
        for char in ("、", "；", ";", "/", "\t", "\r", "\n", "\u00a0"):
            value = value.replace(char, ",")
        # 先把连字符两侧的空格吃掉，再处理 token 之间的空格，避免 "R1 - R3" 被拆成三段。
        value = re.sub(r"\s*[-–—~]\s*", "-", value)
        value = re.sub(r"\s+", ",", value)
        value = re.sub(r",+", ",", value).strip(",")
        if not value:
            return cls()

        result = cls()
        for token in value.split(","):
            token = token.strip()
            if not token:
                continue
            if "-" in token:
                parts = token.split("-")
                if len(parts) != 2:
                    raise AppError(ErrorCode.E3001_REFDES_PARSE_ERROR, detail={"token_len": len(parts)})
                head_match = re.fullmatch(REF_PATTERN, parts[0].strip())
                tail_match = re.fullmatch(REF_PATTERN, parts[1].strip())
                if head_match is None or tail_match is None:
                    raise AppError(ErrorCode.E3001_REFDES_PARSE_ERROR, detail={"token_kind": "range"})
                head_prefix = head_match.group(1).upper()
                tail_prefix = tail_match.group(1).upper()
                head_no = int(head_match.group(2))
                tail_no = int(tail_match.group(2))
                # 为什么严格校验：C45-C41 是脏数据，静默交换会掩盖源表错误。
                if head_prefix != tail_prefix or tail_no < head_no:
                    raise AppError(
                        ErrorCode.E3002_REFDES_RANGE_INVALID,
                        detail={"prefix_same": head_prefix == tail_prefix},
                    )
                if tail_no - head_no > MAX_RANGE_SPAN:
                    raise AppError(ErrorCode.E3002_REFDES_RANGE_INVALID, detail={"span_too_large": True})
                for number in range(head_no, tail_no + 1):
                    result.add(RefDes(head_prefix, number))
            else:
                match = re.fullmatch(REF_PATTERN, token)
                if match is None:
                    raise AppError(ErrorCode.E3001_REFDES_PARSE_ERROR, detail={"token_kind": "single"})
                result.add(RefDes(match.group(1).upper(), int(match.group(2))))
        return result

    def add(self, refdes: RefDes) -> None:
        """加入位号；重复自动去重（同一位号在不同写法中只算一次）。"""
        if refdes not in self.refs:
            self.refs.append(refdes)

    def count(self) -> int:
        """去重后的位号个数。"""
        return len(self.refs)

    def natural_sorted(self) -> List[RefDes]:
        """返回自然序副本。"""
        return sorted(self.refs, key=lambda item: item.natural_key())

    def to_ranges(self, threshold: int = 3) -> str:
        """输出规范串：连续 >=threshold 合并为 ``首-尾``，否则英文逗号列举。

        为什么恰好 2 个不合并：样本 ``R73,R74`` 是验收基准（Q6）。
        输出只含 U+002C 分隔符，因此再次 ``from_text`` 得到同一集合（幂等）。
        """
        from app.config import MERGE_THRESHOLD

        ordered = self.natural_sorted()
        if not ordered:
            return ""
        limit = max(2, int(threshold if threshold else MERGE_THRESHOLD))

        groups: List[List[RefDes]] = []
        current: List[RefDes] = [ordered[0]]
        for refdes in ordered[1:]:
            previous = current[-1]
            if refdes.prefix == previous.prefix and refdes.number == previous.number + 1:
                current.append(refdes)
            else:
                groups.append(current)
                current = [refdes]
        groups.append(current)

        parts: List[str] = []
        for group in groups:
            if len(group) >= limit:
                parts.append(f"{group[0]}-{group[-1]}")
            else:
                parts.extend(str(refdes) for refdes in group)
        return ",".join(parts)

    def canonical_expanded(self) -> str:
        """输出完全展开的英文逗号串（options.merge_ranges=False 时使用）。"""
        return ",".join(str(refdes) for refdes in self.natural_sorted())

    def __len__(self) -> int:
        return len(self.refs)

    def __iter__(self) -> Iterator[RefDes]:
        return iter(self.refs)

    def __bool__(self) -> bool:
        return bool(self.refs)


@dataclass
class AltMaterial:
    """替代料（一供后的二供/三供）。"""

    code: str = ""
    name: str = ""
    spec: str = ""
    order: int = 0  # 0 = 二供，1 = 三供……


@dataclass
class BomRow:
    """输出/中间表示中的一行。"""

    source_index: int = -1                 # 源表 0-based 行号，用于追溯
    row_type: RowType = RowType.MAIN
    side: Side = Side.UNKNOWN
    seq: int = 0
    refdes: RefDesSet = field(default_factory=RefDesSet)
    refdes_text: str = ""                  # 规范化后的展示文本
    code: str = ""
    qty: float = 0.0
    unit: str = ""
    name: str = ""
    spec: str = ""
    note: str = ""
    alternatives: List[AltMaterial] = field(default_factory=list)

    # 源值保留：序号/用量永不信任，但必须留存以发 W9001；空序号+空代号判定 ALT 也依赖源值。
    source_seq_text: str = ""
    source_refdes_text: str = ""
    source_qty: float = 0.0
    context_side: Side = Side.UNKNOWN
    note_side: Side = Side.UNKNOWN
    is_multilayer: bool = False

    @property
    def is_main(self) -> bool:
        """是否占用序号的主供行。"""
        return self.row_type is RowType.MAIN


@dataclass
class ColumnMap:
    """列角色 -> 0-based 列号。"""

    index_by_role: Dict[str, int] = field(default_factory=dict)
    confidence: Dict[str, float] = field(default_factory=dict)
    warnings: List[Dict[str, Any]] = field(default_factory=list)
    header_row: int = -1

    def get(self, role: Any) -> Optional[int]:
        """取列号，缺失返回 None。"""
        key = role.value if isinstance(role, Enum) else str(role)
        return self.index_by_role.get(key)

    def require(self, role: Any) -> int:
        """取关键列号，缺失抛 E2001。"""
        index = self.get(role)
        if index is None or index < 0:
            key = role.value if isinstance(role, Enum) else str(role)
            raise AppError(ErrorCode.E2001_COLUMN_INFER_LOW, detail={"missing_role": key})
        return index


@dataclass
class Segment:
    """一个面别分段，行号为 0-based 且两端包含。"""

    side: Side = Side.UNKNOWN
    start_row: int = 0
    end_row: int = 0
    source: str = "unknown"   # title / note / pcb / unknown


@dataclass
class RawSheet:
    """只读解析后的原始表格。"""

    values: List[List[str]] = field(default_factory=list)
    merged_ranges: List[Tuple[int, int, int, int]] = field(default_factory=list)
    title_rows: List[int] = field(default_factory=list)
    signature_rows: List[int] = field(default_factory=list)
    meta_rows: List[int] = field(default_factory=list)
    meta: Dict[str, Any] = field(default_factory=dict)
    sheet_name: str = ""


@dataclass
class BomDocument:
    """整理后的完整中间文档。"""

    source_path: str = ""
    format: str = ""
    column_map: ColumnMap = field(default_factory=ColumnMap)
    segments: List[Segment] = field(default_factory=list)
    rows: List[BomRow] = field(default_factory=list)
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProcessOptions:
    """处理开关；全部默认开启，与 UI 复选框一一对应。"""

    merge_ranges: bool = True
    english_comma: bool = True
    renumber: bool = True
    qty_recompute: bool = True
    side_split: bool = True
    alt_link: bool = True
    formula_enhanced: bool = True
    output_dir: str = ""
    # v1.1：物料匹配数据源（现存量 = 第一匹配源；仓库材料表 = 仅编码补查）。
    stock_path: str = ""
    catalog_path: str = ""

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ProcessOptions":
        """从 JS/CLI 传入的字典构造，忽略未知键。"""
        options = cls()
        if not isinstance(data, dict):
            return options
        for key in (
            "merge_ranges", "english_comma", "renumber", "qty_recompute",
            "side_split", "alt_link", "formula_enhanced", "output_dir",
            "stock_path", "catalog_path",
        ):
            if key in data and data[key] is not None:
                setattr(options, key, data[key])
        return options

    def to_dict(self) -> Dict[str, Any]:
        """序列化给前端回显。"""
        return {
            "merge_ranges": self.merge_ranges,
            "english_comma": self.english_comma,
            "renumber": self.renumber,
            "qty_recompute": self.qty_recompute,
            "side_split": self.side_split,
            "alt_link": self.alt_link,
            "formula_enhanced": self.formula_enhanced,
            "output_dir": self.output_dir,
            "stock_path": self.stock_path,
            "catalog_path": self.catalog_path,
        }


@dataclass
class ProcessResult:
    """处理结果；warnings 为 dict 列表，stats 只含计数。"""

    document: Optional[BomDocument] = None
    warnings: List[Dict[str, Any]] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)
    output_path: str = ""
    ok: bool = True
