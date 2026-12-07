# -*- coding: utf-8 -*-
"""子进程工作器：**所有** xls/xlsx 读写都发生在本模块所在的 python.exe 进程。

为什么需要它：企业加密软件按「进程白名单」放行，白名单内的 ``runtime/python.exe``
读取加密材料清单时可透明解密（拿到明文 OLE2），而未加入白名单的一体化 exe
只能拿到密文（E0002）。因此顶层启动器 BOMStudio.exe 绝不自己打开表格，
只把用户选择的文件路径透传给本模块，由白名单 python.exe 完成解析与导出。

输出协议：stdout 最后一行是一个 JSON 对象，供启动器解析；日志不记物料明细。
GUI 面板额外透传 ``--options``（7 个处理开关）并读回 ``preview`` 行数据；
旧调用方不传 --options 时行为与 v1.0.1 首版完全一致。
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional, Sequence

from app.core.pipeline import BomStudioService
from app.errors import AppError
from app.logging_conf import get_logger
from app.models import ProcessOptions, ProcessResult, RowType, Side
from app.version import VERSION

logger = get_logger("worker")


def build_parser() -> argparse.ArgumentParser:
    """构造工作器参数（由启动器透传）。"""
    parser = argparse.ArgumentParser(prog="BOMStudioWorker", description="BOM Studio 子进程工作器")
    parser.add_argument("--file", dest="file", default="", help="待整理的 xls/xlsx 路径")
    parser.add_argument("--out", dest="out", default="", help="输出目录或 xlsx 路径")
    parser.add_argument("--no-formula", action="store_true", help="只输出标准 9 列（v1.0 兼容）")
    parser.add_argument("--options", dest="options", default="", help="JSON 处理选项（GUI 面板透传）")
    parser.add_argument("--stock", dest="stock", default="", help="现存量表路径（第一匹配源）")
    parser.add_argument("--catalog", dest="catalog", default="", help="仓库材料表路径（仅补查）")
    parser.add_argument("--template", dest="template", default="", help="规范清单模板路径（输出格式基准）")
    parser.add_argument("--v10", action="store_true", help="强制走 v1.0 输出（默认走 v1.1 标准 8 列）")
    parser.add_argument("--version", action="store_true", help="仅返回版本信息")
    return parser


def _configure_stdout() -> None:
    """Windows 控制台统一 UTF-8，避免中文结果乱码。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass


def _parse_options(raw: str) -> Dict[str, Any]:
    """解析 GUI 传来的选项 JSON；坏数据一律退回默认全开，不让整理失败。"""
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return {}
    return dict(payload) if isinstance(payload, dict) else {}


def _preview(result: ProcessResult) -> List[Dict[str, Any]]:
    """只输出前端 9 列表格需要的字段，不泄漏内部对象。

    序列化失败不能影响已经写出的 xlsx，因此整段兜底返回空列表。
    """
    try:
        if result.document is None:
            return []
        preview: List[Dict[str, Any]] = []
        for row in result.document.rows:
            preview.append(
                {
                    "side": row.side.value if row.side is not Side.UNKNOWN else "未分面",
                    "seq": row.seq if row.row_type is RowType.MAIN else "",
                    "refdes": row.refdes_text,
                    "code": row.code,
                    "unit": row.unit,
                    "name": row.name,
                    "spec": row.spec,
                    "note": row.note,
                    "qty": row.qty if row.row_type is RowType.MAIN else "",
                    "row_type": row.row_type.value,
                }
            )
        return preview
    except Exception:  # noqa: BLE001 - 预览是增强项，绝不影响主流程
        logger.warning("worker_preview_failed")
        return []


def main(argv: Optional[Sequence[str]] = None) -> int:
    """执行整理并以 JSON 回传结果。"""
    _configure_stdout()
    args = build_parser().parse_args(list(argv) if argv is not None else None)

    if args.version:
        payload = {"ok": True, "version": VERSION, "output_path": ""}
        print(json.dumps(payload, ensure_ascii=False))
        return 0

    if not str(args.file or "").strip():
        # --file 不用 required=True，否则 --version 会被 argparse 抢先判为缺参。
        payload = {
            "ok": False,
            "version": VERSION,
            "code": "E0001_NO_FILE",
            "message": "未指定待整理文件（--file）",
            "output_path": "",
        }
        print(json.dumps(payload, ensure_ascii=False))
        return 1

    payload: dict = {}
    try:
        options = ProcessOptions.from_dict(_parse_options(args.options))
        # --no-formula 是 CLI 快捷开关，显式指定时优先于 --options。
        if args.no_formula:
            options.formula_enhanced = False
        options.output_dir = str(args.out or "")
        # v1.1：物料匹配数据源（现存量 / 仓库材料表）。
        if str(args.stock or "").strip():
            options.stock_path = str(args.stock).strip()
        if str(args.catalog or "").strip():
            options.catalog_path = str(args.catalog).strip()
        service = BomStudioService(options)
        result = service.process(str(args.file))
        # v1.1：默认走标准 8 列输出；--v10 保留旧 9 列兼容。
        standard_v11 = not args.v10
        written = service.export(result, str(args.out or ""), standard_v11=standard_v11)
        stats = result.stats
        payload = {
            "ok": True,
            "version": VERSION,
            "source": str(args.file),
            "output_path": written,
            "stats": stats,
            "material_match": (result.document.meta or {}).get("material_match", {}) if result.document else {},
            "warnings": [
                {"code": str(item.get("code", "")), "message": str(item.get("message", ""))}
                for item in result.warnings
            ],
            "preview": _preview(result),
            "message": (
                f"整理完成：主供 {stats.get('main_rows', 0)} 行，"
                f"替代 {stats.get('alt_rows', 0)} 行，"
                f"跳过签字 {stats.get('skipped_signature', 0)} 行\n"
                f"已导出：{written}"
            ),
        }
        logger.info("worker_done main=%d alt=%d", stats.get("main_rows", 0), stats.get("alt_rows", 0))
    except AppError as exc:
        logger.warning("worker_failed code=%s", exc.code.value)
        payload = {
            "ok": False,
            "version": VERSION,
            "code": exc.code.value,
            "message": exc.to_user_message(),
            "output_path": "",
        }
    except Exception as exc:  # noqa: BLE001 - 子进程异常统一转成可读 JSON
        logger.exception("worker_unexpected")
        payload = {
            "ok": False,
            "version": VERSION,
            "code": "E9999",
            "message": "内部错误，请查看日志",
            "output_path": "",
        }

    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
