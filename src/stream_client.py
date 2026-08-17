# -*- coding: utf-8 -*-
"""钉钉 Stream 模式事件客户端：替代 HTTP 事件订阅回调。

Stream 模式下钉钉服务端主动建立长连接推送事件（已自动加解密），
无需公网 IP、回调地址、token / aes_key 配置，仅需 AppKey/AppSecret，
并在钉钉开放平台将该应用的事件订阅方式切换为 Stream 模式。
"""
from __future__ import annotations

import logging
import time
from collections import OrderedDict

import dingtalk_stream
from dingtalk_stream import AckMessage, EventHandler, EventMessage

logger = logging.getLogger("scheduling.stream")

# 触发排班的事件类型（钉钉开放平台真实事件码，已按 Stream 模式订阅）
TRIGGER_EVENT_TYPES = (
    "flash_minutes_open_event",  # 闪记状态变更开放事件（带 conferenceId）
    "minutes_task_status_change",  # 闪记任务状态变更事件（实测会议听记完成后推送）
    "minutes_task_finished",
    "meeting_status_change",
)

# 同一会议去重冷却时间（秒）：状态变更会连续推送多次，避免重复排班
_DEDUP_WINDOW_SECONDS = 300
# 去重缓存上限，防止长期运行内存无界增长
_MAX_DEDUP_ENTRIES = 10000


def _extract_task_id(event: EventMessage) -> str:
    """从事件体中提取会议 ID（conferenceId），兼容不同事件字段命名。"""
    data = event.data or {}
    conf = data.get("openConfModel") or {}
    return (
        conf.get("conferenceId")
        or data.get("conferenceId")
        or data.get("meeting_id")
        or data.get("meetingId")
    ) or ""


class SchedulingEventHandler(EventHandler):
    """处理钉钉推送的会议/听记事件，触发排班流程。"""

    def __init__(self, trigger_cb):
        super().__init__()
        # trigger_cb: 同步回调，负责调度排班任务（如 scheduler.submit）
        self._trigger_cb = trigger_cb
        self._last: "OrderedDict[str, float]" = OrderedDict()

    def _is_duplicate(self, task_id: str, now: float) -> bool:
        """判断是否重复事件，并维护有界去重缓存。"""
        last = self._last.get(task_id)
        if last is not None and now - last < _DEDUP_WINDOW_SECONDS:
            return True
        self._last[task_id] = now
        self._last.move_to_end(task_id)
        # 淘汰最旧条目，控制内存占用
        while len(self._last) > _MAX_DEDUP_ENTRIES:
            self._last.popitem(last=False)
        return False

    async def process(self, event: EventMessage):
        event_type = event.headers.event_type or ""
        logger.info("收到事件: type=%s topic=%s data=%s", event_type, event.headers.topic, event.data)

        if event_type in TRIGGER_EVENT_TYPES:
            task_id = _extract_task_id(event)
            if task_id:
                now = time.monotonic()
                if self._is_duplicate(task_id, now):
                    logger.info("事件去重跳过: type=%s task_id=%s", event_type, task_id)
                    return AckMessage.STATUS_OK, "OK"
                logger.info("事件触发排班: type=%s task_id=%s", event_type, task_id)
                self._trigger_cb(task_id)
            else:
                logger.warning("事件缺少 taskId，无法触发排班: %s", event.data)
        else:
            logger.debug("忽略非排班事件: %s", event_type)

        return AckMessage.STATUS_OK, "OK"


def build_stream_client(app_key: str, app_secret: str, trigger_cb):
    """构建并注册事件处理器的 Stream 客户端。"""
    client = dingtalk_stream.DingTalkStreamClient(
        dingtalk_stream.Credential(app_key, app_secret)
    )
    client.register_all_event_handler(SchedulingEventHandler(trigger_cb))
    return client
