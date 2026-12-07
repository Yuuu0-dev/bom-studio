# -*- coding: utf-8 -*-
"""日志配置：只记计数、错误码与路径，绝不记物料明细。

知识库约束：物料清单属于敏感数据，日志中禁止出现位号/编码/名称/规格。
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from typing import Optional

from app.config import LOG_BACKUP_COUNT, LOG_FILE, LOG_DIR, MAX_LOG_BYTES

LOG_FORMAT: str = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
_CONFIGURED: bool = False


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """幂等初始化根日志器。"""
    global _CONFIGURED
    logger = logging.getLogger("bomstudio")
    if _CONFIGURED:
        return logger

    logger.setLevel(level)
    logger.propagate = False
    formatter = logging.Formatter(LOG_FORMAT, datefmt="%Y-%m-%dT%H:%M:%S")

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler: logging.Handler = RotatingFileHandler(
            str(LOG_FILE),
            maxBytes=MAX_LOG_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        # 只读环境下退化为仅控制台，不能因为日志失败阻断主流程。
        pass

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.setLevel(logging.WARNING)
    logger.addHandler(console)

    _CONFIGURED = True
    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """获取子日志器。"""
    setup_logging()
    return logging.getLogger(f"bomstudio.{name}" if name else "bomstudio")
