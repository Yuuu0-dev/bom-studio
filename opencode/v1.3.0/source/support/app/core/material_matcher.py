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
    "贴片MCU芯片", "贴片芯片",
    # 插件类：必须排在"贴片*"同义词之前判断，避免"插件压敏电阻"被判为"贴片电阻"。
    "插件电解电容", "插件超级电容", "插件插座", "插件电阻", "插件电容", "插件二极管",
    "插件三极管", "插件电感", "插件晶振", "插件蜂鸣器", "插件继电器", "插件数码管",
    "插件开关", "插件连接器", "插件接线端子", "压敏电阻", "插件压敏电阻",
    "WIFI模块", "接插件", "保险丝", "线路板", "连接器", "继电器", "晶振", "蜂鸣器",
    "数码管", "轻触开关", "开关",
)


def strip_type_from_spec(name: str, spec: str) -> str:
    """v1.3.0：名称已含基础类型时，去掉规格里重复标注的同一类型。

    只剥离开头（允许前导分隔符）或紧邻开头的类型词，不动参数、封装、精度，
    避免把型号中恰好出现的类型字串误删。
    """
    result = str(spec or "").strip()
    src_name = _norm_compact(name)
    if not result or not src_name:
        return result
    for kind in sorted(COMPONENT_TYPES, key=len, reverse=True):
        key = _norm_compact(kind)
        if not key or key not in src_name:
            continue
        pattern = r"^[\s，,：:、·\-—]*" + re.escape(kind) + r"[\s，,：:、·\-—]*"
        match = re.match(pattern, result)
        if match:
            return result[match.end():].strip(" ，,：:、·\\-—")
    return result


# 插件/直插判据：规格或名称里出现这些词时，器件是插件件，绝不能写成"贴片*"。
THROUGH_HOLE_PATTERN = re.compile(
    r"插件|直插|插件式|穿孔|DIP|THT|压敏电阻|数码管|轻触开关|接线端子|"
    r"P=\d|针|排针|排母", re.IGNORECASE
)


def is_through_hole(text: str) -> bool:
    """是否插件件（问题5：ZNR/CN/SW/LED 不得写成贴片）。"""
    return bool(THROUGH_HOLE_PATTERN.search(_norm(text)))


def normalize_mounted_type(name: str, spec: str) -> str:
    """纠正名称的贴片/插件误判：插件特征命中时把"贴片X"改写为"插件X"。

    只改安装方式前缀，不碰器件本体类型；本体识别交给 guess_component_type。
    """
    result = str(name or "").strip()
    if not result:
        return result
    combined = name + " " + spec
    if is_through_hole(combined) and result.startswith("贴片"):
        # 优先用 COMPONENT_TYPES 里的插件同名词，保证词表统一。
        body = result[2:]
        for kind in COMPONENT_TYPES:
            if kind.startswith("插件") and kind[2:] == body:
                return kind
        return "插件" + body
    return result


def extract_params_from_row(spec: str, name: str, code: str) -> str:
    """规格只有文字概述时，从同行其它列提取参数补入（问题6）。

    - 若 spec 已含数字参数（阻值/容值/尺寸/型号数字），原样返回；
    - 否则从 name / code 中挑含数字且像参数的片段补到 spec 前；
    - 纯汉字说明（如"平口，注意按键长且扁…"）没有可用参数时原样保留。
    """
    result = str(spec or "").strip()
    if re.search(r"\d", result):
        return result
    # 名称里往往混写规格（"插件数码管PE0304ARNW1,0.30英寸…"）；取含数字部分。
    candidate = str(name or "").strip()
    if candidate and re.search(r"\d", candidate) and candidate != result:
        # 去掉开头已作为类型的纯汉字词，保留含数字的参数段。
        parts = [p.strip() for p in re.split(r"[,，]", candidate) if p.strip()]
        param_parts = [p for p in parts if re.search(r"\d", p)]
        if param_parts:
            return ",".join(param_parts) + (("，" + result) if result else "")
    if re.search(r"\d", str(code or "")):
        return (result + "，" if result else "") + f"编码{code}"
    return result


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
    """从规格/原名称猜测元器件基本类型（第 4 级兜底）。

    问题5修复：先判插件/直插，插件件优先返回"插件*"类型，绝不落到"贴片*"。
    """
    text = _norm(fallback_name) + " " + _norm(spec)
    through = is_through_hole(text)
    # 插件件专用词表：长词优先，确保"插件压敏电阻"先于"插件电阻"命中。
    through_kinds = [k for k in COMPONENT_TYPES if k.startswith("插件") or k in (
        "压敏电阻", "数码管", "轻触开关", "开关", "接线端子", "接插件",
    )]
    if through:
        for kind in sorted(through_kinds, key=len, reverse=True):
            if _norm(kind) in text:
                return kind
        # 插件特征命中但无明确器件词：按本体关键词给插件类型。
        if "电阻" in text or "压敏" in text:
            return "插件电阻"
        if "电容" in text:
            return "插件电容"
        if "二极管" in text:
            return "插件二极管"
        if "插座" in text or "连接器" in text or "端子" in text:
            return "插件插座"
        if "数码管" in text or "显示" in text:
            return "插件数码管"
        if "开关" in text or "按键" in text:
            return "插件开关"
        return "插件元件"
    # 贴片件：仍按原词表长词优先。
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
    """4 级链匹配，返回规范化的 (子件名称, 子件规格)。

    每级返回前都做两道后处理：
      - normalize_mounted_type：插件件不得写成贴片（问题5）；
      - extract_params_from_row：规格只有文字时从名称/编码补参（问题6）。
    """
    # 1. 现存量按编码
    if stock is not None:
        hit = stock.find_by_code(code)
        if hit is not None:
            final_name = normalize_mounted_type(hit.name or name, hit.spec or spec)
            return MatchResult(name=final_name,
                               spec=strip_type_from_spec(final_name, extract_params_from_row(hit.spec or spec, name, code)),
                               level=1, source="现存量")
    # 2. 仓库材料表按编码
    if catalog is not None:
        hit = catalog.find_by_code(code)
        if hit is not None:
            final_name = normalize_mounted_type(hit.name or name, hit.spec or spec)
            return MatchResult(name=final_name,
                               spec=strip_type_from_spec(final_name, extract_params_from_row(hit.spec or spec, name, code)),
                               level=2, source="仓库材料表")
    # 3. 现存量按规格 90% 相似
    if stock is not None and spec:
        hit = stock.find_by_spec(spec)
        if hit is not None:
            final_name = normalize_mounted_type(hit.name or guess_component_type(spec, name), spec)
            return MatchResult(name=final_name,
                               spec=strip_type_from_spec(final_name, hit.spec or spec),
                               level=3, source="现存量(规格相似)")
    # 4. 基本类型兜底：名称写类型，其余写规格
    kind = guess_component_type(spec, name)
    kind = normalize_mounted_type(kind, spec + " " + name)
    return MatchResult(name=kind,
                       spec=strip_type_from_spec(kind, extract_params_from_row(spec or name, name, code)),
                       level=4, source="基本类型兜底")
