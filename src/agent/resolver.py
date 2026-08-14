# -*- coding: utf-8 -*-
"""配置自动解析器：根据门店名自动解析部门ID、考勤组ID、班次ID、操作人ID

用户只需在会议纪要 / 配置中给出门店名，程序通过钉钉 API 自动解析：
  store_name ──┬─> 部门搜索    → store_dept_id
               ├─> 考勤组列表   → attendance_group_id + op_user_id
               └─> 考勤组班次   → shifts (早班/晚班/全天班/休息)
"""
import logging

logger = logging.getLogger(__name__)


class ConfigResolver:
    """根据门店名自动解析门店相关的钉钉配置 ID"""

    def __init__(self, contact_api, attendance_api):
        self.contact_api = contact_api
        self.attendance_api = attendance_api

    def resolve(self, store_name: str) -> dict:
        """
        根据门店名解析全部配置，返回:
        {
            "store_dept_id": int,
            "attendance_group_id": int,
            "op_user_id": str,
            "shifts": {"早班": {"shift_id": int}, ...},
        }
        """
        store_name = (store_name or "").strip()
        if not store_name:
            raise ValueError("未提供门店名，无法自动解析配置")

        # 1. 搜索部门
        dept_id = self._resolve_dept(store_name)

        # 2. 匹配考勤组（含操作人和班次）
        group_id, op_user_id, group_shifts = self._resolve_group(store_name)

        # 3. 构建班次映射
        shifts = self._build_shifts(group_shifts, op_user_id)

        return {
            "store_dept_id": dept_id,
            "attendance_group_id": group_id,
            "op_user_id": op_user_id,
            "shifts": shifts,
        }

    def _resolve_dept(self, store_name: str) -> int:
        """按门店名搜索部门，返回 dept_id"""
        depts = self.contact_api.search_dept(store_name)
        if not depts:
            raise RuntimeError(f"未找到名为「{store_name}」的部门，请检查钉钉通讯录")

        # 优先完全匹配，否则取第一个
        exact = [d for d in depts if d["name"] == store_name]
        target = exact[0] if exact else depts[0]
        logger.info("解析到部门: %s → dept_id=%s", target["name"], target["dept_id"])
        return target["dept_id"]

    def _resolve_group(self, store_name: str):
        """匹配考勤组，返回 (group_id, op_user_id, selected_class)"""
        groups = self.attendance_api.get_groups()
        if not groups:
            raise RuntimeError("未找到任何考勤组")

        # 优先 group_name 包含门店名，其次门店名包含 group_name
        matched = [
            g for g in groups
            if store_name in (g.get("group_name") or "")
            or (g.get("group_name") or "") in store_name
        ]

        # 名称匹配失败时，若只有一个考勤组则直接采用（小企业/单考勤组场景）
        if not matched and len(groups) == 1:
            logger.info("门店名未匹配考勤组，采用唯一考勤组: %s", groups[0].get("group_name"))
            matched = groups

        if not matched:
            names = [g.get("group_name") for g in groups]
            raise RuntimeError(
                f"未找到与门店「{store_name}」匹配的考勤组，"
                f"现有考勤组: {names}。请确保已创建排班制考勤组"
            )

        group = matched[0]
        group_id = group.get("group_id")
        op_user_id = self._pick_operator(group)

        # 考勤组自带的班次（selected_class 含 class_id + class_name）
        selected_class = group.get("selected_class") or []
        logger.info(
            "解析到考勤组: %s → group_id=%s, op_user_id=%s, 班次数=%d",
            group.get("group_name"), group_id, op_user_id, len(selected_class),
        )
        return group_id, op_user_id, selected_class

    @staticmethod
    def _pick_operator(group: dict) -> str:
        """从考勤组提取操作人 userId"""
        manager_list = group.get("manager_list") or []
        if manager_list:
            return manager_list[0]
        owner = group.get("owner_user_id")
        if owner:
            return owner
        raise RuntimeError(
            f"考勤组「{group.get('group_name')}」未配置管理员，"
            f"请指定一个 op_user_id"
        )

    def _build_shifts(self, group_shifts: list, op_user_id: str) -> dict:
        """
        构建排班引擎需要的班次映射。
        优先从考勤组 selected_class 提取，缺失时回退到全量班次列表。
        """
        # 收集候选班次: {name: class_id}
        candidates = {}
        for s in group_shifts:
            cid = s.get("class_id")
            name = s.get("class_name") or ""
            if cid and name:
                candidates[name] = cid

        # 若考勤组未返回班次，回退到全量班次列表
        if not candidates:
            all_shifts = self.attendance_api.get_shift_list(op_user_id)
            candidates = {
                s.get("name"): s.get("id")
                for s in all_shifts
                if s.get("name") and s.get("id")
            }

        shifts = {
            "早班": {"shift_id": self._match_shift(candidates, "早")},
            "晚班": {"shift_id": self._match_shift(candidates, "晚")},
            "全天班": {"shift_id": self._match_shift(candidates, "全天", "全")},
            "休息": {"shift_id": 1, "is_rest": True},
        }
        logger.info("班次映射: %s", {k: v.get("shift_id") for k, v in shifts.items()})
        return shifts

    @staticmethod
    def _match_shift(candidates: dict, *keywords: str) -> int:
        """按关键词匹配班次 ID；匹配不到且仅一个班次时回退到唯一班次"""
        for name, cid in candidates.items():
            if any(kw in name for kw in keywords):
                return cid
        if len(candidates) == 1:
            cid = next(iter(candidates.values()))
            logger.info("未匹配「%s」班次，回退到唯一班次 id=%s", keywords[0], cid)
            return cid
        raise RuntimeError(
            f"未找到匹配「{keywords[0]}」的班次，现有班次: {list(candidates.keys())}"
        )
