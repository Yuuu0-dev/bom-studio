# -*- coding: utf-8 -*-
"""生成 v1.0.1 双环境通用交付 zip（GUI 面板版），并刷新 release_manifest.json。

打包时剔除白名单 runtime 中与本工具无关的第三方包（pywin32/requests/bs4 等），
体积更小；但**必须保留** ``runtime/python.exe``、``python312._pth``、
``support/vendor/``、顶层 ``BOMStudio.exe`` 与 ``web/`` 三件套，否则加密电脑
无法解密读文件、或双击打不开面板。
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTABLE = ROOT / "portable"

def _version() -> str:
    import re
    src = (ROOT / "app" / "version.py").read_text(encoding="utf-8")
    m = re.search(r'^VERSION\s*:\s*str\s*=\s*"([^"]+)"', src, re.MULTILINE)
    return m.group(1) if m else "1.0.1"

VERSION = _version()
ZIP_PATH = ROOT.parent / f"BOMStudio_v{VERSION}_双环境通用版.zip"
MANIFEST_PATH = ROOT / "release_manifest.json"

# 这些目录来自 V41 运行时的供应商/COM 组件，本工具完全不用。
EXCLUDED_DIR_NAMES = {
    "win32", "pythonwin", "win32comext", "win32com", "pywin32_system32",
    "adodbapi", "isapi", "requests", "bs4", "certifi", "charset_normalizer",
    "urllib3", "idna", "soupsieve", "__pycache__", "logs", "out",
    "uploads",  # 拖入文件的落盘目录，绝不能打进交付包
    "launcher_dist", "launcher_build",
    "PySocks-1.7.1.dist-info", "pywin32-312.dist-info",
    "beautifulsoup4-4.15.0.dist-info", "certifi-2026.6.17.dist-info",
    "charset_normalizer-3.4.8.dist-info", "idna-3.18.dist-info",
    "requests-2.34.2.dist-info", "soupsieve-2.9.1.dist-info",
    "urllib3-2.7.0.dist-info",
}
EXCLUDED_FILE_NAMES = {
    "PyWin32.chm", "python.cat", "pywin32.pth", "pywin32.version.txt",
    "pythoncom.py", "socks.py", "ada92cb5d92a588d1b93__mypyc.cp312-win_amd64.pyd",
    "_probe_gui.py",
    "_baked_version.py",  # launcher.spec 生成的构建产物，版本已烘焙进 exe
}


def should_keep(path: Path) -> bool:
    """判断某个文件/目录是否进入交付包。"""
    parts = path.relative_to(PORTABLE).parts
    if any(part in EXCLUDED_DIR_NAMES for part in parts[:-1]):
        return False
    if path.is_dir() and path.name in EXCLUDED_DIR_NAMES:
        return False
    if path.is_file() and (path.name in EXCLUDED_FILE_NAMES or path.suffix in (".pyc", ".pyo")):
        return False
    return True


def read_version() -> str:
    """从单一真相源读取版本号（不 import app，避免依赖第三方）。"""
    import re

    source = (ROOT / "app" / "version.py").read_text(encoding="utf-8")
    match = re.search(r'^VERSION\s*:\s*str\s*=\s*"([^"]+)"', source, re.MULTILINE)
    return match.group(1) if match else "1.0.1"


def build_zip() -> Path:
    """生成交付 zip。"""
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(PORTABLE.rglob("*")):
            if not should_keep(path) or path.is_dir():
                continue
            archive.write(path, path.relative_to(PORTABLE).as_posix())
        for name in ("README.md", "CHANGELOG.md"):
            archive.write(ROOT / name, name)
        backup = ROOT / "dist" / "BOMStudio_v1.0.1_win64.exe"
        if backup.is_file():
            archive.write(backup, "optional/BOMStudio_v1.0.1_win64.exe")
        archive.writestr(
            "optional/说明.txt",
            "单文件 exe 仅作为未加密设备备用。企业加密电脑请用包根目录的 "
            "BOMStudio.exe（GUI 面板）/ 拖入整理.bat。\n",
        )
    return ZIP_PATH


def write_manifest(zip_path: Path, version: str) -> None:
    """记录 sha256 / 体积 / 构建时间，供 Release 与飞书回溯。"""
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    manifest = {
        "version": version,
        "file": zip_path.name,
        "sha256": digest,
        "size_bytes": zip_path.stat().st_size,
        "build_time_iso": datetime.now().isoformat(timespec="seconds"),
        "python_runtime": "3.12.10 (whitelisted runtime/python.exe)",
        "commit": "",
        "notes": (
            "v1.1.0 双环境通用版：8 列标准输出（无面别/用量整数/替代料 A·B·D·E 合并）、"
            "HTML 伪 xls 现存量识别、4 级物料匹配链、GUI 三大数据源入口与拖拽导入；"
            "双击 BOMStudio.exe 出浏览器 app 面板，表格 I/O 全在白名单 runtime/python.exe 子进程"
        ),
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> int:
    """入口。"""
    version = read_version()
    zip_path = build_zip()
    write_manifest(zip_path, version)
    print(f"版本：{version}")
    print(f"产物：{zip_path}")
    print(f"体积：{zip_path.stat().st_size / 1024 / 1024:.2f} MiB")
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        print(f"条目数：{len(names)}")
        for required in (
            "BOMStudio.exe",
            "gui_api.py",
            "gui_main.py",
            "launcher.py",
            "launcher.spec",
            "web/index.html",
            "web/style.css",
            "web/app.js",
            "runtime/python.exe",
            "runtime/python312._pth",
            "support/worker.py",
            "support/app/core/html_xls_reader.py",
            "support/app/core/material_matcher.py",
            "support/vendor/xlrd/__init__.py",
            "拖入整理.bat",
            "README.md",
            "CHANGELOG.md",
        ):
            print(f"  {'OK' if required in names else 'MISSING'}  {required}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
