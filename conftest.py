# -*- coding: utf-8 -*-
"""pytest 根配置：src 目录加入 sys.path，异步测试自动识别。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
