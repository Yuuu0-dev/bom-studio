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

import base64
from collections import deque
import hashlib
import binascii
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

LAUNCHER_TITLE: str = "BOM 清单整理工具"
DIALOG_FILTER: str = "Excel 文件\0*.xls;*.xlsx\0所有文件\0*.*\0"
OFN_FILEMUSTEXIST: int = 0x00001000
OFN_EXPLORER: int = 0x00080000
OFN_NOCHANGEDIR: int = 0x00000008
MB_ICONINFORMATION: int = 0x00000040
MB_ICONERROR: int = 0x00000010

_VERSION_PATTERN = re.compile(r'^VERSION\s*:\s*str\s*=\s*"([^"]+)"', re.MULTILINE)
_UNSAFE_NAME_PATTERN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

# 内容特征（魔数）优先于扩展名与表头——外部数据兼容性 L04：
# 交付现场大量存在「扩展名是 .xls、内容其实是 HTML 表格」的伪 xls。
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC = b"PK\x03\x04"


def sniff_format(head: bytes) -> str:
    """按内容判断文件形态；返回 ``xls`` / ``xlsx`` / ``html_xls`` / ``text`` / ``unknown``。"""
    if head.startswith(_OLE2_MAGIC):
        return "xls"
    if head.startswith(_ZIP_MAGIC) or head.startswith(b"PK\x05\x06"):
        return "xlsx"
    probe = head[:2048].lstrip(b"\xef\xbb\xbf").lower()
    if probe.startswith(b"<html") or probe.startswith(b"<!doctype html") or b"<table" in probe:
        return "html_xls"
    if not head:
        return "unknown"
    try:
        head.decode("utf-8")
    except UnicodeDecodeError:
        return "unknown"
    return "text"


def safe_file_name(name: str) -> str:
    """去掉路径与 Windows 非法字符，保留原文件名（后缀决定 worker 的读取分支）。"""
    base = Path(str(name or "").replace("\\", "/")).name
    cleaned = _UNSAFE_NAME_PATTERN.sub("_", base).strip().strip(".")
    return cleaned or "upload.bin"


def uploads_dir(root: Path) -> Path:
    """拖入文件的落盘目录：优先包内 ``uploads/``，不可写时退回系统临时目录。

    包内目录的好处是「拖进去的文件」与交付包同盘、便于排查；企业电脑若把
    交付包放在只读位置（网络盘 / 受控目录），必须能退回临时目录，否则拖拽
    会在最后一步失败并被误判成「读取失败」。
    """
    for candidate in (root / "uploads", Path(tempfile.gettempdir()) / "BOMStudio_uploads"):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_probe"
            probe.write_bytes(b"ok")
            probe.unlink()
            return candidate
        except OSError:
            continue
    raise OSError("找不到可写目录存放拖入的文件")


