# -*- coding: utf-8 -*-
"""顶层启动器入口（PyInstaller ``launcher.spec`` 的 scripts 入口点）。

真正的逻辑在 :mod:`gui_main`（HTTP 面板）与 :mod:`gui_api`（API / worker 转发）。
本文件只做一层稳定转发：既让 spec 的入口名保持 ``launcher.py`` 不变，
也让旧文档、旧脚本里对 ``portable/launcher.py`` 的引用继续有效。

行为摘要：
* 双击（无参数）→ 直接打开图形面板，无黑框、无一次性选文件框。
* 拖文件到 exe 图标 → 打开面板并自动填入该文件。
* ``--cli FILE`` → 兼容旧的无界面命令行通道。
* ``--version`` → 打印版本。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 便携 runtime 的 python312._pth 不含脚本目录，源码调试时补上以便 import gui_main。
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from gui_main import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
