# -*- coding: utf-8 -*-
"""BOM Studio 图形面板主程序（方案 A：本地 HTTP + 系统浏览器 app 模式）。

双击 ``BOMStudio.exe`` 后的完整链路：

1. 标准库 ``http.server.ThreadingHTTPServer`` 只绑 ``127.0.0.1`` 随机端口；
2. ``subprocess.Popen([edge_or_chrome, "--app=http://127.0.0.1:<port>", ...])``
   打开无地址栏 / 无标签页的独立窗口，视觉上就是原生工具面板；
3. 页面里的所有交互走 ``fetch('/api/<name>')``，后端只做路径与 JSON；
4. 点「开始整理」时才 spawn 白名单 ``runtime/python.exe support/worker.py``，
   启动器与 HTTP 服务进程自身**绝不 open/read 任何 xls/xlsx**；
5. 关窗时前端 ``beforeunload`` 打 ``/api/close``；若浏览器被强杀，
   服务在空闲超时后自动退出，不留僵尸进程。

保留 ``--cli`` / ``--file`` / ``--out`` / ``--no-formula`` / ``--version``，
并新增位置参数：把文件拖到 exe 图标上会打开面板并自动填入，不再报
``unrecognized arguments``。``console=False`` 下 stdout 可能为 None，
CLI 结果会同时写入 ``logs/launcher_cli.log`` 作为可核验证据。
"""

from __future__ import annotations

import argparse
import ctypes
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urlparse

# 便携 runtime 用 python312._pth 定义 sys.path，默认不含脚本所在目录；
# 源码调试（runtime/python.exe portable/gui_main.py）时需显式补上，
# 才能 import 同目录的 gui_api。PyInstaller 打包后模块进 PYZ，此兜底无副作用。
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from gui_api import (
    GuiApi,
    LAUNCHER_TITLE,
    MB_ICONERROR,
    MB_ICONINFORMATION,
    default_output_dir,
    no_window_flags,
    package_root,
    read_version,
    run_worker,
)

STATIC_FILES: Dict[str, tuple] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}

IDLE_TIMEOUT_SECONDS: float = 180.0
STARTUP_GRACE_SECONDS: float = 90.0
NO_BROWSER_TIMEOUT_SECONDS: float = 600.0
MAX_BODY_BYTES: int = 96 * 1024 * 1024  # 拖入文件走 base64 上传，需容纳数十 MB 的 BOM


def resource_dir() -> Path:
    """web 三件套所在目录：frozen 时在 ``sys._MEIPASS/web``，源码调试时在同级 web/。"""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", str(Path(sys.executable).resolve().parent)))
        return base / "web"
    return Path(__file__).resolve().parent / "web"


def find_browser() -> Optional[str]:
    """定位系统浏览器；Windows 必带 Edge，Chrome 作为第二候选。"""
    candidates: List[str] = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidates.extend(
            [
                os.path.join(local_app_data, "Microsoft", "Edge", "Application", "msedge.exe"),
                os.path.join(local_app_data, "Google", "Chrome", "Application", "chrome.exe"),
            ]
        )
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    for name in ("msedge", "msedge.exe", "chrome", "chrome.exe"):
        found = shutil.which(name)
        if found:
            return found
    return None


