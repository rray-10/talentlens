# 目前使用者與資料範圍（已整合為正式版）
#
# 身分來自 cookie 登入（backend/core/deps.py），不再接受 X-Dev-User-Id 標頭。
# 履歷列表的範圍條件（scope_condition）套在 v_resume_base 系列檢視表上，規則與 core/permissions.py 一致：
#   - admin：全部（含待指派）
#   - recruiter：自己負責職缺的履歷；待指派不在列表內（待指派佇列另有 API）
#   - manager：只有成功轉寄給自己的履歷
from __future__ import annotations

from backend.core.deps import CurrentUser, get_current_user  # noqa: F401  （router 直接依賴這裡）


def scope_condition(user: CurrentUser, alias: str = "v") -> tuple[str, list[object]]:
    """回傳限制「這位使用者看得到哪些履歷」的 SQL 條件，套在 v_resume_base 系列檢視表上。"""
    if user.role == "admin":
        return "1 = 1", []
    if user.role == "recruiter":
        return f"{alias}.recruiter_id = ?", [user.id]
    if user.role == "manager":
        return (
            f"{alias}.id IN (SELECT resume_id FROM v_manager_resumes WHERE manager_id = ?)",
            [user.id],
        )
    return "1 = 0", []
