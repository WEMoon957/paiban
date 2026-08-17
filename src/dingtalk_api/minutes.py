# -*- coding: utf-8 -*-
"""AI 听记接口：获取会议记录与发言人。"""
from __future__ import annotations

from .client import DingTalkClient


class MinutesAPI:
    """AI 听记（钉钉会议闪记），异步封装。"""

    def __init__(self, client: DingTalkClient):
        self.client = client

    async def list_minutes(self, start_time: str | None = None, end_time: str | None = None) -> list:
        """列出会议听记。"""
        params: dict = {"maxResults": 100}
        if start_time:
            params["startTime"] = start_time
        if end_time:
            params["endTime"] = end_time
        data = await self.client.request_v1(
            "GET", "https://api.dingtalk.com/v1.0/minutes/list", params=params
        )
        return data.get("result", [])

    async def get_transcription(self, conference_id: str, union_id: str = "") -> list:
        """获取会议云录制转写文本（自动翻页），返回段落列表。

        接口: GET /v1.0/conference/videoConferences/{conferenceId}/cloudRecords/getTexts
        paragraphList 每项含 nickName（发言人昵称）。
        """
        url = (
            f"https://api.dingtalk.com/v1.0/conference/videoConferences/"
            f"{conference_id}/cloudRecords/getTexts"
        )
        params: dict = {"maxResults": 2000}
        if union_id:
            params["unionId"] = union_id

        all_paragraphs: list = []
        next_token: str | None = None
        while True:
            if next_token is not None:
                params["nextToken"] = next_token
            data = await self.client.request_v1("GET", url, params=params)
            all_paragraphs.extend(data.get("paragraphList", []))
            if not data.get("hasMore") or data.get("nextToken") is None:
                break
            next_token = data.get("nextToken")
        return all_paragraphs

    async def extract_speakers(self, conference_id: str, union_id: str = "") -> list:
        """从会议转写中提取所有发言人昵称（去重、保序）。"""
        paragraphs = await self.get_transcription(conference_id, union_id)
        speakers: list = []
        seen: set = set()
        for p in paragraphs:
            name = (p.get("nickName") or "").strip()
            if not name or name in seen:
                continue
            speakers.append(name)
            seen.add(name)
        return speakers