def ensure_streams() -> None:
    """``console=False`` 时 PyInstaller 可能把 sys.stdout 置为 None，兜底避免 print 崩溃。

    同时把可用流改成 UTF-8：windowed 子系统默认按系统 ANSI（GBK）编码，
    中文 --cli 结果被外部捕获时会乱码。
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            setattr(sys, name, io.StringIO())
            continue
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, OSError, ValueError):
            pass


def safe_print(text: str) -> None:
    """安全打印；无控制台时静默（结果另有日志文件可查）。"""
    try:
        print(text, flush=True)
    except Exception:  # noqa: BLE001
        pass


def append_log(root: Path, filename: str, lines: Sequence[str]) -> None:
    """写运行日志：只记端口、版本、路径与计数，绝不记物料明细。"""
    try:
        log_dir = root / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / filename).open("a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError:
        pass


def show_native_message(text: str, is_error: bool = False) -> None:
    """极端兜底（找不到任何浏览器时）用原生消息框告知，不会静默退出。"""
    if sys.platform != "win32":
        safe_print(text)
        return
    try:
        ctypes.windll.user32.MessageBoxW(
            0, text, LAUNCHER_TITLE, MB_ICONERROR if is_error else MB_ICONINFORMATION
        )
    except Exception:  # noqa: BLE001
        safe_print(text)


class PanelState:
    """HTTP 服务共享状态（活动时间戳用于自动退出）。"""

    def __init__(self, api: GuiApi, web: Path, version: str) -> None:
        self.api: GuiApi = api
        self.web: Path = web
        self.version: str = version
        self.started_at: float = time.time()
        self.last_activity: float = self.started_at
        self.request_count: int = 0
        self.closing: bool = False
        self.profile_dir: Optional[Path] = None
        self.browser_path: str = ""
        self.browser_note: str = ""
        self.lock = threading.Lock()

    def touch(self) -> None:
        with self.lock:
            self.last_activity = time.time()
            self.request_count += 1


class PanelHTTPServer(http.server.ThreadingHTTPServer):
    """只绑定回环地址的多线程服务，持有 PanelState。"""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple, handler: type, state: PanelState) -> None:
        self.state = state
        super().__init__(address, handler)


def _arg(args: Sequence[Any], index: int, default: Any) -> Any:
    return args[index] if index < len(args) else default


def invoke(api: GuiApi, name: str, args: Sequence[Any]) -> Any:
    """把 ``/api/<name>`` 分发到 GuiApi 方法；未知接口返回明确文案。

    ``pick`` / ``export`` / ``open`` / ``version`` 同时保留短别名，
    便于前端或旧脚本直接调用。
    """
    if name in ("pick_file", "pick"):
        return api.pick_file()
    if name == "upload":
        return api.upload(
            str(_arg(args, 0, "") or ""),
            str(_arg(args, 1, "") or ""),
        )
    if name == "handle_drop":
        return api.handle_drop(str(_arg(args, 0, "") or ""))
    if name == "process":
        raw_options = _arg(args, 1, {})
        return api.process(
            str(_arg(args, 0, "") or ""),
            raw_options if isinstance(raw_options, dict) else None,
        )
    if name in ("export_last", "export"):
        return api.export_last()
    if name in ("open_output", "open"):
        return api.open_output(str(_arg(args, 0, "") or ""))
    if name == "version":
        return api.version()
    if name == "initial":
        return api.initial()
    if name == "builtin_sources":
        return api.builtin_sources()
    if name == "resolve_file":
        return api.resolve_file(str(_arg(args, 0, "") or ""), _arg(args, 1, 0))
    if name == "ping":
        return {"ok": True, "message": "pong"}
    return {"ok": False, "message": f"未知接口：{name}"}


class PanelHandler(http.server.BaseHTTPRequestHandler):
    """静态资源 + JSON API；不记录任何请求日志（可能含路径）。"""

    server_version = "BOMStudioPanel/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def handle(self) -> None:
        """关窗时浏览器会强制断开 keep-alive 连接，吞掉连接重置噪声。

        否则 BaseHTTPRequestHandler 会把 ConnectionResetError traceback 打到
        stderr，虽然不影响功能，但会在日志/控制台留下无意义的异常。
        """
        try:
            super().handle()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            self.close_connection = True

    def _state(self) -> PanelState:
        return self.server.state  # type: ignore[attr-defined]

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        ctype: str,
        extra: Optional[Dict[str, str]] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _text(self, status: int, message: str) -> None:
        self._send_bytes(status, message.encode("utf-8"), "text/plain; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        state = self._state()
        state.touch()
        path = urlparse(self.path).path

        if path == "/favicon.ico":
            self._send_bytes(204, b"", "image/x-icon")
            return
        if path == "/api/ping":
            self._send_json({"ok": True, "version": state.version, "alive": True})
            return
        if path == "/api/initial":
            self._send_json(state.api.initial())
            return
        if path == "/api/version":
            self._send_json({"ok": True, "value": state.api.version()})
            return

        static = STATIC_FILES.get(path)
        if static is None:
            self._text(404, "未找到页面")
            return
        filename, ctype = static
        try:
            body = (state.web / filename).read_bytes()
        except OSError as exc:
            self._text(500, f"界面资源缺失：{exc}")
            return
        self._send_bytes(200, body, ctype)

    def do_POST(self) -> None:  # noqa: N802
        state = self._state()
        state.touch()
        path = urlparse(self.path).path
        name = path[len("/api/") :] if path.startswith("/api/") else ""

        # 先消费 body：sendBeacon 发来的 /api/close 也带 body，
        # HTTP/1.1 keep-alive 连接若不读完会污染下一次请求。
        args = self._read_args()
        if name == "close":
            state.closing = True
            self._send_json({"ok": True, "message": "正在关闭"})
            return

        try:
            result = invoke(state.api, name, args)
        except Exception as exc:  # noqa: BLE001 - 任何异常都转成中文 JSON，窗口不退出
            self._send_json({"ok": False, "message": f"接口执行失败：{exc}"})
            return
        if isinstance(result, dict):
            self._send_json(result)
        else:
            # 字符串返回值（pick_file / version）统一包一层，前端 call() 解包。
            self._send_json({"ok": True, "value": result})

    def _read_args(self) -> List[Any]:
        """读取 JSON body：前端统一发送位置参数数组。"""
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            length = 0
        if length <= 0:
            return []
        if length > MAX_BODY_BYTES:
            # 必须把 body 读完，否则 HTTP/1.1 keep-alive 连接会被残留字节污染，
            # 下一次请求会解析出乱码 JSON。
            remaining = length
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 1 << 20))
                if not chunk:
                    break
                remaining -= len(chunk)
            self.close_connection = True
            return []
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return []
        if isinstance(payload, list):
            return payload
        if payload is None:
            return []
        return [payload]


def launch_browser(state: PanelState, port: int) -> Optional[subprocess.Popen]:
    """用 ``--app=`` 打开独立窗口；失败时退回系统默认浏览器。"""
    url = f"http://127.0.0.1:{port}/"
    browser = find_browser()
    if browser:
        state.browser_path = browser
        # 独立 user-data-dir 强制新实例：否则已运行的 Edge 会把 --app 转发成普通标签页。
        try:
            profile = Path(tempfile.mkdtemp(prefix="BOMStudio_panel_"))
        except OSError:
            profile = Path(tempfile.gettempdir()) / f"BOMStudio_panel_{os.getpid()}"
            profile.mkdir(parents=True, exist_ok=True)
        state.profile_dir = profile
        command = [
            browser,
            f"--app={url}",
            "--window-size=1120,780",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=msEdgeSplitScreen,msWebOOUI,msPdfOOUI",
        ]
        try:
            return subprocess.Popen(command, creationflags=no_window_flags())
        except OSError as exc:
            state.browser_note = f"浏览器启动失败：{exc}"

    try:
        if webbrowser.open(url):
            state.browser_note = (
                state.browser_note + "；已用系统默认浏览器打开面板"
            ).lstrip("；")
            return None
    except Exception as exc:  # noqa: BLE001
        state.browser_note = (state.browser_note + f"；默认浏览器打开失败：{exc}").lstrip("；")
    return None


def run_panel(server: PanelHTTPServer, state: PanelState, serve_only: bool) -> int:
    """起服务、开窗口、等待关闭，最后清理资源。"""
    port = int(server.server_address[1])
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True
    )
    thread.start()

    browser_process: Optional[subprocess.Popen] = None
    if not serve_only:
        browser_process = launch_browser(state, port)
        if browser_process is None and not state.browser_note:
            state.browser_note = "未找到系统浏览器"
        if state.browser_note and not browser_process:
            show_native_message(
                f"{state.browser_note}\n\n面板地址：http://127.0.0.1:{port}/\n"
                "可手动在浏览器中打开该地址继续使用。",
                True,
            )

    browser_started = browser_process is not None
    try:
        while not state.closing:
            time.sleep(0.5)
            if serve_only:
                continue
            now = time.time()
            if browser_process is not None and browser_process.poll() is not None:
                break
            if not browser_started:
                # 浏览器没起来但消息框已提示，保留服务让用户手动访问。
                if now - state.started_at > NO_BROWSER_TIMEOUT_SECONDS:
                    break
                continue
            if state.request_count == 0 and now - state.started_at > STARTUP_GRACE_SECONDS:
                break
            if state.request_count > 0 and now - state.last_activity > IDLE_TIMEOUT_SECONDS:
                break
    finally:
        try:
            server.shutdown()
            server.server_close()
        except Exception:  # noqa: BLE001
            pass
        if browser_process is not None and browser_process.poll() is None:
            try:
                browser_process.terminate()
            except OSError:
                pass
        if state.profile_dir is not None:
            shutil.rmtree(state.profile_dir, ignore_errors=True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """参数：GUI 为默认，位置参数用于拖入，--cli 为兼容通道。"""
    parser = argparse.ArgumentParser(prog="BOMStudio", description=LAUNCHER_TITLE)
    parser.add_argument(
        "positional", nargs="*", help="拖到 exe 图标上的 xls/xlsx（打开面板并自动填入）"
    )
    parser.add_argument("--cli", dest="cli_file", metavar="FILE", help="无界面整理指定文件")
    parser.add_argument("--file", dest="file", metavar="FILE", help="同 --cli")
    parser.add_argument("--out", dest="out", metavar="DIR", help="输出目录")
    parser.add_argument("--no-formula", action="store_true", help="只输出标准 9 列")
    parser.add_argument("--version", action="store_true", help="显示版本")
    parser.add_argument("--port", type=int, default=0, help="调试用：本地 HTTP 端口，0=随机")
    parser.add_argument("--serve-only", action="store_true", help=argparse.SUPPRESS)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """入口：--version / --cli / GUI 面板三路分发。"""
    ensure_streams()
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    root = package_root()
    version = read_version(root)

    if args.version:
        text = f"BOM Studio v{version}"
        safe_print(text)
        append_log(root, "launcher_cli.log", [f"[{datetime.now().isoformat(timespec='seconds')}] {text}"])
        return 0

    explicit_cli = str(args.cli_file or args.file or "").strip()
    explicit_out = str(args.out or "").strip()

    # 兼容旧的无界面命令行通道；结果写日志，因为 console=False 时控制台不可见。
    if explicit_cli:
        options = {"formula_enhanced": not args.no_formula}
        result = run_worker(root, explicit_cli, explicit_out, options)
        text = str(result.get("message", ""))
        if result.get("ok"):
            text += "\n输出：" + str(result.get("output_path", ""))
        else:
            text += "\n错误码：" + str(result.get("code", ""))
        safe_print(text)
        append_log(
            root,
            "launcher_cli.log",
            [f"[{datetime.now().isoformat(timespec='seconds')}] --cli {explicit_cli}", text],
        )
        return 0 if result.get("ok") else 1

    web = resource_dir()
    if not (web / "index.html").is_file():
        message = f"界面资源缺失：{web / 'index.html'} 不存在。请完整解压交付包后重试。"
        safe_print(message)
        append_log(root, "launcher_gui.log", [message])
        show_native_message(message, True)
        return 1

    # 位置参数（拖到图标）只用于预填面板，不再当成无界面整理、也不会 unrecognized。
    positional = [
        str(item).strip().strip('"') for item in (args.positional or []) if str(item).strip()
    ]
    initial_file = positional[0] if positional else ""

    api = GuiApi(
        root,
        initial_file=initial_file,
        output_dir=explicit_out,
        default_formula=not args.no_formula,
    )
    state = PanelState(api, web, version)
    server = PanelHTTPServer(("127.0.0.1", int(args.port)), PanelHandler, state)
    port = int(server.server_address[1])

    append_log(
        root,
        "launcher_gui.log",
        [
            f"--- start {datetime.now().isoformat(timespec='seconds')} ---",
            f"version={version}",
            f"port={port}",
            f"web_dir={web}",
            f"initial_file={initial_file}",
            f"serve_only={bool(args.serve_only)}",
            f"browser={find_browser() or 'NONE'}",
            f"browser_mode=app-window",
            f"output_dir={explicit_out or default_output_dir(root)}",
        ],
    )
    return run_panel(server, state, bool(args.serve_only))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
