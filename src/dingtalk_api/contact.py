# -*- coding: utf-8 -*-
"""通讯录接口：搜索部门、获取部门成员。"""
from __future__ import annotations

from .client import DingTalkClient


class ContactAPI:
    """通讯录（部门/成员）查询，异步封装。"""

    BASE = "https://oapi.dingtalk.com/topapi/v2"

    def __init__(self, client: DingTalkClient):
        self.client = client

    async def search_dept(self, query: str) -> list[dict]:
        """按名称搜索部门，返回 [{dept_id, name, parent_id}]。

        钉钉无按名称搜索部门接口，从根部门 dept_id=1 开始 BFS 遍历匹配。
        """
        matches: list[dict] = []
        queue = [1]
        visited: set[int] = set()

        while queue:
            dept_id = queue.pop(0)
            if dept_id in visited:
                continue
            visited.add(dept_id)

            data = await self.client.request(
                "POST",
                f"{self.BASE}/department/listsub",
                json={"dept_id": dept_id},
            )
            for d in data.get("result") or []:
                name = d.get("name", "")
                if query in name or name in query:
                    matches.append({
                        "dept_id": d.get("dept_id"),
                        "name": name,
                        "parent_id": d.get("parent_id"),
                    })
                queue.append(d.get("dept_id"))

        return matches

    async def get_dept_members(self, dept_id: int) -> list[dict]:
        """获取指定部门所有成员（自动翻页），返回含 user_id/name/title 的列表。"""
        url = f"{self.BASE}/user/list"
        members: list[dict] = []
        cursor = 0

        while True:
            data = await self.client.request(
                "POST",
                url,
                json={"dept_id": dept_id, "cursor": cursor, "size": 100},
            )
            result = data.get("result", {})
            batch = result.get("list", [])
            if not batch:
                break
            members.extend([{
                "user_id": m.get("userid"),
                "name": m.get("name", ""),
                "title": m.get("title", ""),
            } for m in batch])
            if not result.get("has_more"):
                break
            cursor += len(batch)

        return members
