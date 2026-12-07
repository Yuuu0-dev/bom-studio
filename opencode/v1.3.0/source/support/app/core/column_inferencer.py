# -*- coding: utf-8 -*-
"""按内容不变量推断列语义（L04 / R14）。

字段身份由数据特征决定，表头只作弱提示（权重 <=0.2）。
序号/编码/单价/坐标列对"用量"做硬性负向排除，避免把最大数字列当用量。
元信息行、标题行、签字行自动跳过，不污染统计分布。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Tuple

from app.config import (
    COLUMN_ALIASES,
    FEATURE_THRESHOLD,
    HEADER_ALIAS_CAP,
    HEADER_SCAN_MAX_ROWS,
    MIN_HEADER_HITS,
    NEGATIVE_QTY_HEADERS,
)
from app.errors import AppError, ErrorCode
from app.logging_conf import get_logger
from app.models import ColumnMap, RawSheet, parse_number

logger = get_logger("column_inferencer")


@dataclass
class _ColumnScores:
    """单列五类特征分 + 表头提示。"""

    index: int
    header: str
    alias_role: str = ""
    alias_strength: float = 0.0
    refdes: float = 0.0
    qty: float = 0.0
    seq: float = 0.0
    code: float = 0.0
    text: float = 0.0

    def combined(self, role: str) -> float:
        """内容分占 0.8，表头别名最多 0.2。"""
        # 角色名 REF_DES 与特征字段名 refdes 不同名，显式映射避免取到默认 0。
        field_name = "refdes" if role == "REF_DES" else role.lower()
        content = getattr(self, field_name, 0.0)
        bonus = min(HEADER_ALIAS_CAP, self.alias_strength * HEADER_ALIAS_CAP)
        if self.alias_role == role:
            return 0.8 * content + bonus
        return 0.8 * content + bonus * 0.15


class ColumnInferencer:
    """列角色推断器。"""

    def infer(self, raw: RawSheet) -> ColumnMap:
        """推断列映射。

        Raises:
            AppError: E2001 置信度不足；E2002 同一角色多列难分。
        """
        values = raw.values
        if not values:
            raise AppError(ErrorCode.E1001_EMPTY_SHEET, detail={"stage": "infer"})

        header_row = self._find_header_row(raw)
        data_rows = self._data_rows(raw, header_row)
        if not data_rows:
            raise AppError(ErrorCode.E1001_EMPTY_SHEET, detail={"stage": "infer_no_data"})

        width = max((len(row) for row in values), default=0)
        headers: List[str] = []
        for col in range(width):
            headers.append(values[header_row][col] if header_row >= 0 else "")

        scores: List[_ColumnScores] = []
        for col in range(width):
            cells = [values[row][col] if col < len(values[row]) else "" for row in data_rows]
            scores.append(self._score_column(col, headers[col], cells))

        cmap = ColumnMap(header_row=header_row)
        if header_row >= 0:
            cmap.warnings.append({"kind": "header_row", "row": header_row})
        used: set[int] = set()

        # 关键列按"独特性最强"依次抢占，避免一列被两个角色同时占用。
        for role in ("REF_DES", "CODE", "QTY"):
            best = self._pick(scores, used, role, required=True)
            used.add(best.index)
            cmap.index_by_role[role] = best.index
            cmap.confidence[role] = round(best.combined(role), 4)

        seq_pick = self._pick_optional(scores, used, "SEQ")
        if seq_pick is not None:
            used.add(seq_pick.index)
            cmap.index_by_role["SEQ"] = seq_pick.index
            cmap.confidence["SEQ"] = round(seq_pick.combined("SEQ"), 4)

        # 文本类列：别名优先，其次按内容分布（单位短、规格含数字、名称多汉字、备注兜底）。
        for role in ("UNIT", "NAME", "SPEC", "NOTE", "SIDE_HINT", "EXTRA"):
            pick = self._pick_text(scores, used, role, values, data_rows)
            if pick is not None:
                used.add(pick.index)
                cmap.index_by_role[role] = pick.index
                cmap.confidence[role] = round(pick.combined("text"), 4)

        logger.info(
            "column_inferred header_row=%d roles=%d ambiguous_check=done",
            header_row, len(cmap.index_by_role),
        )
        return cmap

    # ---------- 表头与数据行 ----------
    def _find_header_row(self, raw: RawSheet) -> int:
        """在前若干行中找"多列 + 后续行结构一致"的表头行。

        单行元信息描述不会被误判为表头（L04 第 4 条）。
        """
        values = raw.values
        excluded = set(raw.title_rows) | set(raw.signature_rows) | set(raw.meta_rows)
        best_row = -1
        best_score = 0.0
        limit = min(len(values), HEADER_SCAN_MAX_ROWS)
        for row_index in range(limit):
            if row_index in excluded:
                continue
            texts = [cell for cell in values[row_index] if cell]
            if len(texts) < MIN_HEADER_HITS:
                continue
            hits = sum(1 for text in texts if self._alias(text)[0])
            follow = 0
            for next_index in range(row_index + 1, min(row_index + 6, len(values))):
                if next_index in excluded:
                    continue
                if sum(1 for cell in values[next_index] if cell) >= MIN_HEADER_HITS:
                    follow += 1
            score = hits + min(follow, 3) * 0.3
            if hits >= MIN_HEADER_HITS and score > best_score:
                best_row = row_index
                best_score = score
        return best_row

    def _data_rows(self, raw: RawSheet, header_row: int) -> List[int]:
        """表头之后、非标题/签字/元信息、非空的行。"""
        excluded = set(raw.title_rows) | set(raw.signature_rows) | set(raw.meta_rows)
        start = header_row + 1 if header_row >= 0 else 0
        rows: List[int] = []
        for index in range(start, len(raw.values)):
            if index in excluded:
                continue
            if not any(cell for cell in raw.values[index]):
                continue
            rows.append(index)
        return rows

    # ---------- 特征 ----------
    @staticmethod
    def _alias(header_text: str) -> Tuple[str, float]:
        """表头别名 -> (角色, 强度)。只作弱提示。"""
        text = unicodedata.normalize("NFKC", str(header_text or "")).strip().lower()
        text = re.sub(r"[\s_\-()（）:：]+", "", text)
        if not text:
            return "", 0.0
        for role, aliases in COLUMN_ALIASES.items():
            for alias in aliases:
                candidate = re.sub(r"[\s_\-()（）:：]+", "", alias.lower())
                if not candidate:
                    continue
                if text == candidate:
                    return role, 1.0
                if len(candidate) >= 2 and (candidate in text or text in candidate):
                    return role, 0.65
        return "", 0.0

    def _is_negative_qty_header(self, header_text: str) -> bool:
        """序号/编码/单价/坐标等列硬降权，不能当用量。"""
        alias_role, _ = self._alias(header_text)
        if alias_role in ("SEQ", "CODE", "EXTRA", "SIDE_HINT"):
            return True
        text = unicodedata.normalize("NFKC", str(header_text or "")).lower()
        text = re.sub(r"[\s_\-()（）]+", "", text)
        for token in NEGATIVE_QTY_HEADERS:
            normalized = re.sub(r"[\s_\-()（）]+", "", token.lower())
            if not normalized:
                continue
            if len(normalized) <= 2 and normalized.isalpha():
                # X/Y/Z 这类坐标代号必须整词匹配：否则 "Qty"/"Quantity" 里的 y
                # 会被当成 Y 坐标，把真正的用量列硬性降权到 0.08 -> E2001。
                if re.search(rf"(?<![a-z]){re.escape(normalized)}(?![a-z])", text):
                    return True
            elif normalized in text:
                return True
        return False

    def _score_column(self, index: int, header_text: str, cells: List[str]) -> _ColumnScores:
        """计算五类内容特征分。"""
        result = _ColumnScores(index=index, header=header_text)
        alias_role, alias_strength = self._alias(header_text)
        result.alias_role = alias_role
        result.alias_strength = alias_strength

        non_empty = [cell for cell in cells if cell]
        total = len(non_empty)
        if total == 0:
            return result

        number_values = [parse_number(cell) for cell in non_empty]
        numeric_count = sum(1 for value in number_values if value is not None)
        numeric_ratio = numeric_count / total
        refdes_count = sum(1 for cell in non_empty if self._looks_like_refdes(cell))
        code_count = sum(1 for cell in non_empty if self._looks_like_code(cell))
        text_count = sum(1 for cell in non_empty if self._looks_like_text(cell))

        result.refdes = refdes_count / total
        result.code = code_count / total
        result.text = text_count / total
        result.seq = numeric_ratio * self._sequence_quality(number_values)
        qty_quality = self._qty_quality(number_values, header_text)
        # 硬性负向排除：命中"单价/坐标/编码/序号"等表头时，用量分直接乘 0.1。
        penalty = 0.1 if self._is_negative_qty_header(header_text) else 1.0
        result.qty = numeric_ratio * qty_quality * penalty
        return result

    @staticmethod
    def _looks_like_refdes(cell: str) -> bool:
        """位号内容不变量：字母前缀+数字，可混排逗号/顿号/空格/区间。

        为什么排除前导零（C001）：编码列常用 C001 这种形式，位号通常是 C1；
        把它排除可让"代号"与"子件编码"在表头缺失时也能靠内容区分。
        """
        text = unicodedata.normalize("NFKC", cell.strip())
        if not text or re.fullmatch(r"\d+(?:\.\d+)?", text):
            return False
        if any("\u4e00" <= char <= "\u9fff" for char in text):
            return False
        normalized = re.sub(r"\s*[-–—~]\s*", "-", text)
        normalized = re.sub(r"[,、;；\s]+", ",", normalized).strip(",")
        tokens = [token for token in normalized.split(",") if token]
        if not tokens:
            return False
        for token in tokens:
            parts = token.split("-")
            if len(parts) > 2:
                return False
            for part in parts:
                match = re.fullmatch(r"([A-Za-z]+)(0*\d+)", part.strip())
                if match is None:
                    return False
                digits = match.group(2)
                if len(digits) > 1 and digits.startswith("0"):
                    return False
        return True

    @staticmethod
    def _looks_like_code(cell: str) -> bool:
        """编码内容不变量：长数字码、前导零定长码、数字主导料号、字母数字混合码。

        为什么不能假设编码一定含字母：真实 BOM 的子件编码常是 ``016020``、
        ``011001``、``113032-1`` 这类纯数字/数字主导串。旧实现把纯数字一律
        排除，导致真实样本的编码列得分 0.011 -> E2001（构造样本用 C001 才通过）。

        与序号列的区分靠"形态"而不是"是不是数字"：
        - 序号是 1..N 连续小整数（通常 <=4 位、无前导零）；
        - 编码是 >=5 位纯数字、带前导零的定长串，或数字占比 >=70% 的料号。
        """
        text = unicodedata.normalize("NFKC", cell.strip()).upper()
        if not text:
            return False

        # 带小数点的数值是数量/单价/坐标，不是编码。
        if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text):
            digits = text.lstrip("+-")
            if "." in text:
                return False
            if len(digits) >= 5:
                return True
            # 前导零的定长码（0160）即使只有 4 位也更像编码而非序号。
            return len(digits) >= 4 and digits.startswith("0")

        # 位号形态（R43 / C001 之外的标准位号）不算编码，避免争抢 REF_DES 列。
        if ColumnInferencer._looks_like_refdes(cell):
            return False

        compact = re.sub(r"[\s\-_./]", "", text)
        if not compact or not re.fullmatch(r"[A-Z0-9]+", compact):
            return False
        digits = sum(char.isdigit() for char in compact)
        if len(compact) >= 3 and digits / len(compact) >= 0.7:
            return True  # 113032-1 / 016020A / CASE01-0402
        return len(compact) >= 3 and digits >= 1  # C001 / AB12CD

    @staticmethod
    def _looks_like_text(cell: str) -> bool:
        """文本列：含汉字或较长字母串。"""
        text = cell.strip()
        if not text:
            return False
        if any("\u4e00" <= char <= "\u9fff" for char in text):
            return True
        return len(text) >= 3 and not re.fullmatch(r"[\d.,\-]+", text)

    @staticmethod
    def _sequence_quality(values: List[Optional[float]]) -> float:
        """序号列特征：非递减、跨度接近行数、首值接近 1。"""
        numbers = [value for value in values if value is not None]
        if len(numbers) < 2:
            return 0.4
        nondecreasing = sum(
            1 for previous, current in zip(numbers, numbers[1:]) if current >= previous
        )
        ratio = nondecreasing / (len(numbers) - 1)
        quality = 0.45 + 0.55 * ratio
        if numbers[0] <= 2 and numbers[-1] <= len(numbers) * 2 + 5:
            quality += 0.1
        return min(1.0, quality)

    @staticmethod
    def _qty_quality(values: List[Optional[float]], header_text: str) -> float:
        """用量列特征：小正整数、不是严格递增加一的序号序列。"""
        numbers = [value for value in values if value is not None]
        if not numbers:
            return 0.0
        valid = sum(
            1 for value in numbers if value > 0 and value <= 10000 and float(value).is_integer()
        )
        quality = valid / len(numbers)
        distinct_sorted = sorted(set(numbers))
        if len(distinct_sorted) >= 3 and all(
            right - left == 1
            for left, right in zip(distinct_sorted, distinct_sorted[1:])
        ):
            quality *= 0.6
        alias_role, _ = ColumnInferencer._alias(header_text)
        if alias_role == "QTY":
            quality = min(1.0, quality + 0.2)
        return quality

    # ---------- 角色分配 ----------
    def _pick(
        self,
        scores: List[_ColumnScores],
        used: set[int],
        role: str,
        required: bool,
    ) -> _ColumnScores:
        """选出某角色的唯一列；两列分数过近且表头无法消歧时 E2002。"""
        candidates = [score for score in scores if score.index not in used]
        ranked = sorted(candidates, key=lambda item: (-item.combined(role), item.index))
        if not ranked or ranked[0].combined(role) < FEATURE_THRESHOLD:
            raise AppError(
                ErrorCode.E2001_COLUMN_INFER_LOW,
                detail={"role": role, "best": round(ranked[0].combined(role), 3) if ranked else 0.0},
            )
        best = ranked[0]
        if len(ranked) > 1:
            second = ranked[1]
            gap = best.combined(role) - second.combined(role)
            alias_gap = abs(best.alias_strength - second.alias_strength)
            if gap < 0.03 and alias_gap < 0.35 and second.combined(role) >= FEATURE_THRESHOLD:
                raise AppError(
                    ErrorCode.E2002_AMBIGUOUS_COLUMN,
                    detail={"role": role, "candidate_count": 2},
                )
        return best

    def _pick_optional(
        self, scores: List[_ColumnScores], used: set[int], role: str
    ) -> Optional[_ColumnScores]:
        candidates = [score for score in scores if score.index not in used]
        if not candidates:
            return None
        ranked = sorted(candidates, key=lambda item: (-item.combined(role), item.index))
        if ranked[0].combined(role) < FEATURE_THRESHOLD:
            return None
        return ranked[0]

    def _pick_text(
        self,
        scores: List[_ColumnScores],
        used: set[int],
        role: str,
        values: List[List[str]],
        data_rows: List[int],
    ) -> Optional[_ColumnScores]:
        """文本类列分配：别名优先，否则按内容分布选。"""
        candidates = [score for score in scores if score.index not in used]
        if not candidates:
            return None

        def rank(item: _ColumnScores) -> Tuple[float, int]:
            base = item.combined("text")
            if item.alias_role == role:
                base += 0.2
            cells = [
                values[row][item.index] if item.index < len(values[row]) else ""
                for row in data_rows
            ]
            non_empty = [cell for cell in cells if cell]
            avg_len = sum(len(cell) for cell in non_empty) / max(1, len(non_empty))
            if role == "UNIT":
                base += 0.25 if avg_len <= 3 else -0.2
            elif role == "SPEC":
                base += 0.12 * sum(1 for cell in non_empty if re.search(r"\d", cell)) / max(1, len(non_empty))
            elif role == "NAME":
                base += 0.12 * sum(1 for cell in non_empty if re.search(r"[\u4e00-\u9fff]", cell)) / max(1, len(non_empty))
            elif role == "NOTE":
                base -= 0.05
            return (-base, item.index)

        ranked = sorted(candidates, key=rank)
        best = ranked[0]
        if -rank(best)[0] < FEATURE_THRESHOLD and best.alias_role != role:
            return None
        return best


def infer_columns(raw: RawSheet) -> ColumnMap:
    """函数式入口。"""
    return ColumnInferencer().infer(raw)
