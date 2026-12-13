# 存取紀錄寫入（平台層，只有欣芮修改）。只新增，不提供修改與刪除。
# 不得傳入履歷內容或個資欄位；只記誰、何時、做了什麼、對象編號、來源 IP。
import sqlite3
from typing import Optional

from backend.core import clock

ACTIONS = frozenset(
    {
        "login_success", "login_failed", "login_locked",
        "logout", "idle_logout",
        "view_resume", "download_attachment", "export_pdf",
        "archive", "restore", "permanent_delete", "assign_job",
        "account_create", "account_update", "account_disable",
        "password_reset", "unlock",
        "import_emails",
        "job_create", "job_update", "job_open", "job_close",
        "team_create", "team_update", "team_enable", "team_disable",
        # 履歷流程（改版）
        "stage_change", "batch_stage", "batch_close", "match_review", "close",
        "referral_create", "referral_contact", "export_excel",
    }
)


# 保留期限：兩年（ARCHITECTURE.md 第 17.3 節）。超過期限的紀錄才會被清除。
RETENTION_SQL_MODIFIER = "-2 years"


def purge_expired_access_logs(conn: sqlite3.Connection) -> int:
    """刪除超過保留期限的存取紀錄，回傳刪除筆數。資料庫觸發器只允許刪除超過期限的列。"""
    cursor = conn.execute(
        "DELETE FROM access_logs WHERE occurred_at < datetime('now', '+8 hours', ?)",
        (RETENTION_SQL_MODIFIER,),
    )
    conn.commit()
    return cursor.rowcount


def log_access(
    conn: sqlite3.Connection,
    action: str,
    *,
    user_id: Optional[int] = None,
    target_type: Optional[str] = None,
    target_id: Optional[int] = None,
    ip: Optional[str] = None,
) -> None:
    if action not in ACTIONS:
        raise ValueError(f"未登記的存取紀錄動作：{action}")
    conn.execute(
        "INSERT INTO access_logs (occurred_at, action, user_id, target_type, target_id, ip) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (clock.now_str(), action, user_id, target_type, target_id, ip),
    )
