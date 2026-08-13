# -*- coding: utf-8 -*-
"""配置加载：环境变量优先，config.yaml 兜底"""
import os
import yaml


def _env(key: str):
    return os.environ.get(key)


def load_config() -> dict:
    """加载配置，环境变量（.env）优先，缺失时回退 config.yaml"""
    cfg_path = os.environ.get("CONFIG_PATH", "config/config.yaml")
    yaml_cfg = {}
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            yaml_cfg = yaml.safe_load(f) or {}
    except (FileNotFoundError, yaml.YAMLError):
        yaml_cfg = {}

    def get(env_key: str, *yaml_keys):
        """先取环境变量，再逐层取 yaml 键"""
        v = _env(env_key)
        if v:
            return v
        cur = yaml_cfg
        for k in yaml_keys:
            if isinstance(cur, dict):
                cur = cur.get(k)
            else:
                return None
        return cur

    shifts = yaml_cfg.get("shifts") or {}

    def shift_id(env_key, yaml_name):
        v = _env(env_key)
        if v:
            return int(v)
        return int((shifts.get(yaml_name) or {}).get("shift_id") or 0)

    def as_int(value, default=0):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    return {
        "app_key": get("DINGTALK_APP_KEY", "app_key"),
        "app_secret": get("DINGTALK_APP_SECRET", "app_secret"),
        # 事件订阅回调加解密参数
        "token": get("DINGTALK_TOKEN", "token"),
        "aes_key": get("DINGTALK_AES_KEY", "aes_key"),
        "app_id": get("DINGTALK_APP_ID", "app_id"),
        # 门店名（核心）：程序据此自动解析部门/考勤组/班次/操作人
        "store_name": get("STORE_NAME", "store_name"),
        # 以下为可选覆盖项，留空则由自动解析器解析
        "op_user_id": get("OP_USER_ID", "op_user_id"),
        "store_dept_id": as_int(get("STORE_DEPT_ID", "store_dept_id")),
        "attendance_group_id": as_int(get("ATTENDANCE_GROUP_ID", "attendance_group_id")),
        "schedule_start": get("SCHEDULE_START", "schedule_start"),
        "schedule_days": as_int(get("SCHEDULE_DAYS", "schedule_days"), 7),
        "log_level": get("LOG_LEVEL", "log_level") or "INFO",
        "shifts": {
            "早班": {"shift_id": shift_id("SHIFT_ID_EARLY", "早班")},
            "晚班": {"shift_id": shift_id("SHIFT_ID_LATE", "晚班")},
            "全天班": {"shift_id": shift_id("SHIFT_ID_FULL", "全天班")},
            "休息": {"shift_id": 1, "is_rest": True},
        },
    }
