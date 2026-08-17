# -*- coding: utf-8 -*-
"""Agent: 将排班结果写入钉钉考勤系统。"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class ScheduleWriter:
    """将排班计划写入考勤系统，写入后钉钉自动统计考勤供工资核算。"""

    def __init__(self, attendance_api):
        self.attendance_api = attendance_api

    async def write(self, schedule: list, group_id: int, op_user_id: str) -> list:
        """把排班明细写入考勤系统。"""
        schedules = [{
            "userid": s["userid"],
            "shift_id": s["shift_id"],
            "work_date": s["work_date"],
            "is_rest": s["is_rest"],
        } for s in schedule]

        logger.info("写入考勤系统 %d 条排班", len(schedules))
        return await self.attendance_api.write_schedule(group_id, op_user_id, schedules)

    def preview(self, schedule: list) -> None:
        """打印排班预览（日志形式）。"""
        logger.info("=" * 60)
        logger.info("排班预览")
        logger.info("=" * 60)
        for s in schedule:
            logger.info(
                "%s | %s | %s | %s",
                s["name"], s["title"], s["date"], s["shift_type"],
            )
        logger.info("=" * 60)
