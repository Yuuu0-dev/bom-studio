# -*- coding: utf-8 -*-
"""拖拽上传接口（``GuiApi.upload`` / ``sniff_format`` / ``safe_file_name``）测试。

覆盖 v1.2.2 的核心承诺：浏览器只给内容不给路径时，拖入的文件能被原样落盘并
交给白名单 worker 解析；非法输入给出可执行的中文文案而不是笼统的「读取失败」。
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gui_api import GuiApi, safe_file_name, sniff_format, uploads_dir  # noqa: E402


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def test_sniff_format_by_content_not_extension() -> None:
    """L04：形态由内容决定，扩展名与表头都不可信。"""
    assert sniff_format(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest") == "xls"
    assert sniff_format(b"PK\x03\x04rest") == "xlsx"
    assert sniff_format(b"PK\x05\x06") == "xlsx"
    assert sniff_format(b"\xef\xbb\xbf<html><table></table></html>") == "html_xls"
    assert sniff_format(b"<!DOCTYPE HTML><html>") == "html_xls"
    assert sniff_format(b"refdes,value\nR1,10k\n") == "text"
    assert sniff_format(b"\x00\x01\x02\xff\xfe\xfd") == "unknown"
    assert sniff_format(b"") == "unknown"


def test_safe_file_name_strips_path_and_illegal_chars() -> None:
    assert safe_file_name(r"C:\tmp\a:b?.xls") == "a_b_.xls"
    assert safe_file_name("../../etc/passwd") == "passwd"
    assert safe_file_name("") == "upload.bin"
    assert safe_file_name("...") == "upload.bin"
    # 中文名必须原样保留：后缀与文件名是用户核对输出的依据。
    assert safe_file_name("XT-2620-Z焊接清单.xlsx") == "XT-2620-Z焊接清单.xlsx"


def test_upload_writes_bytes_and_keeps_name(tmp_path: Path) -> None:
    api = GuiApi(tmp_path)
    raw = b"PK\x03\x04" + b"payload-bytes"
    result = api.upload("demo.xlsx", _b64(raw))

    assert result["ok"] is True
    assert result["name"] == "demo.xlsx"
    assert result["size"] == len(raw)
    assert result["format"] == "xlsx"
    written = Path(result["path"])
    assert written.is_file()
    assert written.read_bytes() == raw
    assert written.name == "demo.xlsx"


def test_upload_rejects_empty_and_broken_base64(tmp_path: Path) -> None:
    api = GuiApi(tmp_path)

    empty = api.upload("empty.xlsx", "")
    assert empty["ok"] is False
    assert empty["code"] == "E0004_UPLOAD_EMPTY"

    broken = api.upload("bad.xlsx", "!!!not-base64!!!")
    assert broken["ok"] is False
    assert broken["code"] == "E0004_UPLOAD_DECODE"
    assert "重新拖入" in broken["message"]


def test_upload_rejects_path_traversal(tmp_path: Path) -> None:
    api = GuiApi(tmp_path)
    result = api.upload("../../escape.xlsx", _b64(b"PK\x03\x04"))
    assert result["ok"] is True
    assert Path(result["path"]).parent == uploads_dir(tmp_path)
    assert Path(result["path"]).name == "escape.xlsx"


def test_upload_then_process_roundtrip(tmp_path: Path) -> None:
    """拖入的真实样本能落盘并被 worker 正常整理（内容路径与原文件等价）。"""
    sample = REPO_ROOT / "tests" / "fresh_input.xlsx"
    if not sample.is_file():
        pytest.skip("缺少 tests/fresh_input.xlsx 样本")

    api = GuiApi(REPO_ROOT / "portable")
    uploaded = api.upload(sample.name, _b64(sample.read_bytes()))
    assert uploaded["ok"] is True
    assert uploaded["format"] in ("xls", "xlsx", "html_xls")

    result = api.process(uploaded["path"], {})
    assert result["ok"] is True, result.get("message")
    assert result["stats"]["main_rows"] > 0
    assert Path(result["output_path"]).is_file()
