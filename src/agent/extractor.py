# -*- coding: utf-8 -*-
"""Agent: 从会议记录提取参会人员并匹配职务"""
from ..dingtalk_api import MinutesAPI, ContactAPI


class StaffExtractor:
    """从 AI 听记提取参会人员，并匹配通讯录中的职务信息"""

    def __init__(self, minutes_api: MinutesAPI, contact_api: ContactAPI):
        self.minutes_api = minutes_api
        self.contact_api = contact_api

    def extract(self, conference_id: str, dept_id: int) -> list:
        """
        从指定会议转写提取人员，并匹配门店部门中的职务。
        返回: [{"user_id", "name", "title"}, ...]
        """
        # 1. 提取发言人昵称
        speakers = self.minutes_api.extract_speakers(conference_id)

        # 2. 获取门店部门全员（含职务）
        dept_members = self.contact_api.get_dept_members(dept_id)
        member_map = {m["name"]: m for m in dept_members}

        # 3. 匹配
        staff_list = []
        unmatched = []
        for name in speakers:
            if name in member_map:
                staff_list.append(member_map[name])
            else:
                unmatched.append(name)

        if unmatched:
            # 记录未匹配人员，不中断流程
            import logging
            logging.getLogger(__name__).warning("未匹配到门店人员: %s", unmatched)

        return staff_list
