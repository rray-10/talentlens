# 目前使用者與資料範圍（暫用版）
#
# 欣芮的登入驗證與權限共用函式完成前，先用這裡頂著，讓履歷 API 可以開發與測試。
# 之後換成正式版時：router 改依賴正式的 get_current_user，scope_condition 改呼叫正式的權限函式，
# 本檔即可刪除；其他履歷程式不需要改。
#
# 開發時取得使用者的方式（只限本機開發）：
#   1. 請求標頭 X-Dev-User-Id: <users.id>（測試與 curl 用）
#   2. 沒有標頭時，讀環境變數 TALENTLENS_DEV_USER_ID（給前端開發用）
from __future__ import annotations

import os
from contextlib import closing
from dataclasses import dataclass

from fastapi import Header, HTTPException

from backend import db

DEV_USER_ENV = "TALENTLENS_DEV_USER_ID"


@dataclass(frozen=True)
class CurrentUser:
    id: int
    name: str
    role: str  # admin | recruiter | manager


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "請先登入"})


def get_current_user(x_dev_user_id: str | None = Header(default=None)) -> CurrentUser:
    raw = x_dev_user_id or os.environ.get(DEV_USER_ENV)
    if raw is None or not raw.strip().isdigit():
        raise _unauthorized()
    with closing(db.get_conn()) as conn:
        row = conn.execute(
            "SELECT id, name, role FROM users WHERE id = ? AND is_active = 1", (int(raw),)
        ).fetchone()
    if row is None:
        raise _unauthorized()
    return CurrentUser(id=row["id"], name=row["name"], role=row["role"])


def scope_condition(user: CurrentUser, alias: str = "v") -> tuple[str, list[object]]:
    """回傳限制「這位使用者看得到哪些履歷」的 SQL 條件，套在 v_resume_base 系列檢視表上。

    - admin：全部（含未分類）
    - recruiter：自己負責職缺的履歷；未分類的 recruiter_id 為 NULL，自然排除
    - manager：只有成功轉寄給自己的履歷
    """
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
