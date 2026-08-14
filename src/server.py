# -*- coding: utf-8 -*-
"""钉钉排班服务：Stream 事件订阅 → 自动排班 → 写入考勤系统"""
import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import FastAPI

from .config import load_config
from .dingtalk_api import (
    TokenManager,
    ContactAPI,
    MinutesAPI,
    AttendanceAPI,
)
from .agent import (
    StaffExtractor,
    SchedulePlanner,
    ScheduleWriter,
    ConfigResolver,
)
from .stream_client import build_stream_client

# ===== 日志 =====
cfg = load_config()
logging.basicConfig(
    level=getattr(logging, cfg.get("log_level", "INFO"), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("scheduling")

# ===== 模块初始化 =====
token_mgr = TokenManager(cfg["app_key"], cfg["app_secret"])
contact_api = ContactAPI(token_mgr)
minutes_api = MinutesAPI(token_mgr)
attendance_api = AttendanceAPI(token_mgr)
extractor = StaffExtractor(minutes_api, contact_api)
writer = ScheduleWriter(attendance_api)
resolver = ConfigResolver(contact_api, attendance_api)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期：启动时建立 Stream 长连接订阅钉钉事件，关闭时停止。
    Stream 模式无需公网 IP / 回调地址 / token / aes_key。
    """
    stream_task = None
    if cfg.get("app_key") and cfg.get("app_secret"):
        client = build_stream_client(cfg["app_key"], cfg["app_secret"], run_scheduling)
        stream_task = asyncio.create_task(client.start())
        logger.info("Stream 事件订阅客户端已启动")
    else:
        logger.warning("未配置 app_key/app_secret，Stream 事件订阅未启动")
    yield
    if stream_task:
        stream_task.cancel()
        logger.info("Stream 事件订阅客户端已停止")


app = FastAPI(title="钉钉门店排班服务", version="1.1.0", lifespan=lifespan)


@app.get("/health")
async def health():
    """健康检查端点"""
    return {"status": "ok"}


@app.post("/trigger/{conference_id}")
async def manual_trigger(conference_id: str):
    """手动触发排班（传入会议 conferenceId）"""
    asyncio.create_task(run_scheduling(conference_id))
    return {"status": "started", "conference_id": conference_id}


def _resolve_runtime_config() -> dict:
    """
    解析运行时配置：优先用门店名自动解析，回退到手动硬编码的 ID。
    返回: {store_dept_id, attendance_group_id, op_user_id, shifts}
    """
    store_name = cfg.get("store_name")
    if store_name:
        logger.info("通过门店名「%s」自动解析配置...", store_name)
        return resolver.resolve(store_name)

    # 回退：手动配置的 ID 都齐全才可用
    if cfg["store_dept_id"] and cfg["attendance_group_id"] and cfg["op_user_id"]:
        logger.info("使用手动配置的部门/考勤组/操作人 ID")
        return {
            "store_dept_id": cfg["store_dept_id"],
            "attendance_group_id": cfg["attendance_group_id"],
            "op_user_id": cfg["op_user_id"],
            "shifts": cfg["shifts"],
        }

    raise RuntimeError(
        "缺少门店配置：请设置 STORE_NAME（门店名）用于自动解析，"
        "或手动填写 STORE_DEPT_ID / ATTENDANCE_GROUP_ID / OP_USER_ID"
    )


async def run_scheduling(conference_id: str):
    """异步执行完整排班流程"""
    try:
        logger.info("=== 开始排班流程, conference_id=%s ===", conference_id)

        # 1. 等待云录制转写完成（会议结束后转写生成需 1-5 分钟）
        logger.info("等待会议转写完成...")
        await asyncio.sleep(cfg.get("transcribe_wait_seconds", 60))

        # 2. 自动解析门店配置（门店名 → 部门/考勤组/班次/操作人）
        rt = _resolve_runtime_config()

        # 3. 提取参会人员并匹配职务
        staff_list = extractor.extract(conference_id, rt["store_dept_id"])
        if not staff_list:
            logger.warning("未匹配到门店人员，流程结束")
            return
        logger.info("匹配到 %d 名门店人员", len(staff_list))

        # 4. 生成排班（用解析出的班次映射）
        planner = SchedulePlanner(rt["shifts"])
        start_date = cfg.get("schedule_start") or (
            datetime.now() + timedelta(days=1)
        ).strftime("%Y-%m-%d")
        schedule = planner.plan(staff_list, start_date, cfg["schedule_days"])
        writer.preview(schedule)

        # 5. 写入考勤系统
        writer.write(
            schedule,
            group_id=rt["attendance_group_id"],
            op_user_id=rt["op_user_id"],
        )

        logger.info("=== 排班流程完成 ===")

    except Exception as e:  # noqa: BLE001
        logger.error("排班流程失败: %s", e, exc_info=True)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.server:app",
        host="0.0.0.0",
        port=8080,
        workers=1,
        graceful_timeout=15,
    )
