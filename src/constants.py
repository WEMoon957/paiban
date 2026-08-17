# -*- coding: utf-8 -*-
"""全局常量。"""
from zoneinfo import ZoneInfo

# 中国标准时间：钉钉 work_date 时间戳基于北京时间的当日 00:00，
# 统一用显式时区，避免容器 UTC 环境导致排班日期偏移。
TZ = ZoneInfo("Asia/Shanghai")
