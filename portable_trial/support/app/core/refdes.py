# -*- coding: utf-8 -*-
"""位号引擎门面模块。

实现位于 ``app.models.RefDes / RefDesSet``（唯一真相源）；本模块提供
架构 §3.2 约定的函数式入口，便于核心层与单测统一调用。
"""

from __future__ import annotations

from typing import Any, List

from app.config import MERGE_THRESHOLD
from app.models import RefDes, RefDesSet


def from_text(text: Any) -> RefDesSet:
    """把混排位号文本解析为 RefDesSet。"""
    return RefDesSet.from_text(text)


def to_ranges(refs: RefDesSet, threshold: int = MERGE_THRESHOLD) -> str:
    """把 RefDesSet 输出为规范区间串。"""
    return refs.to_ranges(threshold)


def natural_sorted(refs: RefDesSet) -> List[RefDes]:
    """自然序位号列表。"""
    return refs.natural_sorted()


__all__ = ["RefDes", "RefDesSet", "from_text", "to_ranges", "natural_sorted"]
