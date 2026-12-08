# -*- coding: utf-8 -*-
"""序号重排与用量重算：两者都是派生字段，永不信任输入值。

无论源表中间/两头增删改行，每次 process() 都从零重算：
主供行按面序 A→B、面内保持源行序 -> seq=1..N；qty := refdes.count()。
替代行不占序号、不分配用量。
"""

from __future__ import annotations

import re
import unicodedata
from typing import List

from app.logging_conf import get_logger
from app.models import BomDocument, RowType

logger = get_logger("renumber")


def _spec_family(spec: str) -> str:
    """规格"族"：去掉数值后的封装/精度模板。

    例如 ``220Ω-0603,5%,1/10W`` 与 ``120Ω-0603,5%,1/10W`` 同族
    ``-0603,5%,1/10W``；只有同族行之间才按数值排序，避免打乱不同器件。
    """
    text = unicodedata.normalize("NFKC", str(spec or "")).strip().lower()
    # 去掉开头的数值+单位（100Ω / 2.2k / 0Ω / 49.9Ω）
    text = re.sub(r"^\s*\d+(?:\.\d+)?\s*(?:ω|Ω|k|m|r)?\s*", "", text)
    return re.sub(r"\s+", "", text)


def _spec_value(spec: str) -> float:
    """规格开头的数值归一化成欧姆，用于同族升序。解析不到返回 -1（排最后）。"""
    text = unicodedata.normalize("NFKC", str(spec or "")).strip().lower()
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(ω|Ω|k|m|r)?", text)
    if not m:
        return -1.0
    value = float(m.group(1))
    unit = (m.group(2) or "").lower()
    if unit == "k":
        value *= 1000
    elif unit == "m":
        value *= 1_000_000
    return value


# ---------- 通用器件分组排序（任意清单） ----------
# 常规 BOM 的器件先后：无源 -> 分立 -> 集成 -> 机电 -> 结构。
_TYPE_ORDER: tuple = (
    "线路板",
    "贴片电阻", "插件电阻", "电阻",
    "贴片压敏电阻", "插件压敏电阻", "压敏电阻",
    "贴片热敏电阻", "插件热敏电阻", "热敏电阻",
    "贴片电容", "插件电容", "电容",
    "贴片电解电容", "插件电解电容", "电解电容",
    "贴片电感", "插件电感", "电感",
    "贴片磁珠", "磁珠",
    "贴片肖特基二极管", "肖特基二极管", "贴片稳压二极管", "稳压二极管",
    "贴片TVS管", "TVS管", "贴片整流二极管", "贴片发光二极管", "发光二极管",
    "贴片二极管", "插件二极管", "二极管", "桥堆", "整流桥",
    "贴片三极管", "插件三极管", "三极管",
    "贴片光耦", "插件光耦", "光耦",
    "贴片MOS管", "插件MOS管", "MOS管",
    "贴片芯片", "芯片",
    "贴片晶振", "插件晶振", "晶振",
    "蜂鸣器",
    "继电器",
    "接插件", "插件插座", "连接器", "接线端子", "插座",
    "数码管",
    "开关",
    "保险丝",
    "电池",
    "电位器",
    "变压器",
    "模块",
)

# 封装由小到大：片式尺寸在前，二极管/三极管封装居中，插件/大功率在后。
_PACKAGE_RANK: dict = {
    "0201": 1, "0402": 2, "0603": 3, "0805": 4, "1206": 5,
    "1210": 6, "1812": 7, "2010": 8, "2512": 9,
    "SOD-523": 19, "SOD-323": 20, "SOD-123": 21, "SOD-80": 22,
    "SMA": 25, "SMB": 26, "SMC": 27,
    "SOT-23": 30, "SOT-223": 31, "SOT-89": 32,
    "MSOP": 38, "SOP": 40, "SSOP": 41, "TSSOP": 42,
    "QFN": 43, "DFN": 44, "QFP": 45, "LQFP": 46, "BGA": 47,
    "TO-92": 50, "TO-220": 51,
    "DIP": 55,
}


def _type_rank(name: str) -> int:
    """器件类型排序位；未知类型排最后。"""
    text = str(name or "")
    for index, kind in enumerate(_TYPE_ORDER):
        if kind and kind in text:
            return index
    return len(_TYPE_ORDER) + 1


