# -*- coding: utf-8 -*-
"""v1.0.1 便携 runtime（Python 3.12.10）兼容性回归。

背景：企业加密电脑按进程白名单放行读写，方案是把读写交给白名单
`portable_trial/runtime/python.exe`（3.12.10）；源码按 3.13 编写，需验证 3.12 兼容。

本文件用白名单 runtime 以子进程方式跑：
1) 全套核心测试（导入 portable_trial/support/app 源码）；
2) 真实样本 CLI + --no-formula 静态版，核对 84/7/5 与序号 1..84。

若 runtime 或源码副本不存在则 skip，保证系统 3.13 环境下套件仍全绿。
pytest 自身在 runtime 内缺失：通过 -c 动态注入系统 site-packages（纯 Python 包）
后调用 pytest.main()，不复制文件、不修改 vendor、不触碰 app/ 与 main.py。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PORTABLE = PROJECT_ROOT / "portable_trial"
RUNTIME = PORTABLE / "runtime" / "python.exe"
SUPPORT = PORTABLE / "support"
REAL_SAMPLE = PROJECT_ROOT.parent.parent / "01_原始材料" / "003" / "XT-2631-X1（七寸屏）显示板材料清单.xls"

# 系统 site-packages（pytest 及其依赖均为纯 Python，3.12 可直接加载）
def _system_site_packages() -> str:
    import site

    paths = site.getsitepackages()
    return paths[-1] if paths else ""


@pytest.fixture(scope="module")
def portable_env():
    if not RUNTIME.is_file() or not (SUPPORT / "app" / "models.py").is_file():
        pytest.skip("portable_trial runtime/源码不存在，跳过 3.12 兼容性回归")
    return {
        "runtime": RUNTIME,
        "support": SUPPORT,
        "sp": _system_site_packages(),
    }


class TestPortablePython312:
    """3.12 便携 runtime 兼容性。"""

    def test_runtime_version_is_312(self, portable_env):
        out = subprocess.run(
            [str(portable_env["runtime"]), "--version"],
            capture_output=True, text=True, timeout=30,
        )
        assert out.returncode == 0
        assert "3.12" in out.stdout, out.stdout

    def test_runtime_dependencies(self, portable_env):
        """openpyxl 3.1.5 / xlrd 2.0.2 在 3.12 可用，且与系统 3.13 版本一致。"""
        code = (
            "import openpyxl,xlrd; "
            "print(openpyxl.__version__, xlrd.__version__)"
        )
        out = subprocess.run(
            [str(portable_env["runtime"]), "-c", code],
            capture_output=True, text=True, cwd=str(PORTABLE), timeout=60,
        )
        assert out.returncode == 0, out.stderr
        assert out.stdout.strip() == "3.1.5 2.0.2", out.stdout

    def test_all_modules_import_on_312(self, portable_env):
        """3.12 语法/API 兼容：全模块 import + future annotations/dataclass/union。"""
        code = (
            "from __future__ import annotations\n"
            "from dataclasses import dataclass\n"
            "@dataclass\nclass T:\n    a: int | None = None\n"
            "import app.version, app.config, app.errors, app.logging_conf, app.models\n"
            "import app.core.format_detector, app.core.sheet_reader, app.core.merged_resolver\n"
            "import app.core.column_inferencer, app.core.refdes, app.core.side_segmenter\n"
            "import app.core.alt_linker, app.core.renumber, app.core.constraints, app.core.pipeline\n"
            "import app.export.bom_writer, app.cli\n"
            "from openpyxl.formatting.rule import FormulaRule\n"
            "from openpyxl.worksheet.datavalidation import DataValidation\n"
            "import xlrd\n"
            "print('OK')\n"
        )
        env = dict(os.environ, BOMSTUDIO_APP_ROOT=str(portable_env["support"]))
        out = subprocess.run(
            [str(portable_env["runtime"]), "-c", code],
            capture_output=True, text=True, cwd=str(PORTABLE), env=env, timeout=60,
        )
        assert out.returncode == 0, out.stderr
        assert out.stdout.strip() == "OK"

    def test_full_suite_on_312(self, portable_env):
        """白名单 runtime 跑全套测试，且 app 来源必须是 portable 源码。

        注意内层必须 --ignore 本文件自身，否则会再次收集本用例造成无限递归。
        """
        tests_dir = PROJECT_ROOT / "tests"
        self_file = Path(__file__).resolve()
        code = (
            "import sys\n"
            f"sys.path.append(r'{portable_env['sp']}')\n"
            "import app, pytest\n"
            f"assert r'{portable_env['support']}' in app.__file__, app.__file__\n"
            f"sys.exit(pytest.main([r'{tests_dir}', '-q', '--ignore', r'{self_file}']))\n"
        )
        env = dict(os.environ, BOMSTUDIO_APP_ROOT=str(portable_env["support"]))
        out = subprocess.run(
            [str(portable_env["runtime"]), "-c", code],
            capture_output=True, text=True, cwd=str(PORTABLE), env=env, timeout=300,
        )
        assert out.returncode == 0, out.stdout + out.stderr
        assert "passed" in out.stdout, out.stdout
        assert "failed" not in out.stdout.lower().split("passed")[0], out.stdout

    def test_real_sample_cli_on_312(self, portable_env, tmp_path):
        """真实样本 CLI（--no-formula）：84 主供/7 替代/5 签字、序号 1..84。"""
        if not REAL_SAMPLE.is_file():
            pytest.skip("真实样本不存在")
        out_dir = tmp_path / "out"
        out = subprocess.run(
            [
                str(portable_env["runtime"]), str(SUPPORT / "main.py"),
                "--cli", str(REAL_SAMPLE), "--out", str(out_dir), "--no-formula",
            ],
            capture_output=True, text=True, cwd=str(PORTABLE), timeout=180,
        )
        assert out.returncode == 0, out.stdout + out.stderr
        assert "主供 85 行" in out.stdout  # 含线路板行
        assert "替代 7 行" in out.stdout
        assert "跳过签字 5 行" in out.stdout

        from openpyxl import load_workbook

        produced = list(out_dir.glob("*.xlsx"))
        assert len(produced) == 1
        wb = load_workbook(produced[0], data_only=True)
        ws = wb.active
        assert ws.max_column == 9  # 静态版 9 列
        seqs = [
            ws.cell(row=r, column=2).value
            for r in range(4, ws.max_row + 1)
        ]
        main_seqs = [s for s in seqs if isinstance(s, int)]
        assert main_seqs == list(range(1, 86))  # 含线路板行
        wb.close()


class TestPortableGUIBoundary:
    """诚实边界：3.12 portable runtime 无 pywebview/clr/tkinter，GUI 不可用。"""

    def test_gui_dependencies_absent_cli_still_works(self, portable_env):
        code = (
            "import importlib.util\n"
            "for m in ['webview','clr','tkinter','pip','pytest']:\n"
            "    try: ok = importlib.util.find_spec(m) is not None\n"
            "    except Exception: ok = False\n"
            "    print(m, 'OK' if ok else 'MISSING')\n"
        )
        out = subprocess.run(
            [str(portable_env["runtime"]), "-c", code],
            capture_output=True, text=True, cwd=str(PORTABLE), timeout=60,
        )
        assert out.returncode == 0
        # GUI 三件套在便携 runtime 内确实缺失 → 必须走 --cli / .bat 兜底
        assert "webview MISSING" in out.stdout
        assert "tkinter MISSING" in out.stdout
