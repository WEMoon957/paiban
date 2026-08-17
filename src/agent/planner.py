# -*- coding: utf-8 -*-
"""Agent: 排班决策引擎。"""
from __future__ import annotations

from datetime import datetime, timedelta

from ..constants import TZ


class SchedulePlanner:
    """
    根据职务与门店需求生成排班计划。

    shifts 配置结构示例:
    {
        "早班":   {"shift_id": 123, "time": "09:00-17:00"},
        "晚班":   {"shift_id": 124, "time": "14:00-22:00"},
        "全天班": {"shift_id": 125, "time": "09:00-21:00"},
        "休息":   {"shift_id": 1,   "is_rest": True},
    }
    """

    def __init__(self, shifts: dict):
        self.shifts = shifts

    def plan(self, staff_list: list, start_date: str, days: int = 7) -> list:
        """生成排班计划，返回排班明细列表。"""
        schedule = []
        start_dt = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=TZ)

        for day_offset in range(days):
            current_date = start_dt + timedelta(days=day_offset)
            weekday = current_date.weekday()  # 0=周一, 6=周日
            date_str = current_date.strftime("%Y-%m-%d")

            for staff in staff_list:
                shift_type = self._decide_shift(staff, weekday, day_offset)
                shift = self.shifts[shift_type]

                schedule.append({
                    "userid": staff["user_id"],
                    "name": staff["name"],
                    "title": staff["title"],
                    "date": date_str,
                    "shift_type": shift_type,
                    "shift_id": shift["shift_id"],
                    # 北京时间当日 00:00 的毫秒时间戳（显式时区，避免容器 UTC 偏移）
                    "work_date": int(current_date.timestamp() * 1000),
                    "is_rest": shift.get("is_rest", False),
                })

        return schedule

    def _decide_shift(self, staff: dict, weekday: int, day_offset: int) -> str:
        """排班决策逻辑。"""
        title = staff.get("title", "")

        # 店长/经理：工作日全天班，周末休息
        if "店长" in title or "经理" in title:
            return "全天班" if weekday < 5 else "休息"

        # 周末轮休：按日期错开
        if weekday == 6 and day_offset % 2 == 0:
            return "休息"

        # 其余人员：早班/晚班轮换
        return "早班" if day_offset % 2 == 0 else "晚班"
