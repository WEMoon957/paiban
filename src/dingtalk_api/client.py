# -*- coding: utf-8 -*-
"""钉钉 API 基础客户端：统一 access_token 管理、重试、超时、错误归一。

生产要点：
- 全程异步（httpx），不阻塞事件循环（Stream 长连接心跳依赖同一事件循环）；
- 网络错误 / 5xx / 限流(errcode=88) / token 失效(40014/40001) 自动指数退避重试；
- token 单飞（single-flight）刷新，避免并发请求重复获取 token；
- 错误统一归一为 DingTalkAPIError。
"""
from __future__ import annotations

import asyncio
import logging
import random
import time

import httpx

logger = logging.getLogger("scheduling.api")

# 钉钉错误码
_TOKEN_INVALID_CODES = {40001, 40014}
_RATE_LIMIT_CODE = 88
# 可重试的 HTTP 状态码
_RETRYABLE_HTTP_STATUS = {429, 500, 502, 503, 504}


class DingTalkAPIError(RuntimeError):
    """钉钉接口调用失败（网络或业务错误）。"""

    def __init__(self, message: str, errcode=None):
        self.errcode = errcode
        super().__init__(message)


class DingTalkClient:
    """管理 access_token 并执行带重试的异步 HTTP 请求。"""

    BASE = "https://oapi.dingtalk.com"

    def __init__(
        self,
        app_key: str,
        app_secret: str,
        *,
        timeout: float = 10.0,
        max_retries: int = 3,
        http: httpx.AsyncClient | None = None,
    ):
        if not app_key or not app_secret:
            raise DingTalkAPIError("app_key / app_secret 不能为空")
        self.app_key = app_key
        self.app_secret = app_secret
        self._timeout = timeout
        self._max_retries = max(0, max_retries)

        self._token: str | None = None
        self._token_expires_at = 0.0
        self._token_lock = asyncio.Lock()

        self._http = http
        self._owns_http = http is None

    # ---------- HTTP 会话 ----------
    @property
    def http(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout),
                limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
            )
        return self._http

    async def close(self) -> None:
        if self._owns_http and self._http is not None:
            await self._http.aclose()
            self._http = None

    # ---------- token ----------
    async def get_token(self) -> str:
        """获取 access_token，提前 300 秒刷新，并做 single-flight。"""
        async with self._token_lock:
            if self._token and time.time() < self._token_expires_at - 300:
                return self._token
            data = await self.request(
                "GET",
                f"{self.BASE}/gettoken",
                params={"appkey": self.app_key, "appsecret": self.app_secret},
                use_access_token=False,
            )
            self._token = data["access_token"]
            self._token_expires_at = time.time() + int(data.get("expires_in", 7200))
            return self._token

    # ---------- 旧版 API（oapi.dingtalk.com，errcode 数字错误码） ----------
    async def request(
        self,
        method: str,
        url: str,
        *,
        params: dict | None = None,
        json: dict | None = None,
        headers: dict | None = None,
        use_access_token: bool = True,
        timeout: float | None = None,
    ) -> dict:
        last_err: Exception | None = None
        for attempt in range(self._max_retries + 1):
            req_params = dict(params or {})
            req_headers = dict(headers or {})
            if use_access_token:
                req_params["access_token"] = await self.get_token()

            resp = await self._do_request(method, url, req_params, json, req_headers, timeout)
            if resp is None:
                # 网络错误已在 _do_request 内退避，继续下一轮
                last_err = DingTalkAPIError("网络请求失败（已退避重试）")
                continue

            if resp.status_code in _RETRYABLE_HTTP_STATUS and attempt < self._max_retries:
                last_err = DingTalkAPIError(f"HTTP {resp.status_code}")
                logger.warning("HTTP %d 退避重试(第%d次): %s", resp.status_code, attempt + 1, url)
                await self._backoff(attempt)
                continue

            try:
                data = resp.json()
            except ValueError as exc:
                raise DingTalkAPIError(
                    f"响应非JSON: {method} {url} status={resp.status_code} "
                    f"body={resp.text[:200]}"
                ) from exc

            errcode = data.get("errcode")
            if errcode in (None, 0):
                return data

            # token 失效：清缓存后重试（下次 get_token 会刷新）
            if use_access_token and errcode in _TOKEN_INVALID_CODES and attempt < self._max_retries:
                logger.warning("token 失效(%s)，刷新后重试", errcode)
                self._token = None
                await self._backoff(attempt)
                continue

            if errcode == _RATE_LIMIT_CODE and attempt < self._max_retries:
                logger.warning("触发限流(88)，退避后重试")
                await self._backoff(attempt, rate_limited=True)
                continue

            raise DingTalkAPIError(
                f"钉钉接口失败: {method} {url} errcode={errcode} errmsg={data.get('errmsg')}",
                errcode=errcode,
            )

        raise DingTalkAPIError(f"请求多次失败: {method} {url}: {last_err}")

    # ---------- 新版 API（api.dingtalk.com，字符串 code 错误码） ----------
    async def request_v1(
        self,
        method: str,
        url: str,
        *,
        params: dict | None = None,
        headers: dict | None = None,
        timeout: float | None = None,
    ) -> dict:
        req_headers = dict(headers or {})
        req_headers["x-acs-dingtalk-access-token"] = await self.get_token()
        last_err: Exception | None = None
        for attempt in range(self._max_retries + 1):
            resp = await self._do_request(method, url, params, None, req_headers, timeout)
            if resp is None:
                last_err = DingTalkAPIError("网络请求失败（已退避重试）")
                continue
            if resp.status_code in _RETRYABLE_HTTP_STATUS and attempt < self._max_retries:
                last_err = DingTalkAPIError(f"HTTP {resp.status_code}")
                await self._backoff(attempt)
                continue
            try:
                data = resp.json()
            except ValueError as exc:
                raise DingTalkAPIError(
                    f"响应非JSON: {method} {url} status={resp.status_code} "
                    f"body={resp.text[:200]}"
                ) from exc
            code = data.get("code")
            if not code:
                return data
            raise DingTalkAPIError(
                f"钉钉接口失败: {method} {url} code={code} message={data.get('message')}",
                errcode=code,
            )
        raise DingTalkAPIError(f"请求多次失败: {method} {url}: {last_err}")

    # ---------- 底层请求与退避 ----------
    async def _do_request(
        self,
        method: str,
        url: str,
        params: dict | None,
        json: dict | None,
        headers: dict | None,
        timeout: float | None,
    ) -> httpx.Response | None:
        """执行单次请求；网络层错误记录并退避后返回 None，由上层循环继续。"""
        kwargs = {"method": method, "url": url, "params": params, "json": json, "headers": headers}
        if timeout is not None:
            kwargs["timeout"] = httpx.Timeout(timeout)
        try:
            return await self.http.request(**kwargs)
        except (httpx.TransportError, httpx.TimeoutException) as exc:
            logger.warning("网络请求异常: %s %s: %s", method, url, exc)
            await self._backoff(0)
            return None

    async def _backoff(self, attempt: int, rate_limited: bool = False) -> None:
        base = 5.0 if rate_limited else 1.0
        delay = min(base * (2 ** attempt) + random.uniform(0, 0.5), 30.0)
        await asyncio.sleep(delay)
