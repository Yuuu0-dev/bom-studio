# -*- coding: utf-8 -*-
"""BOM Studio 启动器的 HTTP API 层（方案 A：本地 HTTP + 系统浏览器 app 窗口）。

硬约束
------
本模块所在的 ``BOMStudio.exe`` 进程**绝不 open/read 任何 xls/xlsx**。
所有表格读写都通过 :func:`run_worker` 转发给白名单
``runtime/python.exe support/worker.py`` 子进程。本模块只处理：

* 路径字符串（``Path.resolve()`` 与 ``os.path.isfile()`` 只做 stat，不读内容）
* Win32 原生「选择文件」对话框
* 子进程 stdout 最后一行 JSON

为什么不用 pywebview：企业加密电脑可能缺少 Edge WebView2 Runtime，而 Windows
必带系统浏览器；``--app=`` 提供无地址栏的独立窗口，视觉上等同原生工具面板，
且启动器可保持纯标准库、PyInstaller 打包零第三方依赖。

错误文案刻意区分三类，避免用户再次看到含糊的「文件不存在」：
未选择文件 / 文件不存在 / 缺少 runtime 组件。任一次失败都不会结束 HTTP 服务，
窗口保持打开可直接重试。
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any, Dict, List, Optional

LAUNCHER_TITLE: str = "BOM 清单整理工具"
DIALOG_FILTER: str = "Excel 文件\0*.xls;*.xlsx\0所有文件\0*.*\0"
OFN_FILEMUSTEXIST: int = 0x00001000
OFN_EXPLORER: int = 0x00080000
OFN_NOCHANGEDIR: int = 0x00000008
MB_ICONINFORMATION: int = 0x00000040
MB_ICONERROR: int = 0x00000010

_VERSION_PATTERN = re.compile(r'^VERSION\s*:\s*str\s*=\s*"([^"]+)"', re.MULTILINE)


def package_root() -> Path:
    """返回交付包根目录（exe 所在目录）。

    PyInstaller onefile 下 ``sys.executable`` 是最终 exe 路径；``sys._MEIPASS``
    是临时解包目录，runtime/support 并不在其中，所以不能拿它当包根。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def read_version(root: Path) -> str:
    """从 ``support/app/version.py`` 纯文本读取版本号，绝不 import app.*。

    启动器保持极小体积、零第三方依赖，也不把 openpyxl/xlrd 带进 exe。
    """
    try:
        source = (root / "support" / "app" / "version.py").read_text(encoding="utf-8")
        match = _VERSION_PATTERN.search(source)
        if match:
            return match.group(1)
    except OSError:
        pass
    return "1.0.1"


def runtime_python(root: Path) -> Path:
    """白名单 python.exe 路径（唯一被允许读取加密清单的进程）。"""
    return root / "runtime" / "python.exe"


def worker_script(root: Path) -> Path:
    """子进程工作器路径。"""
    return root / "support" / "worker.py"


def default_output_dir(root: Path) -> str:
    """默认输出到桌面；桌面不可用时退回包内 out 目录。"""
    desktop = Path.home() / "Desktop"
    return str(desktop if desktop.is_dir() else root / "out")


def no_window_flags() -> int:
    """隐藏子进程控制台窗口。

    启动器是 ``console=False`` 的 GUI 子系统程序，但 ``runtime/python.exe`` 是
    console 程序；不加 ``CREATE_NO_WINDOW`` 时每次点「开始整理」都会闪一个黑框，
    这正是用户第三次反馈里最刺眼的体验缺陷。
    """
    if sys.platform != "win32":
        return 0
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))


class _OpenFileNameW(ctypes.Structure):
    """Win32 OPENFILENAMEW 结构，用于原生「选择文件」对话框。"""

    _fields_ = [
        ("lStructSize", wintypes.DWORD),
        ("hwndOwner", wintypes.HWND),
        ("hInstance", wintypes.HINSTANCE),
        ("lpstrFilter", wintypes.LPCWSTR),
        ("lpstrCustomFilter", wintypes.LPWSTR),
        ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD),
        ("lpstrFile", wintypes.LPWSTR),
        ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", wintypes.LPWSTR),
        ("nMaxFileTitle", wintypes.DWORD),
        ("lpstrInitialDir", wintypes.LPCWSTR),
        ("lpstrTitle", wintypes.LPCWSTR),
        ("Flags", wintypes.DWORD),
        ("nFileOffset", wintypes.WORD),
        ("nFileExtension", wintypes.WORD),
        ("lpstrDefExt", wintypes.LPCWSTR),
        ("lCustData", wintypes.LPARAM),
        ("lpfnHook", ctypes.c_void_p),
        ("lpTemplateName", wintypes.LPCWSTR),
        ("pvReserved", ctypes.c_void_p),
        ("dwReserved", wintypes.DWORD),
        ("FlagsEx", wintypes.DWORD),
    ]


