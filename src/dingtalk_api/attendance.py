# -*- coding: utf-8 -*-
"""考勤排班接口：写入排班到钉钉考勤系统（核心），异步封装。"""
from __future__ import annotations

from datetime import datetime

from ..constants import TZ
from .client import DingTalkClient


class AttendanceAPI:
    """考勤排班，直接写入钉钉考勤系统，供后续工资核算。"""

    BASE = "https://oapi.dingtalk.com/topapi"

    def __init__(self, client: DingTalkClient):
        self.client = client

    async def get_groups(self) -> list:
        """获取所有考勤组详情（getsimplegroups，自动翻页）。"""
        url = f"{self.BASE}/attendance/getsimplegroups"
        groups: list = []
        offset = 0
        size = 10
        while True:
            data = await self.client.request(
                "POST", url, json={"offset": offset, "size": size}
            )
            result = data.get("result", {})
            batch = result.get("groups", [])
            groups.extend(batch)
            if not result.get("has_more"):
                break
            offset += size
        return groups

    async def get_shift_list(self, op_user_id: str) -> list:
        """获取企业所有班次（shift/list，自动翻页），返回 [{id, name}]。"""
        url = f"{self.BASE}/attendance/shift/list"
        shifts: list = []
        cursor = 0
        while True:
            data = await self.client.request(
                "POST", url, json={"op_user_id": op_user_id, "cursor": cursor}
            )
            result = data.get("result", {})
            batch = result.get("result", [])
            shifts.extend(batch)
            if not result.get("has_more"):
                break
            cursor = result.get("cursor", 0)
        return shifts

    async def write_schedule(self, group_id: int, op_user_id: str, schedules: list) -> list:
        """写入排班到考勤系统（核心接口，自动分批，单批最多 200 条）。

        schedules 每项结构:
            {"userid": str, "shift_id": int, "work_date": int(ms), "is_rest": bool}
        """
        url = f"{self.BASE}/attendance/group/schedule/async"
        results: list = []
        batch_size = 200
        for i in range(0, len(schedules), batch_size):
            batch = schedules[i:i + batch_size]
            data = await self.client.request(
                "POST",
                url,
                json={"op_user_id": op_user_id, "group_id": group_id, "schedules": batch},
                timeout=30.0,
            )
            results.append(data)
        return results

    async def clear_schedule(self, group_id: int, op_user_id: str, user_ids: list, date: str) -> list:
        """清空指定日期排班（shift_id 传 -2）。"""
        dt = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=TZ)
        timestamp = int(dt.timestamp() * 1000)
        schedules = [{
            "userid": uid,
            "shift_id": -2,
            "work_date": timestamp,
            "is_rest": False,
        } for uid in user_ids]
        return await self.write_schedule(group_id, op_user_id, schedules)
