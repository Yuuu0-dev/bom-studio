# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 单文件配置：一份 exe 同时支持 GUI 与 --cli 通道。"""

import os
import sys

SPEC_DIR = os.path.dirname(os.path.abspath(SPEC))
sys.path.insert(0, SPEC_DIR)
from app.version import VERSION  # noqa: E402 - spec 中需先设置路径

VERSION_TAG = f"v{VERSION}_win64"

analysis = Analysis(
    [os.path.join(SPEC_DIR, "main.py")],
    pathex=[SPEC_DIR],
    binaries=[],
    datas=[
        (os.path.join(SPEC_DIR, "app", "ui", "web"), os.path.join("app", "ui", "web")),
    ],
    hiddenimports=[
        "clr",
        "Python.Runtime",
        "pythonnet",
        "openpyxl",
        "openpyxl.worksheet.datavalidation",
        "openpyxl.formatting.rule",
        "xlrd",
        "xlwt",
        "webview",
        "webview.platforms.winforms",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "_pytest", "tkinter", "matplotlib", "numpy"],
    noarchive=False,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name=f"BOMStudio_{VERSION_TAG}",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    # Windows GUI 子系统 exe（console=False）会从 sys.argv 丢失/错位 --cli 参数，
    # 导致传入的文件被忽略。交付以"exe 的 CLI 通道确实可用"为最高优先级，
    # 故统一用 console=True：GUI 照常启动，只是多一个控制台窗口。
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