def native_pick_file() -> str:
    """弹出系统原生选文件对话框；取消或不可用时返回空串。

    空串由上层转成「未选择文件」文案，且**不会**关闭窗口、不会结束进程。
    """
    if sys.platform != "win32":
        return ""
    try:
        dialog = _OpenFileNameW()
        buffer = ctypes.create_unicode_buffer(4096)
        # create_unicode_buffer 保留嵌入的 \0，过滤串才能被 Win32 正确解析。
        filter_buffer = ctypes.create_unicode_buffer(DIALOG_FILTER)
        dialog.lStructSize = ctypes.sizeof(_OpenFileNameW)
        dialog.hwndOwner = None
        dialog.hInstance = None
        dialog.lpstrFilter = ctypes.cast(filter_buffer, wintypes.LPCWSTR)
        dialog.lpstrCustomFilter = None
        dialog.nMaxCustFilter = 0
        dialog.nFilterIndex = 1
        dialog.lpstrFile = ctypes.cast(buffer, wintypes.LPWSTR)
        dialog.nMaxFile = 4096
        dialog.lpstrFileTitle = None
        dialog.nMaxFileTitle = 0
        dialog.lpstrInitialDir = None
        dialog.lpstrTitle = "选择 BOM 文件（xls / xlsx）"
        dialog.Flags = OFN_FILEMUSTEXIST | OFN_EXPLORER | OFN_NOCHANGEDIR
        dialog.nFileOffset = 0
        dialog.nFileExtension = 0
        dialog.lpstrDefExt = None
        dialog.lCustData = 0
        dialog.lpfnHook = None
        dialog.lpTemplateName = None
        dialog.pvReserved = None
        dialog.dwReserved = 0
        dialog.FlagsEx = 0
        selected = ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(dialog))
        return buffer.value if selected else ""
    except Exception:  # noqa: BLE001 - 对话框不可用时前端降级为拖入/手动输入
        return ""


def validate_source(path: str) -> Optional[Dict[str, Any]]:
    """校验待整理路径；返回错误 dict 或 None。

    只做字符串清理与 stat，不打开文件。三类失败在这里就被区分清楚：
    「未选择文件」「文件不存在」「（下方）缺少运行组件」。
    """
    cleaned = str(path or "").strip().strip('"')
    if not cleaned:
        return {
            "ok": False,
            "code": "E0001_NO_FILE",
            "message": "未选择文件：请点击「选择文件」，或把 .xls / .xlsx 拖入窗口后重试。",
            "output_path": "",
        }
    if not os.path.isfile(cleaned):
        return {
            "ok": False,
            "code": "E0001_FILE_NOT_FOUND",
            "message": f"文件不存在：{cleaned}\n请重新选择文件后再点「开始整理」。",
            "output_path": "",
        }
    return None