def _capacitance_pf(spec: str) -> float:
    """容值归一到 pF：104/50V -> 100000，20P -> 20，10uF -> 10e6。"""
    text = unicodedata.normalize("NFKC", str(spec or "")).strip().lower().replace("μ", "u")
    if not text or re.match(r"^(nc|ns|n/?c)\b", text):
        return float("inf")
    match = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(p|n|u|m)?\s*f", text)
    if match:
        factor = {"p": 1.0, "n": 1e3, "u": 1e6, "m": 1e9, "": 1.0}[match.group(2) or ""]
        return float(match.group(1)) * factor
    match = re.match(r"^(\d{3})(?!\d)", text)
    if match:
        code = match.group(1)
        return float(int(code[:2]) * (10 ** int(code[2])))
    match = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(p|n|u|m)?\b", text)
    if match:
        factor = {"p": 1.0, "n": 1e3, "u": 1e6, "m": 1e9, "": 1.0}[match.group(2) or ""]
        return float(match.group(1)) * factor
    return float("inf")


def _resistance_ohm(spec: str) -> float:
    """阻值归一到 Ω：4.7K -> 4700，0R -> 0，100Ω -> 100。

    只有「纯三位数字」才按 EIA 码（104 -> 100kΩ）解释；带 K/M/R/Ω 单位时
    直接按数值×倍率，避免 100K 被当成 100 的三位码解析成 10Ω。
    """
    text = unicodedata.normalize("NFKC", str(spec or "")).strip().lower().replace("ω", "ω")
    if not text or re.match(r"^(nc|ns|n/?c)\b", text):
        return float("inf")
    # 不要求单位后是词边界：4.7KNC 表示 4.7K 且不贴片，仍应按 4.7K 解析。
    match = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(k|m|r|ω|ohm)?", text)
    if match:
        number = match.group(1)
        unit = (match.group(2) or "").lower()
        if unit in ("k", "m", "r"):
            factor = {"k": 1e3, "m": 1e6, "r": 1.0}[unit]
            return float(number) * factor
        if unit in ("ω", "ohm"):
            return float(number)
        if re.fullmatch(r"\d{3}", number):
            return float(int(number[:2]) * (10 ** int(number[2])))
        return float(number)
    return float("inf")


def _inductance_uh(spec: str) -> float:
    """感值归一到 uH：4.7nH/10uH/2.2mH。

    型号前缀可能带无关数字（EE8.3-10mH），所以先在整串里找「数值+单位」，
    找不到才退回第一个数字。
    """
    text = unicodedata.normalize("NFKC", str(spec or "")).strip().lower().replace("μ", "u")
    if not text:
        return float("inf")
    match = re.search(r"(\d+(?:\.\d+)?)\s*(p|n|u|m)?\s*h\b", text)
    if match:
        factor = {"p": 1e-6, "n": 1e-3, "u": 1.0, "m": 1e3, "": 1.0}[match.group(2) or ""]
        return float(match.group(1)) * factor
    match = re.search(r"\d+(?:\.\d+)?", text)
    return float(match.group()) if match else float("inf")


def _param_value(name: str, spec: str) -> float:
    """组内参数值：电容/电阻/电感按物理量归一，其余取首个数字。"""
    text = str(name or "")
    if "电容" in text:
        return _capacitance_pf(spec)
    if "电阻" in text:
        return _resistance_ohm(spec)
    if "电感" in text:
        return _inductance_uh(spec)
    match = re.search(r"\d+(?:\.\d+)?", str(spec or ""))
    return float(match.group()) if match else float("inf")


def _package_rank(spec: str) -> int:
    """封装由小到大排序位；识别不到排最后。"""
    raw = unicodedata.normalize("NFKC", str(spec or "")).upper()
    compact = re.sub(r"[\s\-_./]", "", raw)
    # 长封装名优先：TSSOP 不能被 SOP 抢先，LQFP 不能被 QFP 抢先。
    for size, rank in sorted(_PACKAGE_RANK.items(), key=lambda item: len(item[0]), reverse=True):
        if re.sub(r"[\s\-_./]", "", size) in compact:
            return rank
    match = re.search(r"SOD-?\d{2,3}|SOT-?\d{2,3}|SOIC|SSOP|TSSOP|MSOP|SOP|QFN|DFN|QFP|LQFP|BGA|DIP|TO-?\d{2,3}", raw)
    if match:
        family = re.sub(r"\d+$", "", match.group(0))
        for key, rank in _PACKAGE_RANK.items():
            if key.replace("-", "") == family.replace("-", ""):
                return rank
        return 60
    return 99