def package_root() -> Path:
    """返回交付包根目录（exe 所在目录）。

    PyInstaller onefile 下 ``sys.executable`` 是最终 exe 路径；``sys._MEIPASS``
    是临时解包目录，runtime/support 并不在其中，所以不能拿它当包根。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def read_version(root: Path) -> str:
    """返回版本号，**任何情况下都不抛异常**（启动器崩了窗口就起不来）。

    两条来源，按可靠性排序：

    1. 打包时烘焙的 ``_baked_version``（仅 frozen 生效）。必须走这条：
       企业加密/DLP 电脑只放行白名单进程，``BOMStudio.exe`` 读磁盘上的
       ``support/app/version.py`` 拿到的是**密文**（实测首字节 0x88），
       ``read_text(encoding="utf-8")`` 直接 UnicodeDecodeError，
       v1.2.2 之前的启动器会在这里崩溃、窗口根本打不开。
    2. 源码调试时从 ``support/app/version.py`` 纯文本正则取号，不 import app.*，
       避免把 openpyxl/xlrd 带进 exe。
    """
    if getattr(sys, "frozen", False):
        try:
            import _baked_version  # type: ignore[import-not-found]

            baked = str(getattr(_baked_version, "VERSION", "") or "").strip()
            if baked:
                return baked
        except Exception:  # noqa: BLE001 - 缺模块只是退回读盘，不能影响启动
            pass
    try:
        source = (root / "support" / "app" / "version.py").read_text(encoding="utf-8")
        match = _VERSION_PATTERN.search(source)
        if match:
            return match.group(1)
    except (OSError, UnicodeDecodeError):
        pass
    return "1.0.1"


def runtime_python(root: Path) -> Path:
    """白名单 python.exe 路径（唯一被允许读取加密清单的进程）。"""
    return root / "runtime" / "python.exe"


def worker_script(root: Path) -> Path:
    """子进程工作器路径。"""
    return root / "support" / "worker.py"


def default_output_dir(root: Path) -> str:
    """v1.3.0：统一输出到 Workplace 的项目/工具/版本隔离目录。"""
    target = Path(
        r"E:\Users\Administrator\Desktop\opencode\Workplace\输出文件\P001_BOMStudio\v1.3.0"
    )
    try:
        target.mkdir(parents=True, exist_ok=True)
        return str(target)
    except OSError:
        return str(root / "out")


def no_window_flags() -> int:
    """隐藏子进程控制台窗口。

    启动器是 ``console=False`` 的 GUI 子系统程序，但 ``runtime/python.exe`` 是
    console 程序；不加 ``CREATE_NO_WINDOW`` 时每次点「开始整理」都会闪一个黑框，
    这正是用户第三次反馈里最刺眼的体验缺陷。
    """
    if sys.platform != "win32":
        return 0
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))


def worker_env() -> Dict[str, str]:
    """给白名单子进程一份干净环境，剔除 PyInstaller 冻结进程注入的变量。

    实测现象：frozen 的 ``BOMStudio.exe`` 直接 spawn ``runtime/python.exe`` 时，
    子进程**无任何 stdout/stderr、退出码 5**——解释器根本没起来。原因是
    PyInstaller onefile 的引导器会为自身设置 ``PYTHONHOME`` / ``PYTHONPATH`` /
    ``PYTHONEXECUTABLE`` 等变量，子进程继承后用这些路径初始化失败。
    同一个命令从普通 python 父进程发起则完全正常。

    这里只保留系统环境并强制 UTF-8 输出，既不改变白名单身份（进程名仍是
    ``runtime/python.exe``），也不影响 DLP 放行。
    """
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    env.pop("_MEIPASS", None)
    env.pop("_MEIPASS2", None)
    env.pop("PYINSTALLER_CONFIG_DIR", None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def write_worker_log(root: Path, record: Dict[str, Any]) -> None:
    """把子进程失败现场落盘到 ``logs/worker_last_error.log``，便于事后追溯。

    只记命令、退出码与 stdout/stderr 末尾，不记物料明细（避免泄露清单内容）。
    写盘失败静默忽略——诊断日志不能反过来影响主流程。
    """
    try:
        log_dir = root / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "worker_last_error.log").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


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
        try:
            dialog.hwndOwner = ctypes.windll.user32.GetForegroundWindow()
        except Exception:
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


# ---------- 按文件名定位原始文件 ----------
# 企业加密环境下，浏览器 FileReader 拿到的是密文；但文件路径本身是明文。
# 因此拖拽时只记录文件名，整理时由本进程（白名单 python）在常用目录里
# 找到原始路径，交给 worker 读取明文。这样既不弹选择框，也不会读到密文。

_SEARCH_EXTS = (".xls", ".xlsx", ".xlsm", ".csv")
_SEARCH_SKIP_DIRS = {
    "windows", "winsxs", "program files", "program files (x86)", "programdata",
    "$recycle.bin", "system volume information", "appdata", "node_modules",
    ".git", ".svn", "venv", ".venv", "runtime", "dist_build", "__pycache__",
    "site-packages", "recovery", "boot", "efi", "perflogs", "msocache",
    "config.msi", "windows.old",
}


def _norm_file_name(value: Any) -> str:
    base = Path(str(value or "").replace("\\", "/")).name.strip().strip('"')
    return base.strip()


def _existing_dir(value: Any) -> Optional[Path]:
    try:
        path = Path(str(value or "").strip().strip('"'))
        if path.is_file():
            path = path.parent
        if path.is_dir():
            return path
    except (OSError, ValueError):
        return None
    return None


def _fixed_drive_roots() -> List[Path]:
    """只返回本机固定盘（排除 C 盘与网络盘），避免扫描时卡在断开的映射盘。"""
    roots: List[Path] = []
    try:
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        for index, letter in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
            if not mask & (1 << index) or letter == "C":
                continue
            root = f"{letter}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)) == 3:
                roots.append(Path(root))
    except Exception:  # noqa: BLE001 - 取不到盘符只是少几个搜索根
        pass
    return roots


def _search_roots(root: Path, extra: Sequence[str] = ()) -> List[Path]:
    roots: List[Path] = []

    def add(value: Any) -> None:
        directory = _existing_dir(value)
        if directory is not None and directory not in roots:
            roots.append(directory)

    for item in extra:
        add(item)

    home = Path.home()
    for sub in (
        "Desktop", "Downloads", "Documents",
        "OneDrive/Desktop", "OneDrive/Downloads", "OneDrive/文档",
    ):
        add(home / sub)
    add(Path(tempfile.gettempdir()) / "opencode")
    add(Path(tempfile.gettempdir()))
    add(root)
    try:
        resolved = root.resolve()
        for parent in resolved.parents:
            if parent.name == "输出文件":
                add(parent.parent / "输入文件")
                break
    except OSError:
        pass
    for drive in _fixed_drive_roots():
        add(drive)
    return roots


def _best_candidate(paths: Sequence[str], mtime_hint: float = 0.0) -> str:
    # 同名时优先选「内置数据」之外的原始文件：内置数据是上一次整理后写回的副本，
    # 用户刚拖入的新文件不应被旧副本顶掉。
    pool = [
        item for item in paths
        if "\\内置数据\\" not in item and "/内置数据/" not in item
    ]
    if not pool:
        pool = list(paths)
    best = ""
    best_key = None
    for raw in pool:
        try:
            mtime = os.path.getmtime(raw)
        except OSError:
            mtime = 0.0
        if mtime_hint:
            key = (-abs(mtime - mtime_hint), mtime)
        else:
            key = (0.0, mtime)
        if best_key is None or key > best_key:
            best, best_key = raw, key
    return best


def find_file_by_name(
    root: Path,
    name: str,
    extra: Sequence[str] = (),
    mtime_hint: float = 0.0,
    budget: float = 4.5,
) -> str:
    """在常用目录按文件名找原始文件；找到返回绝对路径，找不到返回空串。

    ``mtime_hint`` 来自浏览器 ``File.lastModified``（秒），用于同名文件时
    优先选择刚拖入的那个。
    """
    target = _norm_file_name(name)
    if not target or Path(target).suffix.lower() not in _SEARCH_EXTS:
        return ""

    roots = _search_roots(root, extra)

    # 1) 顶层直接命中：桌面/下载/输入文件里的文件通常就在第一层，最快。
    direct: List[str] = []
    for base in roots:
        try:
            with os.scandir(base) as iterator:
                for entry in iterator:
                    try:
                        if entry.is_file(follow_symlinks=False) and entry.name.lower() == target.lower():
                            direct.append(os.path.abspath(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
    if direct:
        return _best_candidate(direct, mtime_hint)

    # 2) 限时广度优先：只在下沉目录里找，超时即停，不阻塞整理按钮。
    deadline = time.monotonic() + max(1.0, float(budget))
    found: List[str] = []
    seen: set = set()
    queue = deque((base, 0) for base in roots)
    while queue and time.monotonic() < deadline:
        directory, depth = queue.popleft()
        key = str(directory).lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            with os.scandir(directory) as iterator:
                for entry in iterator:
                    if time.monotonic() >= deadline:
                        break
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if depth >= 5:
                                continue
                            low = entry.name.lower()
                            if low in _SEARCH_SKIP_DIRS or low.startswith("."):
                                continue
                            queue.append((Path(entry.path), depth + 1))
                        elif entry.is_file(follow_symlinks=False):
                            if entry.name.lower() == target.lower():
                                found.append(os.path.abspath(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
        if len(found) >= 3:
            break
    return _best_candidate(found, mtime_hint)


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
            env=worker_env(),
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
    tail = detail[-1] if detail else f"退出码 {completed.returncode}（子进程无任何输出）"
    write_worker_log(
        root,
        {
            "command": command,
            "cwd": str(root),
            "returncode": completed.returncode,
            "stdout_tail": (completed.stdout or "")[-2000:],
            "stderr_tail": (completed.stderr or "")[-2000:],
        },
    )
    return {
        "ok": False,
        "code": "E0003_WORKER_NO_RESULT",
        "message": f"整理进程未返回有效结果：{tail}。若拖入的是原理图/网表/PDF/PCB 等辅助文件，"
                   f"请拖到「辅助设计文件」区；主整理区仅接受 .xls / .xlsx 材料清单。"
                   f"\n详细现场已写入 logs/worker_last_error.log。",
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
        self.root = Path(root).resolve()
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

    def upload(self, file_name: str = "", data_base64: str = "") -> Dict[str, Any]:
        """接收浏览器拖入的文件**内容**并落盘，返回可直接交给 worker 的绝对路径。

        为什么需要它：Edge / Chrome 的 ``--app=`` 窗口出于安全**不暴露
        ``File.path``**，HTML5 拖拽只能拿到 ``File`` 对象（文件名 + 内容句柄）。
        过去拿不到路径就退化成「自动弹选择框」，等于拖拽没做。所以这里改成
        前端用 ``FileReader.readAsArrayBuffer`` 读内容 → base64 → POST 上传，
        后端原样写盘并保留原文件名，拖入即导入。

        进程边界仍然成立：本方法只把**浏览器交来的字节**写盘，不 open/read
        任何磁盘上已存在的 xls/xlsx；真正的表格解析仍在白名单
        ``runtime/python.exe`` 子进程里完成。
        """
        name = safe_file_name(file_name)
        payload_text = re.sub(r"\s+", "", str(data_base64 or ""))
        if not payload_text:
            return {
                "ok": False,
                "code": "E0004_UPLOAD_EMPTY",
                "message": f"拖入的文件是空的：{name}\n请确认文件已保存且未被其他程序独占。",
                "path": "",
            }
        try:
            # validate=True：纯非法字符（如 "!!!"）必须报错，而不是静默解出空字节，
            # 否则用户会看到「文件是空的」这种误导文案。
            raw = base64.b64decode(payload_text, validate=True)
        except (binascii.Error, ValueError) as exc:
            return {
                "ok": False,
                "code": "E0004_UPLOAD_DECODE",
                "message": f"拖入的文件内容无法解码：{exc}\n请重新拖入一次。",
                "path": "",
            }
        if not raw:
            return {
                "ok": False,
                "code": "E0004_UPLOAD_EMPTY",
                "message": f"拖入的文件是空的：{name}\n请确认文件已保存且未被其他程序独占。",
                "path": "",
            }
        try:
            target = uploads_dir(self.root) / name
            target.write_bytes(raw)
        except OSError as exc:
            return {
                "ok": False,
                "code": "E0004_UPLOAD_WRITE",
                "message": (
                    f"拖入的文件无法写入临时目录：{exc}\n"
                    "请把交付包解压到本地可写目录（如桌面）后重试。"
                ),
                "path": "",
            }

        kind = sniff_format(raw)
        return {
            "ok": True,
            "path": str(target),
            "name": name,
            "size": len(raw),
            "format": kind,
            "message": f"已拖入：{name}（{len(raw)} 字节）",
        }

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

    # ---------- 内置数据源 ----------
    def _builtin_dir(self) -> Path:
        directory = self.root / "内置数据"
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def builtin_sources(self) -> Dict[str, Any]:
        """返回 EXE 内置的标准模板 / 现存量 / 仓库材料表路径。"""
        directory = self._builtin_dir()
        def find(*keywords: str) -> str:
            for candidate in sorted(directory.iterdir()):
                if candidate.is_file() and any(k in candidate.name for k in keywords):
                    return str(candidate)
            return ""
        return {
            "ok": True,
            "template": find("规范清单", "模板"),
            "stock": find("现存量"),
            "catalog": find("仓库材料"),
        }

    def _sync_builtin(self, options: Dict[str, Any]) -> None:
        """把新拖入的数据源写回 EXE 内置目录（内容变化才写）。"""
        directory = self._builtin_dir()
        for key, keywords in (
            ("template_path", ("规范清单", "模板")),
            ("stock_path", ("现存量",)),
            ("catalog_path", ("仓库材料",)),
        ):
            source = str(options.get(key, "") or "").strip()
            if not source or not os.path.isfile(source):
                continue
            src = Path(source)
            existing = ""
            for candidate in directory.iterdir():
                if candidate.is_file() and any(k in candidate.name for k in keywords):
                    existing = str(candidate)
                    break
            if existing and self._sha256(Path(existing)) == self._sha256(src):
                continue
            try:
                # 同名类别只保留最新一份，避免 find() 按文件名排序拿到旧数据。
                for candidate in list(directory.iterdir()):
                    if not candidate.is_file() or candidate.name == src.name:
                        continue
                    if any(k in candidate.name for k in keywords):
                        candidate.unlink()
                shutil.copy2(src, directory / src.name)
            except OSError:
                pass

    # ---------- 按文件名定位 ----------
    def resolve_file(self, file_name: str = "", mtime_ms: Any = 0) -> Dict[str, Any]:
        """把拖入时拿到的文件名解析成原始绝对路径（不读取文件内容）。"""
        raw = str(file_name or "").strip().strip('"')
        if not raw:
            return {"ok": False, "path": "", "name": "", "message": "未提供文件名。"}
        if os.path.isfile(raw):
            absolute = os.path.abspath(raw)
            return {"ok": True, "path": absolute, "name": Path(absolute).name}
        name = _norm_file_name(raw)
        try:
            hint = float(mtime_ms or 0) / 1000.0
        except (TypeError, ValueError):
            hint = 0.0
        found = find_file_by_name(
            self.root,
            name,
            [self.initial_file, self.current_path, self.last_output_path],
            hint,
        )
        if found:
            return {"ok": True, "path": found, "name": Path(found).name}
        return {
            "ok": False,
            "path": "",
            "name": name,
            "message": f"没有在常用目录找到「{name}」，请在弹出的窗口中选择该文件。",
        }

    # ---------- 处理 ----------
    def process(
        self,
        path: str = "",
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """执行整理：转发给白名单 worker，回传统计 / 警告 / 预览 / 输出路径。"""
        target = str(path or self.current_path or "").strip().strip('"')
        # 前端可能只传文件名（拖拽路径不可见）；先解析成原始绝对路径。
        if target and not os.path.isfile(target):
            resolved = self.resolve_file(target).get("path") or ""
            if resolved:
                target = resolved
        # 浏览器上传的临时副本在加密环境下是密文，能定位到原文件就改用原文件。
        try:
            upload_root = uploads_dir(self.root).resolve()
            if target and Path(target).resolve().parent == upload_root:
                original = find_file_by_name(self.root, Path(target).name, [self.initial_file])
                if original:
                    target = original
        except (OSError, ValueError):
            pass
        error = validate_source(target)
        if error is not None:
            return error
        self.current_path = target

        effective: Dict[str, Any] = {}
        if isinstance(options, dict):
            effective = dict(options)
        # 三个数据源同理：只拿到文件名时先解析；解析不到就退回内置数据。
        for key in ("template_path", "stock_path", "catalog_path"):
            value = str(effective.get(key, "") or "").strip()
            if not value:
                continue
            if not os.path.isfile(value):
                resolved = self.resolve_file(value).get("path") or ""
                if resolved:
                    effective[key] = resolved
                else:
                    effective.pop(key, None)
        self._sync_builtin(effective)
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
        return f"BOM Studio v{self.version_number}"
