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
    # 统一 console=True：CLI 参数、进度与错误提示在控制台都可见，兼容性优先。
    # 注意：加密电脑上单文件 exe 读加密清单仍会得到密文（进程白名单问题），
    # 该场景必须使用双环境通用包的 runtime/python.exe 子进程；本产物仅作未加密备用。
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
