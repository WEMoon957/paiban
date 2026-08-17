# -*- coding: utf-8 -*-
"""钉钉排班服务：Stream 事件订阅 → 自动排班 → 写入考勤系统（生产版）。

生产特性：
- Stream 长连接与排班任务共用事件循环，全程异步不阻塞；
- 排班任务并发受限（信号量），任务被追踪，关闭时优雅等待/取消；
- 手动触发接口支持令牌鉴权与入参校验；
- 启动时校验配置，缺失即报错。
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request

from .config import Settings, load_config
from .constants import TZ
from .logging_setup import setup_logging
from .dingtalk_api import DingTalkClient, ContactAPI, MinutesAPI, AttendanceAPI
from .agent import StaffExtractor, SchedulePlanner, ScheduleWriter, ConfigResolver
from .stream_client import build_stream_client

cfg: Settings = load_config()
setup_logging(cfg.log_level)
logger = logging.getLogger("scheduling")

VERSION = "2.0.0"


class Scheduler:
    """排班执行器：并发控制 + 任务追踪 + 统一异常处理。"""

    def __init__(self, cfg: Settings, extractor, writer, resolver):
        self.cfg = cfg
        self.extractor = extractor
        self.writer = writer
        self.resolver = resolver
        self._semaphore = asyncio.Semaphore(cfg.max_concurrent_schedules)
        self._tasks: set[asyncio.Task] = set()

    @property
    def active_tasks(self) -> int:
        return len(self._tasks)

    def submit(self, conference_id: str) -> asyncio.Task:
        """提交排班任务（非阻塞），返回任务对象。"""
        task = asyncio.create_task(self._run(conference_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def shutdown(self) -> None:
        """优雅关停：取消所有在途任务并等待回收。"""
        for t in list(self._tasks):
            t.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _run(self, conference_id: str) -> None:
        async with self._semaphore:
            await self._schedule(conference_id)

    async def _schedule(self, conference_id: str) -> None:
        try:
            logger.info("=== 开始排班流程, conference_id=%s ===", conference_id)

            # 1. 等待云录制转写完成（会议结束后转写生成需 1-5 分钟）
            logger.info("等待会议转写完成...")
            await asyncio.sleep(self.cfg.transcribe_wait_seconds)

            # 2. 自动解析门店配置（门店名 → 部门/考勤组/班次/操作人）
            rt = await self._resolve_runtime_config()

            # 3. 提取参会人员并匹配职务
            staff_list = await self.extractor.extract(conference_id, rt["store_dept_id"])
            if not staff_list:
                logger.warning("未匹配到门店人员，流程结束")
                return
            logger.info("匹配到 %d 名门店人员", len(staff_list))

            # 4. 生成排班（用解析出的班次映射）
            planner = SchedulePlanner(rt["shifts"])
            start_date = self.cfg.schedule_start or (
                datetime.now(TZ) + timedelta(days=1)
            ).strftime("%Y-%m-%d")
            schedule = planner.plan(staff_list, start_date, self.cfg.schedule_days)
            self.writer.preview(schedule)

            # 5. 写入考勤系统
            await self.writer.write(
                schedule,
                group_id=rt["attendance_group_id"],
                op_user_id=rt["op_user_id"],
            )

            logger.info("=== 排班流程完成 ===")

        except asyncio.CancelledError:
            logger.warning("排班任务被取消: %s", conference_id)
            raise
        except Exception as e:  # noqa: BLE001
            logger.error("排班流程失败: %s", e, exc_info=True)

    async def _resolve_runtime_config(self) -> dict:
        """解析运行时配置：优先用门店名自动解析，回退到手动 ID。"""
        if self.cfg.store_name:
            logger.info("通过门店名「%s」自动解析配置...", self.cfg.store_name)
            return await self.resolver.resolve(self.cfg.store_name)

        if self.cfg.store_dept_id and self.cfg.attendance_group_id and self.cfg.op_user_id:
            logger.info("使用手动配置的部门/考勤组/操作人 ID")
            return {
                "store_dept_id": self.cfg.store_dept_id,
                "attendance_group_id": self.cfg.attendance_group_id,
                "op_user_id": self.cfg.op_user_id,
                "shifts": self.cfg.shifts,
            }

        raise RuntimeError(
            "缺少门店配置：请设置 STORE_NAME（门店名）用于自动解析，"
            "或手动填写 STORE_DEPT_ID / ATTENDANCE_GROUP_ID / OP_USER_ID"
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时建立 Stream 长连接，关闭时优雅关停。"""
    # 校验配置（缺失即启动失败，避免运行时才发现）
    cfg.validate()

    http = httpx.AsyncClient(
        timeout=httpx.Timeout(10.0),
        limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
    )
    client = DingTalkClient(cfg.app_key, cfg.app_secret, http=http)

    scheduler = Scheduler(
        cfg,
        StaffExtractor(MinutesAPI(client), ContactAPI(client)),
        ScheduleWriter(AttendanceAPI(client)),
        ConfigResolver(ContactAPI(client), AttendanceAPI(client)),
    )
    app.state.scheduler = scheduler
    app.state.client = client

    stream_task: Optional[asyncio.Task] = None
    if cfg.stream_enabled:
        stream_task = asyncio.create_task(
            build_stream_client(cfg.app_key, cfg.app_secret, scheduler.submit).start()
        )
        logger.info("Stream 事件订阅客户端已启动")
    else:
        logger.warning("未配置 app_key/app_secret，Stream 事件订阅未启动")

    yield

    # 优雅关停：先停事件订阅，再取消在途排班任务，最后关闭 HTTP 连接池
    if stream_task:
        stream_task.cancel()
        try:
            await stream_task
        except (asyncio.CancelledError, Exception):
            pass
        logger.info("Stream 事件订阅客户端已停止")
    await scheduler.shutdown()
    await http.aclose()
    logger.info("服务已优雅关停")


app = FastAPI(title="钉钉门店排班服务", version=VERSION, lifespan=lifespan)


@app.get("/health")
async def health(request: Request):
    """健康检查端点。"""
    scheduler: Scheduler = request.app.state.scheduler
    return {
        "status": "ok",
        "version": VERSION,
        "stream_enabled": cfg.stream_enabled,
        "active_tasks": scheduler.active_tasks,
    }


async def _verify_api_token(authorization: Optional[str] = Header(default=None)) -> None:
    """手动触发接口鉴权：未配置 API_TOKEN 则放行（仅限内网），否则校验 Bearer 令牌。"""
    if not cfg.api_token:
        return
    expected = f"Bearer {cfg.api_token}"
    if not authorization or authorization != expected:
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.post("/trigger/{conference_id}", dependencies=[Depends(_verify_api_token)])
async def manual_trigger(conference_id: str, request: Request):
    """手动触发排班（传入会议 conferenceId）。"""
    if not conference_id or len(conference_id) > 128:
        raise HTTPException(status_code=400, detail="无效的 conference_id")
    scheduler: Scheduler = request.app.state.scheduler
    scheduler.submit(conference_id)
    return {"status": "started", "conference_id": conference_id}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.server:app",
        host="0.0.0.0",
        port=8080,
        workers=1,
        graceful_timeout=15,
    )
