# -*- coding: utf-8 -*-
"""排班引擎单元测试：班次决策与时区正确性。"""
from datetime import datetime

from src.agent.planner import SchedulePlanner
from src.constants import TZ


def _shifts() -> dict:
    return {
        "早班": {"shift_id": 11, "time": "09:00-17:00"},
        "晚班": {"shift_id": 12, "time": "14:00-22:00"},
        "全天班": {"shift_id": 13, "time": "09:00-21:00"},
        "休息": {"shift_id": 1, "is_rest": True},
    }


def test_manager_weekday_full_day_weekend_rest():
    p = SchedulePlanner(_shifts())
    staff = [{"user_id": "u1", "name": "张三", "title": "店长"}]
    schedule = p.plan(staff, "2026-08-17", 7)  # 2026-08-17 为周一
    types = [s["shift_type"] for s in schedule]
    assert types[:5] == ["全天班"] * 5  # 周一~周五
    assert types[5] == "休息"  # 周六
    assert types[6] == "休息"  # 周日


def test_staff_early_late_rotation():
    p = SchedulePlanner(_shifts())
    staff = [{"user_id": "u2", "name": "李四", "title": "店员"}]
    schedule = p.plan(staff, "2026-08-17", 7)
    types = [s["shift_type"] for s in schedule]
    assert types[0] == "早班"  # day_offset=0
    assert types[1] == "晚班"  # day_offset=1
    assert types[6] == "休息"  # 周日且 day_offset 为偶数


def test_work_date_is_midnight_beijing():
    """work_date 必须是北京时间当日 00:00 的毫秒时间戳（避免容器 UTC 偏移）。"""
    p = SchedulePlanner(_shifts())
    staff = [{"user_id": "u1", "name": "张三", "title": "店员"}]
    schedule = p.plan(staff, "2026-08-17", 1)
    work_date = schedule[0]["work_date"]
    dt = datetime.fromtimestamp(work_date / 1000, TZ)
    assert (dt.hour, dt.minute, dt.second) == (0, 0, 0)
    assert dt.strftime("%Y-%m-%d") == "2026-08-17"
