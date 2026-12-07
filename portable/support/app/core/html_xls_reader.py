# -*- coding: utf-8 -*-
"""HTML 伪 xls 读取器（v1.1）。

企业 ERP / 网页导出的".xls"很多其实是 HTML 表格：
    - 文件头是 UTF-8 BOM + ``<html xmlns:x='urn:schemas-microsoft-com:office:excel'>``；
    - 数据行的 ``<td>`` **不写闭合标签**：``<td class=g ><font>011395</font/>``；
    - 单元格值含 ``&ensp;`` 等 HTML 实体、U+2002 空格、U+200B 零宽字符。

标准 xlrd 无法读取这类文件（E0002），故按魔数识别为 html_xls 后走本模块。
只读解析，不修改源文件；输出统一 RawSheet，与 xls/xlsx 读取器接口一致。
"""

from __future__ import annotations

import html
import re
import unicodedata
from pathlib import Path
from typing import List

from app.errors import AppError, ErrorCode
from app.logging_conf import get_logger
from app.models import RawSheet

logger = get_logger("html_xls_reader")

# 匹配一个 <td ...> 到下一个 <td/ <tr/ </tr 之间的原始内容（不依赖 </td>）。
_TD_SPLIT = re.compile(r"<t[dh]\b[^>]*>", re.IGNORECASE)
_TAG_STRIP = re.compile(r"<[^>]+>")
_ROW_SPLIT = re.compile(r"<tr\b[^>]*>.*?</tr>", re.IGNORECASE | re.DOTALL)
_ROW_OPEN = re.compile(r"<tr\b[^>]*>", re.IGNORECASE)


def _clean_cell(raw: str) -> str:
    """把一个 td 的原始片段还原为纯文本并做语义归一。"""
    text = _TAG_STRIP.sub("", raw)
    text = html.unescape(text)
    # NFKC 统一全角数字/逗号/空格；再去零宽与特殊空白。
    text = unicodedata.normalize("NFKC", text)
    for ch in ("\u200b", "\u2002", "\u2003", "\xa0", "\u3000"):
        text = text.replace(ch, " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _parse_row(row_html: str) -> List[str]:
    parts = _TD_SPLIT.split(row_html)
    # split 后第 0 段是 <tr ...> 之前/标签内文本，跳过；其余每段是一个 td 内容。
    return [_clean_cell(part) for part in parts[1:]]


def read_html_xls(path: str, sheet_name: str = "") -> RawSheet:
    """读取 HTML 伪 xls 的第一个表格，返回统一 RawSheet。

    Raises:
        AppError: E0001 文件不存在/不可读；E0003 解析失败；E1001 空表。
    """
    file_path = Path(str(path or "").strip())
    if not file_path.exists() or not file_path.is_file():
        raise AppError(ErrorCode.E0001_FILE_NOT_FOUND, detail={"path_kind": "missing"})
    try:
        raw = file_path.read_bytes()
    except OSError as exc:
        raise AppError(ErrorCode.E0001_FILE_NOT_FOUND, detail={"path_kind": "unreadable"}) from exc

    # UTF-8 BOM / GBK 两种常见导出编码兜底。
    text = ""
    for encoding in ("utf-8-sig", "gb18030", "utf-8"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if not text:
        raise AppError(ErrorCode.E0003_FILE_CORRUPTED, detail={"stage": "html_decode"})

    row_matches = _ROW_SPLIT.findall(text)
    if not row_matches:
        # 有些导出只写 <tr> 不写 </tr>，退化为按 <tr 切分。
        row_matches = _ROW_OPEN.split(text)[1:]

    values: List[List[str]] = []
    for row_html in row_matches:
        cells = _parse_row(row_html)
        if cells:
            values.append(cells)

    if not any(any(cell for cell in row) for row in values):
        raise AppError(ErrorCode.E1001_EMPTY_SHEET, detail={"stage": "html_empty"})

    width = max((len(row) for row in values), default=0)
    values = [row + [""] * (width - len(row)) for row in values]
    logger.info("html_xls_read rows=%d cols=%d", len(values), width)
    return RawSheet(values=values, merged_ranges=[], sheet_name=sheet_name or file_path.stem)


def read_html_xls_sheet(path: str, sheet_index: int = 0) -> RawSheet:
    """兼容接口：HTML 只有一个 table，sheet_index 仅保留签名。"""
    return read_html_xls(path)
