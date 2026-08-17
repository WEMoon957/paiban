# -*- coding: utf-8 -*-
"""HTTP 客户端单元测试：token 单飞缓存、业务错误归一、网络重试。"""
import httpx
import pytest

from src.dingtalk_api.client import DingTalkClient, DingTalkAPIError


async def test_token_single_flight_cache():
    calls = {"gettoken": 0}

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/gettoken"):
            calls["gettoken"] += 1
            return httpx.Response(200, json={"errcode": 0, "access_token": "tok123", "expires_in": 7200})
        return httpx.Response(200, json={"errcode": 0, "ok": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DingTalkClient("ak", "as", http=http)
        t1 = await client.get_token()
        t2 = await client.get_token()
        assert t1 == t2 == "tok123"
        assert calls["gettoken"] == 1  # 第二次命中缓存


async def test_business_error_normalized():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"errcode": 88, "errmsg": "rate limit"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DingTalkClient("ak", "as", http=http, max_retries=0)
        with pytest.raises(DingTalkAPIError) as exc_info:
            await client.request("GET", "https://oapi.dingtalk.com/topapi/x")
        assert exc_info.value.errcode == 88


async def test_network_error_retries_then_succeeds():
    attempts = {"n": 0}

    async def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, json={"errcode": 0, "ok": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DingTalkClient("ak", "as", http=http, max_retries=2)
        data = await client.request("GET", "https://oapi.dingtalk.com/topapi/x", use_access_token=False)
        assert data["ok"] is True
        assert attempts["n"] == 2
