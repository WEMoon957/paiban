# -*- coding: utf-8 -*-
"""端到端测试：模拟一次门店排班会议，跑通 提取人员 → 生成排班 → 写入考勤。

绕过事件订阅环节（flash_minutes_open_event 未订阅到 conferenceId），
用真实 API 配置 + 模拟转写文本验证完整业务链路。
运行: python scripts/test_e2e.py [--write]
"""
import asyncio
import logging
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import load_config
from src.dingtalk_api import DingTalkClient, ContactAPI, AttendanceAPI
from src.agent import ConfigResolver, StaffExtractor, SchedulePlanner, ScheduleWriter

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("e2e")


class MockMinutesAPI:
    """模拟会议转写：发言人昵称与核算中心成员一致。"""

    def __init__(self, speakers):
        self._speakers = speakers

    async def extract_speakers(self, conference_id, union_id=""):
        logger.info("[模拟转写] conference_id=%s 发言人: %s", conference_id, self._speakers)
        return list(self._speakers)


async def main() -> int:
    cfg = load_config()
    cfg.validate()

    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0)) as http:
        client = DingTalkClient(cfg.app_key, cfg.app_secret, http=http)
        contact_api = ContactAPI(client)
        attendance_api = AttendanceAPI(client)

        # 1. 解析门店配置（真实 API）
        resolver = ConfigResolver(contact_api, attendance_api)
        rt = await resolver.resolve(cfg.store_name)
        logger.info("门店配置: %s", rt)

        # 2. 从真实部门拉取成员（含职务）
        members = await contact_api.get_dept_members(rt["store_dept_id"])
        names = [m["name"] for m in members]
        logger.info("部门成员: %s", names)

        # 3. 模拟会议转写（发言人取部门成员，模拟有人发言）
        mock_minutes = MockMinutesAPI(names)
        extractor = StaffExtractor(mock_minutes, contact_api)
        staff_list = await extractor.extract("mock_conf_001", rt["store_dept_id"])
        logger.info("匹配到人员: %s", staff_list)
        if not staff_list:
            logger.error("未匹配到人员，流程中断")
            return 1

        # 4. 生成排班
        planner = SchedulePlanner(rt["shifts"])
        schedule = planner.plan(staff_list, cfg.schedule_start or "2026-08-15", cfg.schedule_days)

        # 5. 预览（不写入真实考勤，避免污染数据）
        writer = ScheduleWriter(attendance_api)
        writer.preview(schedule)

        # 6. 可选：真正写入考勤（默认关闭）
        if "--write" in sys.argv:
            await writer.write(schedule, group_id=rt["attendance_group_id"], op_user_id=rt["op_user_id"])
            logger.info("已写入考勤系统")
        else:
            logger.info("跳过真实写入（加 --write 参数可写入考勤系统）")

    logger.info("=== 端到端测试通过 ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
