# -*- mode: python ; coding: utf-8 -*-
"""顶层启动器打包配置：``console=False`` 的图形面板版，零第三方依赖。

方案 A：启动器用标准库 ``http.server`` 起本地服务，再用系统浏览器的
``--app=`` 模式打开无地址栏的独立窗口。web 三件套放在 ``portable/web/``，
打包进 exe 的 ``web/`` 目录（运行时位于 ``sys._MEIPASS/web``）。

为什么要内嵌 web 而不是引用根 ``app/ui/web/``：交付包是独立解压目录，
不能依赖源码树；且根三件套是 pywebview 版（js_api 桥），这里是 fetch 版，
两者互不干扰，源码 GUI 与 QA 回归均不受影响。

表格库一律不打包：所有 xls/xlsx I/O 都在白名单
``runtime/python.exe support/worker.py`` 子进程，启动器绝不读表格。
"""

import os
import pathlib
import re

SPEC_DIR = os.path.dirname(os.path.abspath(SPEC))
WEB_DIR = os.path.join(SPEC_DIR, "web")

# ---------------------------------------------------------------------------
# 烘焙版本号：frozen 的 BOMStudio.exe 在企业加密电脑上读不到磁盘上的
# support/app/version.py（非白名单进程拿到的是密文），所以版本号必须在打包时
# 写进 exe 内部模块 _baked_version，运行时不再碰用户磁盘。
# ---------------------------------------------------------------------------
_version_source = pathlib.Path(SPEC_DIR, "support", "app", "version.py").read_text(encoding="utf-8")
_version_match = re.search(r'VERSION\s*:\s*str\s*=\s*"([^"]+)"', _version_source)
if _version_match is None:
    raise SystemExit("launcher.spec: 无法从 support/app/version.py 解析 VERSION")
_version_text = _version_match.group(1)
pathlib.Path(SPEC_DIR, "_baked_version.py").write_text(
    "# -*- coding: utf-8 -*-\n"
    '"""由 launcher.spec 自动生成，请勿手改；版本唯一真相源仍是 support/app/version.py。"""\n'
    f'VERSION = "{_version_text}"\n',
    encoding="utf-8",
)
print(f"[launcher.spec] 烘焙版本号 {_version_text}")

analysis = Analysis(
    [os.path.join(SPEC_DIR, "launcher.py")],
    pathex=[SPEC_DIR],
    binaries=[],
    datas=[
        (os.path.join(WEB_DIR, "index.html"), "web"),
        (os.path.join(WEB_DIR, "style.css"), "web"),
        (os.path.join(WEB_DIR, "app.js"), "web"),
    ],
    hiddenimports=["_baked_version"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "openpyxl", "xlrd", "xlwt", "et_xmlfile",
        "webview", "pythonnet", "clr",
        "pytest", "_pytest", "tkinter", "matplotlib", "numpy", "PyInstaller",
    ],
    noarchive=False,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="BOMStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
