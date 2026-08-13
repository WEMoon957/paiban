# -*- coding: utf-8 -*-
"""钉钉排班服务：事件回调 → 自动排班 → 写入考勤系统"""
import asyncio
import json
import logging
from datetime import datetime, timedelta

from fastapi import FastAPI, Request, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from .config import load_config
from .dingtalk_api import (
    TokenManager,
    ContactAPI,
    MinutesAPI,
    AttendanceAPI,
    DingTalkCrypto,
)
from .agent import (
    StaffExtractor,
    SchedulePlanner,
    ScheduleWriter,
    ConfigResolver,
)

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

# 回调加解密（token / aes_key / app_id 来自钉钉事件订阅配置）
crypto = DingTalkCrypto(
    token=cfg["token"],
    aes_key=cfg["aes_key"],
    app_id=cfg["app_id"],
)

app = FastAPI(title="钉钉门店排班服务", version="1.0.0")


@app.get("/health")
async def health():
    """健康检查端点"""
    return {"status": "ok"}


@app.get("/dingtalk/callback")
async def callback_verify(
    msg_signature: str = Query(default=""),
    timestamp: str = Query(default=""),
    nonce: str = Query(default=""),
    echostr: str = Query(default=""),
):
    """
    钉钉事件订阅 URL 验证（GET 请求）。
    校验签名 → 解密 echostr → 返回明文。
    """
    logger.info("回调验证: timestamp=%s nonce=%s", timestamp, nonce)

    try:
        if not crypto.verify_signature(msg_signature, timestamp, nonce, echostr):
            logger.error("回调验证失败: 签名不匹配")
            return PlainTextResponse("signature verification failed", status_code=400)

        plaintext = crypto.decrypt(echostr)
        return PlainTextResponse(plaintext)
    except Exception as e:  # noqa: BLE001
        logger.error("回调验证异常: %s", e, exc_info=True)
        return PlainTextResponse("verification error", status_code=500)


@app.post("/dingtalk/callback")
async def callback_event(
    request: Request,
    msg_signature: str = Query(default=""),
    timestamp: str = Query(default=""),
    nonce: str = Query(default=""),
):
    """
    钉钉事件回调（POST 请求）。
    校验签名 → 解密消息体 → 解析事件 → 触发排班。
    """
    raw = await request.json()
    encrypt = raw.get("encrypt", "")

    try:
        if not crypto.verify_signature(msg_signature, timestamp, nonce, encrypt):
            logger.error("事件回调: 签名校验失败")
            return PlainTextResponse("signature verification failed", status_code=400)

        # 解密得到明文 JSON 事件
        decrypted = crypto.decrypt(encrypt)
        event = json.loads(decrypted)
    except Exception as e:  # noqa: BLE001
        logger.error("事件回调解密失败: %s", e, exc_info=True)
        return PlainTextResponse("decrypt failed", status_code=500)

    logger.info("收到事件: %s", event)

    event_type = event.get("EventType", "")
    task_id = event.get("taskId") or event.get("meeting_id") or event.get("taskUuid")

    # 会议 / 听记相关事件触发排班
    if event_type in ("meeting_complete", "minutes_completed", "transcription_completed"):
        if task_id:
            asyncio.create_task(run_scheduling(task_id))
        else:
            logger.warning("事件缺少 taskId，无法触发排班")

    # 钉钉要求快速返回加密的 success（可选），此处返回明文即可
    return JSONResponse({"result": "success"})


@app.post("/trigger/{task_id}")
async def manual_trigger(task_id: str):
    """手动触发排班（传入听记 task_id）"""
    asyncio.create_task(run_scheduling(task_id))
    return {"status": "started", "task_id": task_id}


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


async def run_scheduling(task_id: str):
    """异步执行完整排班流程"""
    try:
        logger.info("=== 开始排班流程, task_id=%s ===", task_id)

        # 1. 等待 AI 听记转写完成（会议结束后听记生成需 1-5 分钟）
        logger.info("等待听记转写完成...")
        await asyncio.sleep(cfg.get("transcribe_wait_seconds", 60))

        # 2. 自动解析门店配置（门店名 → 部门/考勤组/班次/操作人）
        rt = _resolve_runtime_config()

        # 3. 提取参会人员并匹配职务
        staff_list = extractor.extract(task_id, rt["store_dept_id"])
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