def run_worker(
    root: Path,
    file_path: str,
    output_dir: str,
    options: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """把路径与选项透传给白名单 python.exe 子进程并解析 JSON 结果。

    本函数**不读取表格内容**；``resolve()`` 只是把相对路径转成绝对路径，
    因为子进程 cwd 被固定为包根目录。
    """
    python_exe = runtime_python(root)
    worker = worker_script(root)
    if not python_exe.is_file():
        return {
            "ok": False,
            "code": "E0003_COMPONENT_MISSING",
            "message": (
                "缺少运行组件：runtime/python.exe 不存在。\n"
                "请完整解压交付包（不要只搬走 BOMStudio.exe），保持 runtime/ 与 support/ 目录结构。"
            ),
            "output_path": "",
        }
    if not worker.is_file():
        return {
            "ok": False,
            "code": "E0003_COMPONENT_MISSING",
            "message": (
                "缺少运行组件：support/worker.py 不存在。\n"
                "请完整解压交付包，保持 support/ 目录结构。"
            ),
            "output_path": "",
        }

    safe_options: Dict[str, Any] = dict(options) if isinstance(options, dict) else {}
    absolute_file = str(Path(file_path).resolve())
    absolute_out = str(Path(output_dir).resolve()) if output_dir else default_output_dir(root)
    command: List[str] = [
        str(python_exe),
        str(worker),
        "--file",
        absolute_file,
        "--out",
        absolute_out,
    ]
    if safe_options:
        # worker.py 用 ProcessOptions.from_dict() 消费这 7 个开关，保证面板选项真实生效。
        command.extend(["--options", json.dumps(safe_options, ensure_ascii=False, separators=(",", ":"))])

    try:
        completed = subprocess.run(
            command,
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
            creationflags=no_window_flags(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "ok": False,
            "code": "E0003_WORKER_START_FAILED",
            "message": f"启动整理进程失败：{exc}\n请确认 runtime/python.exe 可运行后重试。",
            "output_path": "",
        }

    # 稳健解析：worker 可能把日志写到 stdout，JSON 不一定恰好是最后一行、
    # 也不一定严格以 } 收尾（例如被截断）。逐行宽松匹配最后一个合法 JSON 对象。
    stdout_lines = (completed.stdout or "").splitlines()
    found: Optional[Dict[str, Any]] = None
    for line in reversed(stdout_lines):
        candidate = line.strip()
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start >= 0 and end > start:
            try:
                payload = json.loads(candidate[start:end + 1])
                if isinstance(payload, dict) and "ok" in payload:
                    found = payload
                    break
            except json.JSONDecodeError:
                continue
    if found is not None:
        return found
    # 没有 JSON：把 stdout/stderr 的真实末尾带出来，避免只显示"未返回有效结果"。
    detail = [ln.strip() for ln in
              ((completed.stdout or "") + "\n" + (completed.stderr or "")).splitlines()
              if ln.strip()]
    tail = detail[-1] if detail else f"退出码 {completed.returncode}"
    return {
        "ok": False,
        "code": "E0003_WORKER_NO_RESULT",
        "message": f"整理进程未返回有效结果：{tail}。若拖入的是原理图/网表/PDF/PCB 等辅助文件，"
                   f"请拖到「辅助设计文件」区；主整理区仅接受 .xls / .xlsx 材料清单。",
        "output_path": "",
    }


class GuiApi:
    """暴露给前端 ``fetch('/api/<name>')`` 的方法集合。

    方法名与上一条规格一致。字符串返回值（``pick_file`` / ``version``）由
    HTTP 层统一包成 ``{"ok": true, "value": "..."}``，前端 ``call()`` 再解包，
    因此原有 app.js 的调用约定（版本号、选择文件都是字符串）保持不变。
    """

    def __init__(
        self,
        root: Path,
        initial_file: str = "",
        output_dir: str = "",
        default_formula: bool = True,
    ) -> None:
        self.root = root
        self.version_number: str = read_version(root)
        self.initial_file: str = str(initial_file or "").strip().strip('"')
        self.output_dir: str = str(output_dir or "").strip()
        self.default_formula: bool = bool(default_formula)
        self.current_path: str = self.initial_file
        self.last_output_path: str = ""
        self.last_result: Optional[Dict[str, Any]] = None

    # ---------- 文件 ----------
    def pick_file(self) -> str:
        """打开原生选文件对话框；取消返回空串（窗口保持打开）。"""
        selected = native_pick_file()
        if selected:
            self.current_path = selected
        return selected

    def handle_drop(self, file_path: str) -> Dict[str, Any]:
        """HTML5 拖拽回调；路径无效时返回明确中文文案。"""
        error = validate_source(file_path)
        if error is not None:
            return error
        path = str(file_path).strip().strip('"')
        self.current_path = path
        return {"ok": True, "path": path, "message": f"已载入：{Path(path).name}"}

    def initial(self) -> Dict[str, Any]:
        """返回启动参数（拖文件到 exe 图标时自动填入面板）。"""
        return {
            "ok": True,
            "path": self.initial_file,
            "options": {"formula_enhanced": self.default_formula},
            "version": self.version_number,
        }

    # ---------- 处理 ----------
    def process(
        self,
        path: str = "",
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """执行整理：转发给白名单 worker，回传统计 / 警告 / 预览 / 输出路径。"""
        target = str(path or self.current_path or "").strip().strip('"')
        error = validate_source(target)
        if error is not None:
            return error
        self.current_path = target

        effective: Dict[str, Any] = {}
        if isinstance(options, dict):
            effective = dict(options)
        result = run_worker(self.root, target, self.output_dir, effective)
        if result.get("ok"):
            self.last_result = result
            self.last_output_path = str(result.get("output_path", "") or "")
        return result

    def export_last(self) -> Dict[str, Any]:
        """返回最近一次整理的输出文件路径（整理与导出在 worker 内一次完成）。"""
        if not self.last_output_path:
            return {
                "ok": False,
                "message": "还没有整理结果，请先点击「开始整理」。",
                "path": "",
            }
        return {
            "ok": True,
            "path": self.last_output_path,
            "message": f"输出文件：{self.last_output_path}",
        }

    def open_output(self, path: str = "") -> Dict[str, Any]:
        """用系统默认程序打开已导出的 xlsx。"""
        target = str(path or self.last_output_path or "").strip().strip('"')
        if not target:
            return {
                "ok": False,
                "message": "还没有可打开的输出文件，请先点击「开始整理」。",
            }
        if not os.path.isfile(target):
            return {"ok": False, "message": f"输出文件不存在：{target}"}
        try:
            if sys.platform == "win32" and hasattr(os, "startfile"):
                os.startfile(target)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", target], creationflags=no_window_flags())
            else:
                subprocess.Popen(["xdg-open", target], creationflags=no_window_flags())
        except OSError as exc:
            return {"ok": False, "message": f"无法打开输出文件：{exc}\n可手动复制上方路径打开。"}
        return {"ok": True, "message": f"已打开：{target}", "path": target}

    # ---------- 元信息 ----------
    def version(self) -> str:
        """返回版本串（前端直接显示在右上角）。"""
        return f"BOM Studio v{self.version_number} · 双环境通用版"
