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
    "热敏电阻", "贴片热敏电阻", "插件热敏电阻",
    "光耦", "贴片光耦", "插件光耦",
    "WIFI模块", "接插件", "保险丝", "线路板", "连接器", "继电器", "晶振", "蜂鸣器",
    "数码管", "轻触开关", "开关",
    # 通用清单补充类型：桥堆/电池/电位器/变压器/模块，以及部分安装方式组合。
    "贴片桥堆", "插件桥堆", "桥堆", "整流桥",
    "贴片电池", "插件电池", "电池",
    "贴片电位器", "插件电位器", "电位器",
    "贴片变压器", "插件变压器", "变压器",
    "贴片模块", "插件模块", "模块",
    "贴片开关", "插件MOS管",
)

# 英文 Description / LibRef -> 中文基础类型。顺序：具体型号先于通用大类，
# 否则 Bridge 会被 Diode、Schottky 会被 Diode 抢先命中。
_EN_TYPE_RULES: Tuple[Tuple[str, str], ...] = (
    (r"bridge\s*rectifier|rectifier\s*bridge|\bbridge\b", "桥堆"),
    (r"schottky", "肖特基二极管"),
    (r"zener", "稳压二极管"),
    (r"\btvs\b|transient\s*voltage", "TVS管"),
    (r"light\s*emitting|\bled\d*\b", "发光二极管"),
    (r"rectifier", "整流二极管"),
    (r"\bdiode\b", "二极管"),
    (r"optocoupler|opto-?isolator|photocoupler|photo-?coupler", "光耦"),
    (r"mosfet|n-?channel|p-?channel|\bmos\b", "MOS管"),
    (r"transistor|\bbjt\b|\bnpn\b|\bpnp\b", "三极管"),
    (r"varistor", "压敏电阻"),
    (r"thermistor|\bntc\b", "热敏电阻"),
    (r"op-?amp|amplifier", "芯片"),
    (r"regulator|\bldo\b", "芯片"),
    (r"\bmcu\b|microcontroller|\bcpu\b|processor", "芯片"),
    (r"eeprom|flash|memory|\bram\b", "芯片"),
    (r"driver|motor\s*driver", "芯片"),
    (r"\bic\b|\bchip\b|integrated\s*circuit", "芯片"),
    (r"crystal|oscillator|\bxtal\b|resonator", "晶振"),
    (r"buzzer|\bbell\b", "蜂鸣器"),
    (r"relay", "继电器"),
    (r"connector|header|socket|terminal|\busb\b|rj45|\bjack\b", "接插件"),
    (r"battery|\bcell\b", "电池"),
    (r"\bfuse\b|\bptc\b", "保险丝"),
    (r"switch|button|\bkey\b", "开关"),
    (r"potentiometer|trimmer|\bpot\b", "电位器"),
    (r"transformer", "变压器"),
    (r"inductor|\bind\b|choke", "电感"),
    (r"ferrite\s*bead|\bbead\b", "磁珠"),
    (r"capacitor|\bcap\b|mlcc", "电容"),
    (r"resistor|\bres\b|\brn\b", "电阻"),
    (r"wifi|bluetooth|module", "模块"),
    (r"\bpcb\b|printed\s*circuit", "线路板"),
)

# 可加「贴片/插件」前缀的基础类型；其余（桥堆/接插件/电池…）保持本体名。
_MOUNT_PREFIXABLE = {
    "电阻", "电容", "电感", "二极管", "三极管", "MOS管", "晶振",
    "蜂鸣器", "继电器", "开关", "芯片", "桥堆", "电池", "电位器",
    "变压器", "模块", "肖特基二极管", "稳压二极管", "TVS管",
    "整流二极管", "发光二极管", "电解电容", "压敏电阻", "热敏电阻", "光耦",
}

# 位号前缀 -> 基础类型：名称/描述都认不出时的最后一道内容判据。
_REFDES_TYPE_HINTS: Tuple[Tuple[str, str], ...] = (
    ("LED", "发光二极管"), ("TVS", "TVS管"), ("ZD", "稳压二极管"),
    ("ZR", "压敏电阻"), ("ZNR", "压敏电阻"), ("RV", "压敏电阻"), ("MOV", "压敏电阻"),
    ("NTC", "热敏电阻"), ("PTC", "热敏电阻"), ("TH", "热敏电阻"), ("RT", "热敏电阻"),
    ("FB", "磁珠"), ("BZ", "蜂鸣器"), ("BUZ", "蜂鸣器"), ("B", "蜂鸣器"),
    ("RLY", "继电器"), ("BT", "电池"), ("RP", "电位器"),
    ("SW", "开关"), ("CN", "接插件"), ("XP", "接插件"), ("XS", "接插件"),
    ("J", "接插件"), ("P", "接插件"), ("F", "保险丝"), ("T", "变压器"),
    ("Y", "晶振"), ("X", "晶振"), ("L", "电感"), ("D", "二极管"),
    ("Q", "三极管"), ("U", "芯片"), ("IC", "芯片"), ("R", "电阻"), ("C", "电容"),
)


