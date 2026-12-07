# -*- coding: utf-8 -*-
"""物料匹配引擎（v1.1，需求 N7）。

按用户口径的 4 级链，为规范清单每一行确定「子件名称 + 子件规格」的规范写法：
    1. 现存量按「子件编码」精确匹配 -> 命中即用其「存货名称 + 规格型号」；
    2. 现存量查不到该编码 -> 才去仓库材料表按子件编码补查（命中则用其拆分后的名称/规格）；
    3. 两表都无该编码 -> 在现存量「规格型号」里做 >=90% 相似匹配，命中按对应格式编排；
    4. 规格也无类似项 -> 按元器件基本类型写子件名称，其余内容写入子件规格。

补充规则：
    - 现存量只计「原材料仓」「辅料仓」，空白数量按 0，同类多料取现存数量最多；
    - 仓库材料表的「存货名称」常把规格混写（如「贴片电阻0Ω-0603±5％」），需拆分；
    - 输出格式绝不参考仓库材料表，它只作为字段值来源。
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.logging_conf import get_logger

logger = get_logger("material_matcher")

VALID_WAREHOUSES = ("原材料仓", "辅料仓")
SIMILARITY_THRESHOLD = 0.90


def _norm(text: object) -> str:
    """语义归一：NFKC + 去零宽/全角空格 + 去所有空白 + 小写。用于编码与规格比对。"""
    s = unicodedata.normalize("NFKC", "" if text is None else str(text))
    for ch in ("\u200b", "\u2002", "\u2003", "\xa0", "\u3000"):
        s = s.replace(ch, " ")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _norm_compact(text: object) -> str:
    return re.sub(r"\s+", "", _norm(text))


def split_embedded_name(name: str, spec: str = "") -> Tuple[str, str]:
    """把仓库材料表混写的「存货名称」拆成 (基本类型名, 规格)。

    例：``贴片电阻0Ω-0603±5％`` -> (``贴片电阻``, ``0Ω-0603±5％``)。
    若 spec 已给出完整规格且 name 以已知元器件类型开头，则 name 取该类型、spec 原样。
    """
    raw_name = str(name or "").strip()
    raw_spec = str(spec or "").strip()
    if raw_spec:
        # 名称里若混了规格（类型词之后还有内容），仍以类型词作为名称。
        for kind in COMPONENT_TYPES:
            if raw_name.startswith(kind) and len(raw_name) > len(kind):
                return kind, raw_spec
        return raw_name, raw_spec
    # spec 空：从 name 中切出开头类型词，其余当规格。
    for kind in sorted(COMPONENT_TYPES, key=len, reverse=True):
        if raw_name.startswith(kind):
            rest = raw_name[len(kind):].strip(" ，,：-")
            return kind, rest
    return raw_name, ""


# 元器件基本类型词表：优先用规范清单真实出现的类型；兜底时也写这些。
COMPONENT_TYPES: Tuple[str, ...] = (
    "贴片肖特基二极管", "贴片发光二极管", "贴片发光管", "贴片整流二极管", "贴片稳压二极管",
    "贴片TVS管", "贴片二极管", "贴片三极管", "贴片MOS管", "贴片电解电容", "贴片电容",
    "贴片电阻", "贴片电感", "贴片磁珠", "贴片晶振", "贴片蜂鸣器", "贴片继电器",
    "贴片信号继电器", "贴片运算放大器", "贴片降压电源芯片", "贴片线性稳压器",
    "贴片接口芯片", "贴片电机驱动芯片", "贴片存储芯片", "贴片逻辑芯片", "贴片时钟芯片",
    "贴片MCU芯片", "贴片芯片", "插件电解电容", "插件超级电容", "插件插座", "插件电阻",
    "WIFI模块", "接插件", "保险丝", "线路板", "连接器", "继电器", "晶振", "蜂鸣器",
)


@dataclass
class MaterialRecord:
    code: str
    name: str
    spec: str
    qty: float = 0.0
    warehouse: str = ""


@dataclass
class MatchResult:
    name: str
    spec: str
    level: int = 0  # 1 现存量编码 / 2 仓库表编码 / 3 规格相似 / 4 基本类型兜底
    source: str = ""


class StockIndex:
    """现存量表索引：编码精确索引 + 规格相似检索池。"""

    def __init__(self, rows: List[List[str]], header_row: int = 1) -> None:
        self.by_code: Dict[str, MaterialRecord] = {}
        self.spec_pool: List[MaterialRecord] = []
        self._build(rows, header_row)

    @classmethod
    def from_raw_values(cls, values: List[List[str]], header_row: int = 1) -> "StockIndex":
        return cls(values, header_row)

    def _build(self, rows: List[List[str]], header_row: int) -> None:
        if not rows:
            return
        # 自动定位表头：找含「存货编码」+「存货名称」的行（兼容标题行偏移）。
        hdr = header_row
        for i, row in enumerate(rows[:30]):
            joined = " ".join(row)
            if "存货编码" in joined and "存货名称" in joined:
                hdr = i
                break
        if hdr >= len(rows):
            return
        headers = [_norm(h) for h in rows[hdr]]
        def col(*names: str) -> int:
            for n in names:
                key = _norm(n)
                if key in headers:
                    return headers.index(key)
            return -1
        c_wh = col("仓库名称")
        c_code = col("存货编码")
        c_name = col("存货名称")
        c_spec = col("规格型号")
        c_qty = col("现存数量", "可用数量", "库存数量")
        for row in rows[hdr + 1:]:
            def get(c: int) -> str:
                return row[c] if 0 <= c < len(row) else ""
            code = get(c_code).strip()
            if not code:
                continue
            wh = get(c_wh).strip()
            if VALID_WAREHOUSES and wh and wh not in VALID_WAREHOUSES:
                continue  # 只计原材料仓/辅料仓
            qty = 0.0
            qty_text = get(c_qty).replace(",", "")
            try:
                qty = float(qty_text) if qty_text else 0.0
            except ValueError:
                qty = 0.0
            # 去掉编码中的空格（如「011395 」）；保留后缀（-1）作为独立编码。
            key = _norm_compact(code)
            rec = MaterialRecord(code=code, name=get(c_name).strip(),
                                 spec=get(c_spec).strip(), qty=qty, warehouse=wh)
            self.spec_pool.append(rec)
            prev = self.by_code.get(key)
            # 同类多料取现存数量最多者。
            if prev is None or qty > prev.qty:
                self.by_code[key] = rec

    def find_by_code(self, code: str) -> Optional[MaterialRecord]:
        key = _norm_compact(code)
        if not key:
            return None
        hit = self.by_code.get(key)
        if hit is not None:
            return hit
        # 后缀兼容：规范清单「035086」对应仓库「035086-1」等，去掉尾部 -数字 再试。
        stripped = re.sub(r"-\d+$", "", key)
        if stripped and stripped != key:
            return self.by_code.get(stripped)
        return None

    def find_by_spec(self, spec: str) -> Optional[MaterialRecord]:
        target = _norm_compact(spec)
        if len(target) < 4:
            return None
        best: Optional[MaterialRecord] = None
        best_score = 0.0
        for rec in self.spec_pool:
            candidate = _norm_compact(rec.spec)
            if not candidate:
                continue
            score = difflib.SequenceMatcher(None, target, candidate).ratio()
            if score > best_score:
                best_score = score
                best = rec
        return best if best_score >= SIMILARITY_THRESHOLD else None


class CatalogIndex:
    """仓库材料表索引：仅按子件编码补查，值来自含编码的 sheet（按内容特征定位）。"""

    def __init__(self, values: List[List[str]]) -> None:
        self.by_code: Dict[str, MaterialRecord] = {}
        self._build(values)

    @classmethod
    def from_raw_values(cls, values: List[List[str]]) -> "CatalogIndex":
        return cls(values)

    def _build(self, values: List[List[str]]) -> None:
        if not values:
            return
        # 表头：找含「存货编码」+「存货名称」的行。
        hdr = -1
        for i, row in enumerate(values[:30]):
            joined = " ".join(row)
            if "存货编码" in joined and "存货名称" in joined:
                hdr = i
                break
        if hdr < 0:
            return
        headers = [_norm(h) for h in values[hdr]]
        def col(*names: str) -> int:
            for n in names:
                key = _norm(n)
                if key in headers:
                    return headers.index(key)
            return -1
        c_code = col("存货编码")
        c_name = col("存货名称")
        c_spec = col("规格型号")
        for row in values[hdr + 1:]:
            def get(c: int) -> str:
                return row[c] if 0 <= c < len(row) else ""
            code = get(c_code).strip()
            if not code:
                continue
            name = get(c_name).strip()
            spec = get(c_spec).strip()
            if not spec:
                name, spec = split_embedded_name(name, "")
            self.by_code.setdefault(_norm_compact(code), MaterialRecord(
                code=code, name=name, spec=spec
            ))

    def find_by_code(self, code: str) -> Optional[MaterialRecord]:
        key = _norm_compact(code)
        if not key:
            return None
        hit = self.by_code.get(key)
        if hit is not None:
            return hit
        stripped = re.sub(r"-\d+$", "", key)
        if stripped and stripped != key:
            return self.by_code.get(stripped)
        return None


def guess_component_type(spec: str, fallback_name: str = "") -> str:
    """从规格/原名称猜测元器件基本类型（第 4 级兜底）。"""
    text = _norm(fallback_name) + " " + _norm(spec)
    for kind in sorted(COMPONENT_TYPES, key=len, reverse=True):
        if _norm(kind) in text:
            return kind
    # 关键词推断。
    if "电阻" in text or re.search(r"\d+[kKΩ]?-?\d*\s*-?\s*0\d{3}", text):
        return "贴片电阻"
    if "电容" in text:
        return "贴片电容"
    if "二极管" in text or "SS" in text.upper() or "1N4148" in text.upper():
        return "贴片二极管"
    if re.match(r"^[rR]\d", text):
        return "贴片电阻"
    if re.match(r"^[cC]\d", text):
        return "贴片电容"
    if re.match(r"^[dD]\d", text):
        return "贴片二极管"
    if re.match(r"^[uU]\d", text):
        return "贴片芯片"
    if re.match(r"^[jJ]\d", text):
        return "接插件"
    return "贴片元件"


def match_material(code: str, name: str, spec: str,
                   stock: Optional[StockIndex] = None,
                   catalog: Optional[CatalogIndex] = None) -> MatchResult:
    """4 级链匹配，返回规范化的 (子件名称, 子件规格)。"""
    # 1. 现存量按编码
    if stock is not None:
        hit = stock.find_by_code(code)
        if hit is not None:
            return MatchResult(name=hit.name or name, spec=hit.spec or spec, level=1, source="现存量")
    # 2. 仓库材料表按编码
    if catalog is not None:
        hit = catalog.find_by_code(code)
        if hit is not None:
            return MatchResult(name=hit.name or name, spec=hit.spec or spec, level=2, source="仓库材料表")
    # 3. 现存量按规格 90% 相似
    if stock is not None and spec:
        hit = stock.find_by_spec(spec)
        if hit is not None:
            return MatchResult(name=hit.name or guess_component_type(spec, name),
                               spec=hit.spec or spec, level=3, source="现存量(规格相似)")
    # 4. 基本类型兜底：名称写类型，其余写规格
    kind = guess_component_type(spec, name)
    return MatchResult(name=kind, spec=spec or name, level=4, source="基本类型兜底")
