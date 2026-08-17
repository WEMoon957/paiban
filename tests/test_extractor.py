# -*- coding: utf-8 -*-
"""人员提取单元测试：发言人昵称与通讯录成员匹配。"""
from src.agent.extractor import StaffExtractor


class FakeMinutes:
    def __init__(self, speakers):
        self._speakers = speakers

    async def extract_speakers(self, conference_id, union_id=""):
        return list(self._speakers)


class FakeContact:
    def __init__(self, members):
        self._members = members

    async def get_dept_members(self, dept_id):
        return list(self._members)


async def test_extract_matches_speakers():
    minutes = FakeMinutes(["张三", "李四", "王五"])
    contact = FakeContact([
        {"user_id": "u1", "name": "张三", "title": "店长"},
        {"user_id": "u2", "name": "李四", "title": "店员"},
    ])
    extractor = StaffExtractor(minutes, contact)
    staff = await extractor.extract("cid", 1)

    assert [s["name"] for s in staff] == ["张三", "李四"]
    assert staff[0]["title"] == "店长"


async def test_extract_no_match_returns_empty():
    minutes = FakeMinutes(["赵六"])
    contact = FakeContact([{"user_id": "u1", "name": "张三", "title": "店长"}])
    extractor = StaffExtractor(minutes, contact)
    staff = await extractor.extract("cid", 1)
    assert staff == []
