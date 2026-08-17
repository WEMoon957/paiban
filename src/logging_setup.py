# -*- coding: utf-8 -*-
"""日志配置：控制台 + 滚动文件，生产环境按大小滚动避免磁盘写满。"""
import logging
import os
from logging.handlers import RotatingFileHandler

_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_MAX_BYTES = 10 * 1024 * 1024  # 单文件 10MB
_BACKUP_COUNT = 5


def setup_logging(level: str = "INFO", log_dir: str = "logs") -> None:
    """初始化根日志器（幂等：重复调用会先清空已有 handler）。"""
    root = logging.getLogger()
    root.setLevel(getattr(logging, str(level).upper(), logging.INFO))
    root.handlers.clear()

    fmt = logging.Formatter(_LOG_FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)

    try:
        os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(
            os.path.join(log_dir, "server.log"),
            maxBytes=_MAX_BYTES,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
    except OSError:
        # 只读文件系统 / 权限不足时，仅保留控制台输出
        root.warning("无法写入日志文件，仅输出到控制台")
