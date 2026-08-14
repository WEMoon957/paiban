# -*- coding: utf-8 -*-
"""通讯录接口：获取门店部门成员（姓名 + 职务）"""
import requests


class ContactAPI:
    BASE = "https://oapi.dingtalk.com/topapi/v2"

    def __init__(self, token_manager):
        self.tm = token_manager

    def search_dept(self, query: str) -> list:
        """按名称搜索部门，返回 [{dept_id, name, parent_id}]

        钉钉无按名称搜索部门的接口，department/listsub 直接返回子部门
        （含 dept_id/name/parent_id），从根部门 BFS 遍历匹配。
        """
        token = self.tm.get_token()
        matches = []
        queue = [1]  # 从根部门 dept_id=1 开始 BFS
        visited = set()

        while queue:
            dept_id = queue.pop(0)
            if dept_id in visited:
                continue
            visited.add(dept_id)

            url = f"{self.BASE}/department/listsub"
            resp = requests.post(url, params={"access_token": token}, json={
                "dept_id": dept_id,
            }, timeout=10).json()
            if resp.get("errcode") != 0:
                raise RuntimeError(f"获取子部门列表失败: {resp}")

            for d in resp.get("result") or []:
                name = d.get("name", "")
                if query in name or name in query:
                    matches.append({
                        "dept_id": d.get("dept_id"),
                        "name": name,
                        "parent_id": d.get("parent_id"),
                    })
                queue.append(d.get("dept_id"))

        return matches

    def get_dept_members(self, dept_id: int) -> list:
        """获取指定部门所有成员，返回含 userId、姓名、职务的列表"""
        token = self.tm.get_token()
        url = f"{self.BASE}/user/list"
        members = []
        cursor = 0

        while True:
            resp = requests.post(url, params={"access_token": token}, json={
                "dept_id": dept_id,
                "cursor": cursor,
                "size": 100,
            }, timeout=10).json()

            if resp.get("errcode") != 0:
                raise RuntimeError(f"获取部门成员失败: {resp}")

            result = resp.get("result", {})
            batch = result.get("list", [])
            if not batch:
                break

            members.extend([{
                "user_id": m.get("userid"),
                "name": m.get("name", ""),
                "title": m.get("title", ""),  # 职务
            } for m in batch])

            if not result.get("has_more"):
                break
            cursor += len(batch)

        return members
