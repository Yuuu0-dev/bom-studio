# -*- coding: utf-8 -*-
"""版本号单一真相源。

CLI ``--version``、WebView「关于」、打包产物命名、manifest 都读取本文件，
避免多处硬编码导致版本漂移（ARCH §8.4 / R13）。
"""

VERSION: str = "1.4.2"
__version__: str = VERSION
BUILD_DATE: str = "2026-12-08"
GIT_TAG: str = f"v{VERSION}"
RELEASE_EXE: str = f"BOMStudio_v{VERSION}_win64.exe"
APP_TITLE: str = f"BOM 清单整理工具  v{VERSION}"


def version_text() -> str:
    """返回给用户展示的完整版本串。"""
    return f"BOM Studio {VERSION} (build {BUILD_DATE}, tag {GIT_TAG})"
