# -*- coding: utf-8 -*-
"""配置加载与校验：环境变量优先，config.yaml 兜底。

生产要求：
- 密钥（app_key/app_secret）只通过环境变量注入，仓库内配置文件仅存占位符；
- 启动时校验必填项，缺失即抛出明确错误，避免运行时才发现配置错误。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import yaml

DEFAULT_SCHEDULE_DAYS = 7
DEFAULT_TRANSCRIBE_WAIT_SECONDS = 60
DEFAULT_MAX_CONCURRENT = 3
DEFAULT_LOG_LEVEL = "INFO"


class ConfigError(RuntimeError):
    """配置缺失或非法。"""


@dataclass
class Settings:
    """应用配置（类型安全，带启动校验）。"""

    # 钉钉应用凭证
    app_key: str = ""
    app_secret: str = ""

    # 事件订阅参数：Stream 模式无需 token/aes_key/app_id，仅 HTTP 回调模式需要
    token: str = ""
    aes_key: str = ""
    app_id: str = ""

    # 门店名（核心）：据此自动解析部门/考勤组/班次/操作人
    store_name: str = ""

    # 手动覆盖项（留空则自动解析）
    op_user_id: str = ""
    store_dept_id: int = 0
    attendance_group_id: int = 0

    # 排班周期与执行参数
    schedule_start: str = ""
    schedule_days: int = DEFAULT_SCHEDULE_DAYS
    transcribe_wait_seconds: int = DEFAULT_TRANSCRIBE_WAIT_SECONDS
    max_concurrent_schedules: int = DEFAULT_MAX_CONCURRENT
    log_level: str = DEFAULT_LOG_LEVEL

    # 手动触发接口鉴权令牌（留空则禁用鉴权，仅适合内网；公网务必设置）
    api_token: str = ""

    # 班次映射：{"早班": {"shift_id": int}, ...}
    shifts: dict = field(default_factory=dict)

    @property
    def stream_enabled(self) -> bool:
        """Stream 长连接是否可启动。"""
        return bool(self.app_key and self.app_secret)

    def validate(self) -> None:
        """校验必填配置，缺失时抛出 ConfigError。"""
        if not self.app_key or not self.app_secret:
            raise ConfigError(
                "缺少钉钉应用凭证：请设置环境变量 DINGTALK_APP_KEY / DINGTALK_APP_SECRET"
            )
        if not self.store_name and not (
            self.store_dept_id and self.attendance_group_id and self.op_user_id
        ):
            raise ConfigError(
                "缺少门店配置：请设置 STORE_NAME（门店名）用于自动解析，"
                "或手动填写 STORE_DEPT_ID / ATTENDANCE_GROUP_ID / OP_USER_ID"
            )
        if not 1 <= self.schedule_days <= 62:
            raise ConfigError(f"schedule_days 应在 1~62 之间，当前为 {self.schedule_days}")
        if self.max_concurrent_schedules < 1:
            raise ConfigError("max_concurrent_schedules 至少为 1")
        if self.transcribe_wait_seconds < 0:
            raise ConfigError("transcribe_wait_seconds 不能为负数")


def _load_yaml(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, yaml.YAMLError, OSError):
        return {}


def _env(key: str) -> str | None:
    v = os.environ.get(key)
    return v if v not in (None, "") else None


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _build_shifts(yaml_shifts: dict, env: Any) -> dict:
    """构建班次映射，环境变量（SHIFT_ID_EARLY 等）可覆盖 yaml 中的 shift_id。"""

    def shift_id(env_key: str, name: str) -> int:
        v = env(env_key)
        if v:
            try:
                return int(v)
            except ValueError:
                pass
        s = yaml_shifts.get(name) or {}
        return _as_int(s.get("shift_id"))

    return {
        "早班": {"shift_id": shift_id("SHIFT_ID_EARLY", "早班")},
        "晚班": {"shift_id": shift_id("SHIFT_ID_LATE", "晚班")},
        "全天班": {"shift_id": shift_id("SHIFT_ID_FULL", "全天班")},
        "休息": {"shift_id": 1, "is_rest": True},
    }


def load_config() -> Settings:
    """加载配置：环境变量优先，缺失时回退 config.yaml，再套用默认值。"""
    cfg_path = os.environ.get("CONFIG_PATH", "config/config.yaml")
    yaml_cfg = _load_yaml(cfg_path)

    def yaml_get(*keys: str) -> Any:
        cur: Any = yaml_cfg
        for k in keys:
            if isinstance(cur, dict):
                cur = cur.get(k)
            else:
                return None
        return cur

    def pick(env_key: str, *yaml_keys: str, default: Any = None) -> Any:
        return _env(env_key) or yaml_get(*yaml_keys, ) or default

    shifts = _build_shifts(yaml_cfg.get("shifts") or {}, _env)

    return Settings(
        app_key=str(pick("DINGTALK_APP_KEY", "app_key") or ""),
        app_secret=str(pick("DINGTALK_APP_SECRET", "app_secret") or ""),
        token=str(pick("DINGTALK_TOKEN", "token") or ""),
        aes_key=str(pick("DINGTALK_AES_KEY", "aes_key") or ""),
        app_id=str(pick("DINGTALK_APP_ID", "app_id") or ""),
        store_name=str(pick("STORE_NAME", "store_name") or ""),
        op_user_id=str(pick("OP_USER_ID", "op_user_id") or ""),
        store_dept_id=_as_int(pick("STORE_DEPT_ID", "store_dept_id")),
        attendance_group_id=_as_int(pick("ATTENDANCE_GROUP_ID", "attendance_group_id")),
        schedule_start=str(pick("SCHEDULE_START", "schedule_start") or ""),
        schedule_days=_as_int(pick("SCHEDULE_DAYS", "schedule_days"), DEFAULT_SCHEDULE_DAYS),
        transcribe_wait_seconds=_as_int(
            pick("TRANSCRIBE_WAIT_SECONDS", "transcribe_wait_seconds"),
            DEFAULT_TRANSCRIBE_WAIT_SECONDS,
        ),
        max_concurrent_schedules=_as_int(
            pick("MAX_CONCURRENT_SCHEDULES", "max_concurrent_schedules"),
            DEFAULT_MAX_CONCURRENT,
        ),
        log_level=str(pick("LOG_LEVEL", "log_level") or DEFAULT_LOG_LEVEL),
        api_token=str(pick("API_TOKEN", "api_token") or ""),
        shifts=shifts,
    )
