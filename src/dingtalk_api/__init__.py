# -*- coding: utf-8 -*-
"""钉钉 API 包初始化"""
from .client import DingTalkClient, DingTalkAPIError
from .contact import ContactAPI
from .minutes import MinutesAPI
from .attendance import AttendanceAPI
from .crypto import DingTalkCrypto

__all__ = [
    "DingTalkClient",
    "DingTalkAPIError",
    "ContactAPI",
    "MinutesAPI",
    "AttendanceAPI",
    "DingTalkCrypto",
]
