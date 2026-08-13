# -*- coding: utf-8 -*-
"""钉钉 access_token 管理"""
import time
import requests


class TokenManager:
    """管理钉钉企业内部应用的 access_token，自动缓存与刷新"""

    def __init__(self, app_key: str, app_secret: str):
        self.app_key = app_key
        self.app_secret = app_secret
        self._token = None
        self._expires_at = 0

    def get_token(self) -> str:
        """获取 access_token，提前 300 秒刷新避免边界失效"""
        if self._token and time.time() < self._expires_at - 300:
            return self._token

        url = "https://oapi.dingtalk.com/gettoken"
        resp = requests.get(url, params={
            "appkey": self.app_key,
            "appsecret": self.app_secret,
        }, timeout=10).json()

        if resp.get("errcode") != 0:
            raise RuntimeError(f"获取 token 失败: {resp}")

        self._token = resp["access_token"]
        self._expires_at = time.time() + resp.get("expires_in", 7200)
        return self._token
