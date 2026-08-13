# -*- coding: utf-8 -*-
"""通讯录接口：获取门店部门成员（姓名 + 职务）"""
import requests


class ContactAPI:
    BASE = "https://oapi.dingtalk.com/topapi/v2"

    def __init__(self, token_manager):
        self.tm = token_manager

    def search_dept(self, query: str) -> list:
        """按名称搜索部门，返回 [{dept_id, name, parent_id}]"""
        token = self.tm.get_token()
        url = f"{self.BASE}/department/search"
        resp = requests.post(url, params={"access_token": token}, json={
            "query": query,
        }, timeout=10).json()

        if resp.get("errcode") != 0:
            raise RuntimeError(f"搜索部门失败: {resp}")

        return [{
            "dept_id": d.get("dept_id"),
            "name": d.get("name", ""),
            "parent_id": d.get("parent_id"),
        } for d in resp.get("result", [])]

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
