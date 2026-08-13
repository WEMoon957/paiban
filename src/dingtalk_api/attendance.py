# -*- coding: utf-8 -*-
"""考勤排班接口：写入排班到钉钉考勤系统（核心）"""
import requests
from datetime import datetime


class AttendanceAPI:
    """考勤排班，直接写入钉钉考勤系统，供后续工资核算"""

    BASE = "https://oapi.dingtalk.com/topapi"

    def __init__(self, token_manager):
        self.tm = token_manager

    def get_groups(self) -> list:
        """
        获取所有考勤组详情（getsimplegroups）。
        返回含 group_id、group_name、owner_user_id、manager_list、selected_class 的列表。
        """
        token = self.tm.get_token()
        url = f"{self.BASE}/attendance/getsimplegroups"

        groups = []
        offset = 0
        size = 10
        while True:
            resp = requests.post(url, params={"access_token": token}, json={
                "offset": offset,
                "size": size,
            }, timeout=10).json()

            if resp.get("errcode") != 0:
                raise RuntimeError(f"获取考勤组失败: {resp}")

            result = resp.get("result", {})
            batch = result.get("groups", [])
            groups.extend(batch)

            if not result.get("has_more"):
                break
            offset += size

        return groups

    def get_shift_list(self, op_user_id: str) -> list:
        """
        获取企业所有班次（shift/list），返回 [{id, name}]。
        单次最多 200 条，自动按 cursor 翻页。
        """
        token = self.tm.get_token()
        url = f"{self.BASE}/attendance/shift/list"

        shifts = []
        cursor = 0
        while True:
            resp = requests.post(url, params={"access_token": token}, json={
                "op_user_id": op_user_id,
                "cursor": cursor,
            }, timeout=10).json()

            if resp.get("errcode") != 0:
                raise RuntimeError(f"获取班次列表失败: {resp}")

            result = resp.get("result", {})
            batch = result.get("result", [])
            shifts.extend(batch)

            if not result.get("has_more"):
                break
            cursor = result.get("cursor", 0)

        return shifts

    def write_schedule(self, group_id: int, op_user_id: str, schedules: list) -> list:
        """
        写入排班到考勤系统（核心接口）
        接口: POST /topapi/attendance/group/schedule/async

        schedules 每项结构:
            {
                "userid": str,
                "shift_id": int,        # 班次ID，休息传1，清空传-2
                "work_date": int,       # 排班日期时间戳（毫秒）
                "is_rest": bool,
            }
        单次最多 200 条，自动分批。
        """
        token = self.tm.get_token()
        url = f"{self.BASE}/attendance/group/schedule/async"

        results = []
        for i in range(0, len(schedules), 200):
            batch = schedules[i:i + 200]
            resp = requests.post(url, params={"access_token": token}, json={
                "op_user_id": op_user_id,
                "group_id": group_id,
                "schedules": batch,
            }, timeout=30).json()

            if resp.get("errcode") != 0:
                raise RuntimeError(
                    f"写入排班失败(第{i // 200 + 1}批): "
                    f"errcode={resp.get('errcode')}, errmsg={resp.get('errmsg')}"
                )
            results.append(resp)

        return results

    def clear_schedule(self, group_id: int, op_user_id: str, user_ids: list, date: str) -> list:
        """清空指定日期排班（shift_id 传 -2）"""
        timestamp = int(datetime.strptime(date, "%Y-%m-%d").timestamp() * 1000)
        schedules = [{
            "userid": uid,
            "shift_id": -2,
            "work_date": timestamp,
            "is_rest": False,
        } for uid in user_ids]
        return self.write_schedule(group_id, op_user_id, schedules)