# 规格开头的「数值+单位」是比封装名更可靠的器件类别证据：
# 1mH-XTAL-5.5mm 是电感，不能因为封装里带 XTAL 就判成晶振。
_VALUE_UNIT_PATTERN = re.compile(
    r"^\s*(?:\d+(?:\.\d+)?)\s*(?:p|n|u|m)?\s*(f|h|ω|ohm|r)\b",
    re.IGNORECASE,
)


def _value_unit_base(spec: str) -> str:
    """按规格开头的物理单位判断基础类型；识别不到返回空串。"""
    text = _norm(spec).replace("μ", "u")
    match = _VALUE_UNIT_PATTERN.match(text)
    if not match:
        return ""
    unit = match.group(1).lower()
    if unit == "f":
        return "电容"
    if unit == "h":
        return "电感"
    if unit in ("ω", "ohm", "r"):
        return "电阻"
    return ""


def _mounting_of(text: str) -> str:
    """安装方式：插件优先（避免压敏/数码管被写成贴片），否则默认贴片。"""
    if is_through_hole(text):
        return "插件"
    return "贴片"


def _apply_mounting(base: str, mounting: str) -> str:
    """给基础类型加安装方式前缀；不可加前缀的类型原样返回。"""
    if base not in _MOUNT_PREFIXABLE:
        return base
    candidate = mounting + base
    return candidate if candidate in COMPONENT_TYPES else candidate


# 中文关键词 -> 基础类型。顺序同样是具体先于通用。
_CN_KEYWORD_RULES: Tuple[Tuple[str, str], ...] = (
    ("桥堆", "桥堆"), ("整流桥", "桥堆"),
    ("肖特基", "肖特基二极管"), ("稳压二极管", "稳压二极管"), ("发光二极管", "发光二极管"),
    ("高亮", "发光二极管"), ("雾状", "发光二极管"),
    ("TVS", "TVS管"), ("场效应管", "MOS管"), ("MOS管", "MOS管"),
    ("光电耦合", "光耦"), ("光耦", "光耦"),
    ("三极管", "三极管"), ("晶体管", "三极管"), ("二极管", "二极管"),
    ("电解电容", "电解电容"), ("钽电容", "电容"), ("陶瓷电容", "电容"),
    ("压敏电阻", "压敏电阻"), ("热敏电阻", "热敏电阻"), ("光敏电阻", "电阻"),
    ("电容", "电容"), ("电阻", "电阻"),
    ("电感", "电感"), ("磁珠", "磁珠"), ("晶振", "晶振"), ("晶体", "晶振"),
    ("蜂鸣器", "蜂鸣器"), ("继电器", "继电器"),
    ("插座", "接插件"), ("连接器", "接插件"), ("接插件", "接插件"), ("端子", "接插件"),
    ("开关", "开关"), ("按键", "开关"), ("保险丝", "保险丝"), ("电池", "电池"),
    ("电位器", "电位器"), ("变压器", "变压器"), ("数码管", "数码管"),
    # PCB 放最后：避免「PCB端子」被当成线路板，端子规则优先。
    ("PCB板", "线路板"), ("印制板", "线路板"), ("线路板", "线路板"), ("PCB", "线路板"),
)


def _english_base_type(text: str) -> str:
    lowered = _norm(text)
    for pattern, base in _EN_TYPE_RULES:
        if re.search(pattern, lowered):
            return base
    return ""


def _chinese_base_type(text: str) -> str:
    lowered = _norm(text)
    for keyword, base in _CN_KEYWORD_RULES:
        if _norm(keyword) in lowered:
            return base
    return ""


def _refdes_base_type(hint: str) -> str:
    """位号前缀推断：R11 -> R -> 电阻；只看提示串开头的字母。"""
    match = re.match(r"^\s*([A-Za-z]+)", str(hint or ""))
    if not match:
        return ""
    prefix = match.group(1).upper()
    # 测试点/标记/丝印/logo 不是元器件，不能按首字母硬套类型。
    if prefix in (
        "TP", "QC", "MARK", "ROHS", "LOGO", "FID", "HV", "HIGHVOLTAGE",
        "TIP", "QRCODE", "LABEL",
    ):
        return ""
    for key, base in _REFDES_TYPE_HINTS:
        if prefix == key:
            return base
    for key, base in _REFDES_TYPE_HINTS:
        if prefix.startswith(key):
            return base
    return ""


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
    r"插件|直插|插件式|穿孔|DIP|THT|TO-?(?:92|126|220|247|3)\b|轴向|径向|"
    r"压敏电阻|数码管|轻触开关|接线端子|P=\d|针|排针|排母", re.IGNORECASE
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


