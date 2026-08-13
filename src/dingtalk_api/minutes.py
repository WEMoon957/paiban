# -*- coding: utf-8 -*-
"""AI 听记接口：获取会议记录与发言人"""
import requests


class MinutesAPI:
    """AI 听记（钉钉会议记录）"""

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

    def get_transcription(self, task_id: str) -> list:
        """获取转写原文（自动翻页），返回段落列表"""
        token = self.tm.get_token()
        url = f"https://api.dingtalk.com/v1.0/minutes/{task_id}/transcription"
        headers = {"x-acs-dingtalk-access-token": token}

        all_paragraphs = []
        next_token = None
        while True:
            params = {"maxResults": 50}
            if next_token:
                params["nextToken"] = next_token
            resp = requests.get(url, headers=headers, params=params, timeout=10).json()
            all_paragraphs.extend(resp.get("paragraphs", []))
            next_token = resp.get("nextToken")
            if not next_token:
                break
        return all_paragraphs

    def extract_speakers(self, task_id: str) -> list:
        """从转写中提取所有已识别发言人姓名（去重、排除匿名编号）"""
        paragraphs = self.get_transcription(task_id)
        speakers = []
        seen = set()
        for p in paragraphs:
            name = (p.get("speakerName") or "").strip()
            if not name or name in seen:
                continue
            if name.startswith("发言人"):
                continue
            speakers.append(name)
            seen.add(name)
        return speakers
