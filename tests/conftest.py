# -*- coding: utf-8 -*-
"""pytest 全局夹具：构造样本路径、临时输出目录、内存 RawSheet 构造器。

约束（ARCH §2 / 跨源原则）：
- tests/synthetic_BOM_cases.xls 为构造样本，只读，不得修改；
- 标准样本 01_原始材料/003/ 只读，任何测试都不得写入；
- 输出一律写到 tmp_path 隔离目录，保证测试幂等、不污染工作区。
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import pytest

# 保证从任意 cwd 运行 pytest 都能 import app 包。
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# 便携 runtime 兼容性验证（v1.0.1）：BOMSTUDIO_APP_ROOT 可把 app 来源切换到
# portable_trial/support，让白名单 python.exe 直接跑同一套测试、验证试验目录源码。
# 缺省为空 → 仍用主工程源码，系统 3.13 回归行为不变。
_app_root = os.environ.get("BOMSTUDIO_APP_ROOT", "").strip()
sys.path.insert(0, _app_root or str(PROJECT_ROOT))

from app.models import ColumnMap, RawSheet  # noqa: E402

TESTS_DIR = Path(__file__).resolve().parent
SYNTHETIC_XLS = TESTS_DIR / "synthetic_BOM_cases.xls"


@pytest.fixture(scope="session")
def project_root() -> Path:
    """工程根目录（bom_studio）。"""
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def synthetic_xls() -> Path:
    """构造样本路径（只读夹具）。"""
    assert SYNTHETIC_XLS.is_file(), f"缺少构造样本：{SYNTHETIC_XLS}"
    return SYNTHETIC_XLS


@pytest.fixture(scope="session")
def real_sample_xls():
    """真实标准样本路径（只读）。

    路径可通过环境变量 BOMSTUDIO_REAL_SAMPLE 覆盖；默认取工程上级的
    01_原始材料/003/XT-2631-X1（七寸屏）显示板材料清单.xls。
    文件不存在时返回 None，调用方测试用 pytest.skip 跳过，保证套件在
    任何环境都能运行（构造样本用例始终覆盖核心逻辑）。
    """
    default = PROJECT_ROOT.parent.parent / "01_原始材料" / "003" / "XT-2631-X1（七寸屏）显示板材料清单.xls"
    candidate = Path(os.environ.get("BOMSTUDIO_REAL_SAMPLE", str(default)))
    return candidate if candidate.is_file() else None


@pytest.fixture
def out_dir(tmp_path: Path) -> Path:
    """每次测试独立的输出目录，测试结束自动清理。"""
    target = tmp_path / "out"
    target.mkdir(parents=True, exist_ok=True)
    return target


@pytest.fixture
def copied_sample(synthetic_xls: Path, tmp_path: Path):
    """把构造样本复制到临时目录，返回可安全重命名的路径工厂。

    用于魔数识别测试：文件名前导空格、后缀写错等场景都在副本上进行，
    绝不触碰原样本。
    """

    def _copy(name: str) -> Path:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(synthetic_xls, target)
        return target

    return _copy


def make_raw(
    rows: Sequence[Sequence[Any]],
    *,
    title_rows: Optional[Sequence[int]] = None,
    signature_rows: Optional[Sequence[int]] = None,
    meta_rows: Optional[Sequence[int]] = None,
    merged_ranges: Optional[Sequence[Any]] = None,
    sheet_name: str = "TEST",
) -> RawSheet:
    """把二维文本矩阵矩形化后构造成 RawSheet。

    全部单元格转成字符串，模拟 SheetReader 的输出，方便核心层单测脱离文件 IO。
    """
    width = max((len(row) for row in rows), default=0)
    values = [
        [("" if cell is None else str(cell).strip()) for cell in row]
        + [""] * (width - len(row))
        for row in rows
    ]
    return RawSheet(
        values=values,
        merged_ranges=list(merged_ranges or []),
        title_rows=list(title_rows or []),
        signature_rows=list(signature_rows or []),
        meta_rows=list(meta_rows or []),
        sheet_name=sheet_name,
    )


def make_cmap(mapping: Dict[str, int], header_row: int = -1) -> ColumnMap:
    """按角色->列号构造 ColumnMap。"""
    return ColumnMap(index_by_role=dict(mapping), header_row=header_row)


@pytest.fixture
def raw_factory():
    """暴露 make_raw 为 fixture，测试函数可直接调用。"""
    return make_raw


@pytest.fixture
def cmap_factory():
    """暴露 make_cmap 为 fixture。"""
    return make_cmap
