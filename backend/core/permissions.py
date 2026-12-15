# 履歷資料範圍（平台層，只有欣芮修改）
# 所有履歷查詢（列表、搜尋、詳情、統計、附件）都要套用這裡的條件，不得自行寫 WHERE 繞過。
# 範圍依「目前」的職缺負責人與轉寄紀錄計算，不寫進 Session，因此更換負責人後立即生效。
import sqlite3
from typing import List, Tuple

from backend.core.deps import CurrentUser


def resume_scope(user: CurrentUser, alias: str = "r") -> Tuple[str, List[object]]:
    """回傳 (SQL 條件, 參數)。alias 為 resumes 表的別名。"""
    if user.role == "admin":
        return "1 = 1", []
    if user.role == "recruiter":
        # 未分類履歷（job_id 為 NULL）自然不符合，招募專員看不到
        return (
            f"{alias}.job_id IN (SELECT id FROM jobs WHERE recruiter_id = ?)",
            [user.id],
        )
    if user.role == "manager":
        # 用人主管：自己是用人主管的職缺的履歷（唯讀）。未分類（job_id 為 NULL）不符合。
        return (
            f"{alias}.job_id IN (SELECT id FROM jobs WHERE hiring_manager_id = ?)",
            [user.id],
        )
    return "0 = 1", []  # 未知角色不給任何資料


def can_access_resume(conn: sqlite3.Connection, user: CurrentUser, resume_id: int) -> bool:
    condition, params = resume_scope(user)
    row = conn.execute(
        f"SELECT 1 FROM resumes r WHERE r.id = ? AND ({condition})",
        [resume_id, *params],
    ).fetchone()
    return row is not None


PENDING_ROLES = ("admin", "recruiter")


def resume_visible(conn: sqlite3.Connection, user: CurrentUser, resume_id: int) -> bool:
    """單筆履歷是否可見。待指派（尚未對應職缺）的履歷只給人資（系統管理員、招募專員）；
    其他履歷依 resume_scope。"""
    row = conn.execute("SELECT job_id FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if row is None:
        return False
    if row["job_id"] is None:
        return user.role in PENDING_ROLES
    return can_access_resume(conn, user, resume_id)