def guess_component_type(spec: str, fallback_name: str = "", hint: str = "") -> str:
    """从规格/名称/位号提示猜测元器件基本类型（第 4 级兜底）。

    v1.4.2：通用识别——支持英文 Description/LibRef（Capacitor/Resistor/
    Diode/Bridge/Relay/Connector…）、Cadence Footprint 与 R/C/D/Q/U/J 位号前缀；
    先定器件本体，再按封装/直插特征补「贴片/插件」前缀。
    """
    name_text = str(fallback_name or "")
    spec_text = str(spec or "")
    hint_text = str(hint or "")
    combined = " ".join((name_text, spec_text, hint_text))
    text = _norm(combined)
    mounting = _mounting_of(combined)

    # 1) 名称列优先（Description / 子件名称）：名称是器件类型的最强证据。
    #    只有名称认不出时，才让规格/封装/位号参与判断，避免封装名里的 XTAL/MOS
    #    等因素把本体类型带偏。
    base = _english_base_type(name_text) or _chinese_base_type(name_text)

    # 2) 名称无信息 -> 物理单位 > 位号前缀 > 规格文字。
    if not base:
        base = (
            _value_unit_base(spec_text)
            or _refdes_base_type(hint_text)
            or _english_base_type(spec_text + " " + hint_text)
            or _chinese_base_type(spec_text + " " + hint_text)
        )

    # 3) 词表本体兜底：长词优先；匹配本体时去掉“贴片/插件”前缀。
    if not base:
        for kind in sorted(COMPONENT_TYPES, key=len, reverse=True):
            key = _norm(kind)
            if not key:
                continue
            # body 必须从原始 kind 切片，保留 MCU/TVS 等大小写，不能用归一化后的 key。
            body = kind[2:] if kind.startswith(("贴片", "插件")) else kind
            body_key = _norm(body)
            if key in text or (body_key and body_key in text):
                base = body if kind.startswith(("贴片", "插件")) else kind
                break

    # 4) 位号前缀提示（R/C/D/Q/U/J…）：名称与规格都认不出时使用。
    if not base:
        base = _refdes_base_type(hint)

    if not base:
        return "插件元件" if mounting == "插件" else "贴片元件"
    return _apply_mounting(base, mounting)


def _has_chinese(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", str(text or "")))


def match_material(code: str, name: str, spec: str,
                   stock: Optional[StockIndex] = None,
                   catalog: Optional[CatalogIndex] = None,
                   hint: str = "") -> MatchResult:
    """4 级链匹配，返回规范化的 (子件名称, 子件规格)。

    每级返回前都做后处理：
      - 名称若不是中文类型（英文 Capacitor/数字 39101.0），改用通用识别；
      - normalize_mounted_type：插件件不得写成贴片（问题5）；
      - extract_params_from_row：规格只有文字时从名称/编码补参（问题6）。
    """
    def _canonical_name(candidate: str, spec_value: str) -> str:
        text = str(candidate or "").strip()
        if text and _has_chinese(text):
            return text
        return guess_component_type(spec_value or spec, name, hint)

    # 1. 现存量按编码
    if stock is not None:
        hit = stock.find_by_code(code)
        if hit is not None:
            final_name = normalize_mounted_type(
                _canonical_name(hit.name or name, hit.spec or spec),
                hit.spec or spec,
            )
            return MatchResult(name=final_name,
                               spec=strip_type_from_spec(final_name, extract_params_from_row(hit.spec or spec, name, code)),
                               level=1, source="现存量")
    # 2. 仓库材料表按编码
    if catalog is not None:
        hit = catalog.find_by_code(code)
        if hit is not None:
            final_name = normalize_mounted_type(
                _canonical_name(hit.name or name, hit.spec or spec),
                hit.spec or spec,
            )
            return MatchResult(name=final_name,
                               spec=strip_type_from_spec(final_name, extract_params_from_row(hit.spec or spec, name, code)),
                               level=2, source="仓库材料表")
    # 3. 现存量按规格 90% 相似
    if stock is not None and spec:
        hit = stock.find_by_spec(spec)
        if hit is not None:
            final_name = normalize_mounted_type(
                _canonical_name(hit.name or name, spec),
                spec,
            )
            return MatchResult(name=final_name,
                               spec=strip_type_from_spec(final_name, hit.spec or spec),
                               level=3, source="现存量(规格相似)")
    # 4. 基本类型兜底：名称写类型，其余写规格
    kind = guess_component_type(spec, name, hint)
    kind = normalize_mounted_type(kind, spec + " " + name)
    return MatchResult(name=kind,
                       spec=strip_type_from_spec(kind, extract_params_from_row(spec or name, name, code)),
                       level=4, source="基本类型兜底")