class Renumberer:
    """序号/用量重算器。"""

    def renumber(self, doc: BomDocument) -> None:
        """主供行确定性重排。"""
        main_rows = [row for row in doc.rows if row.row_type is RowType.MAIN]
        side_split = bool(doc.meta.get("side_split", True))
        # 行序此时已由 sort_by_component 排好；这里只按面别做稳定分组，
        # 组内保持当前顺序，序号才不会与清单实际顺序脱节。
        if side_split:
            ordered = sorted(main_rows, key=lambda row: row.side.rank)
        else:
            ordered = main_rows

        for sequence, row in enumerate(ordered, start=1):
            row.seq = sequence
        for row in doc.rows:
            if row.row_type is not RowType.MAIN:
                row.seq = 0
        logger.info("renumbered count=%d side_split=%s", len(ordered), side_split)

    def sort_by_spec_value(self, doc: BomDocument) -> None:
        """问题2：同规格族内按数值升序（100Ω→120Ω→220Ω）。

        只重排"连续相邻、规格族相同"的主供行块，替代料跟随其主供整体移动，
        不同族/不同面保持原顺序，避免把清单按数值全局打乱。
        """
        rows = doc.rows
        # 主供行索引序列（保持面分段：只在同一 side 内做连续块排序）。
        i = 0
        moved = 0
        while i < len(rows):
            row = rows[i]
            if row.row_type is not RowType.MAIN:
                i += 1
                continue
            family = _spec_family(row.spec)
            if not family:
                i += 1
                continue
            # 找连续主供块：后续主供同族同面，中间可夹替代料。
            block: List[int] = []
            j = i
            last_main = i
            while j < len(rows):
                cur = rows[j]
                if cur.row_type is RowType.MAIN:
                    if _spec_family(cur.spec) != family or cur.side != row.side:
                        break
                    last_main = j
                    block.append(j)
                j += 1
            if len(block) >= 2:
                # 每块 = 主供 + 其后的替代料；按规格数值升序重排块。
                units: List[List[int]] = []
                for pos, main_idx in enumerate(block):
                    end = block[pos + 1] if pos + 1 < len(block) else last_main + 1
                    # 块终点：下一个主供之前（含其替代料）。
                    if pos + 1 < len(block):
                        end = block[pos + 1]
                    else:
                        end = main_idx + 1
                        while end < len(rows) and rows[end].row_type is not RowType.MAIN:
                            end += 1
                    units.append(list(range(main_idx, end)))
                order = sorted(
                    range(len(units)),
                    key=lambda k: (_spec_value(rows[units[k][0]].spec), units[k][0]),
                )
                new_rows: List[object] = []
                for k in order:
                    new_rows.extend(rows[idx] for idx in units[k])
                start = units[0][0]
                end = units[-1][-1] + 1
                rows[start:end] = new_rows
                moved += len(units)
                i = end
            else:
                i += 1
        logger.info("spec_sorted units=%d", moved)

    def sort_by_component(self, doc: BomDocument) -> None:
        """任意清单通用排序：面别 -> 器件类型 -> 参数值升序 -> 封装升序。

        以「主供行 + 其后的替代料」为一个整体移动，替代料始终跟随主供。
        线路板固定排在各面最前；识别不到类型的行排到最后并保持原相对顺序。
        """
        rows = doc.rows
        units: List[List[int]] = []
        index = 0
        while index < len(rows):
            if rows[index].row_type is not RowType.MAIN:
                index += 1
                continue
            end = index + 1
            while end < len(rows) and rows[end].row_type is not RowType.MAIN:
                end += 1
            units.append(list(range(index, end)))
            index = end

        def unit_key(unit: List[int]) -> tuple:
            row = rows[unit[0]]
            name = str(row.name or "")
            board = 0 if "线路板" in name else 1
            return (
                row.side.rank,
                board,
                _type_rank(name),
                _param_value(name, row.spec),
                _package_rank(row.spec),
                row.source_index,
            )

        units.sort(key=unit_key)
        ordered: List[object] = []
        for unit in units:
            ordered.extend(rows[position] for position in unit)
        included = {position for unit in units for position in unit}
        for position, row in enumerate(rows):
            if position not in included:
                ordered.append(row)
        doc.rows[:] = ordered
        logger.info("component_sorted units=%d", len(units))

    def recompute_qty(self, doc: BomDocument) -> None:
        """用量 = 位号数；替代行置 0。"""
        for row in doc.rows:
            if row.row_type is RowType.MAIN:
                # 线路板行无位号但按 1 块计（对齐规范清单模板 R86）。
                row.qty = 1.0 if row.name == "线路板" else float(row.refdes.count())
            else:
                row.qty = 0.0
        logger.info("qty_recomputed main=%d", sum(1 for row in doc.rows if row.row_type is RowType.MAIN))


def renumber_rows(doc: BomDocument) -> None:
    """函数式入口。"""
    Renumberer().renumber(doc)


def recompute_quantities(doc: BomDocument) -> None:
    """函数式入口。"""
    Renumberer().recompute_qty(doc)
