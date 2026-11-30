from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from loguru import logger


def configure_logger(
    *,
    log_dir: str | Path = "logs",
    level: str = "INFO",
    file_name: str | None = None,
) -> Path:
    """初始化 loguru 日志，同时输出到控制台和本次运行专属目录。

    目录：logs/<YYYYMMDD_HHMMSS>/
    文件：logs/<YYYYMMDD_HHMMSS>/api-test_<HHMMSS>.log
    """
    now = datetime.now()
    run_dir = Path(log_dir) / now.strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)

    log_file = run_dir / (
        file_name or f"api-test_{now.strftime('%H%M%S')}.log"
    )

    logger.remove()
    logger.add(
        sys.stderr,
        level=level,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level} | {message}",
        enqueue=False,
        diagnose=False,
    )
    logger.add(
        str(log_file),
        level=level,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level} | {message}",
        rotation="10 MB",
        retention="14 days",
        encoding="utf-8",
        enqueue=True,
        diagnose=False,
    )
    logger.info("日志初始化完成：{}", log_file)
    return run_dir
