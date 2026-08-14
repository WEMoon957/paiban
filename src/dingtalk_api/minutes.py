# -*- coding: utf-8 -*-
"""AI 听记接口：获取会议记录与发言人"""
import requests


class MinutesAPI:
    """AI 听记（钉钉会议闪记）"""

    def __init__(self, token_manager):
        self.tm = token_manager

    def list_minutes(self, start_time=None, end_time=None) -> list:
        """列出会议听记"""
        token = self.tm.get_token()
        url = "https://api.dingtalk.com/v1.0/minutes/list"
        headers = {"x-acs-dingtalk-access-token": token}
        params = {"maxResults": 100}
        if start_time:
            params["startTime"] = start_time
        if end_time:
            params["endTime"] = end_time

        resp = requests.get(url, headers=headers, params=params, timeout=10).json()
        return resp.get("result", [])

    def get_transcription(self, conference_id: str, union_id: str = "") -> list:
        """获取会议云录制转写文本（自动翻页），返回段落列表。

        接口: GET /v1.0/conference/videoConferences/{conferenceId}/cloudRecords/getTexts
        需「视频会议信息读权限」，paragraphList 每项含 nickName（发言人昵称）。
        """
        token = self.tm.get_token()
        url = f"https://api.dingtalk.com/v1.0/conference/videoConferences/{conference_id}/cloudRecords/getTexts"
        headers = {"x-acs-dingtalk-access-token": token}
        params = {"maxResults": 2000}
        if union_id:
            params["unionId"] = union_id

        all_paragraphs = []
        next_token = None
        while True:
            if next_token is not None:
                params["nextToken"] = next_token
            resp = requests.get(url, headers=headers, params=params, timeout=10).json()
            if isinstance(resp, dict) and resp.get("code"):
                raise RuntimeError(f"获取会议转写失败: {resp}")
            all_paragraphs.extend(resp.get("paragraphList", []))
            if not resp.get("hasMore") or resp.get("nextToken") is None:
                break
            next_token = resp.get("nextToken")
        return all_paragraphs

    def extract_speakers(self, conference_id: str, union_id: str = "") -> list:
        """从会议转写中提取所有发言人昵称（去重）"""
        paragraphs = self.get_transcription(conference_id, union_id)
        speakers = []
        seen = set()
        for p in paragraphs:
            name = (p.get("nickName") or "").strip()
            if not name or name in seen:
                continue
            speakers.append(name)
            seen.add(name)
        return speakers
