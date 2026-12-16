# 待指派佇列與指派職缺 API（規則見 ARCHITECTURE.md 第 22.5 節）
#   GET  /api/pending-assignments：待指派履歷（系統管理員、招募專員）
#   POST /api/resumes/{id}/assign-job：指派或改派職缺（系統管理員、招募專員）
# 指派者寫入履歷的 job_assigned_by／job_assigned_at，並由觸發器寫入履歷歷程（事件「指派」）。
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.core import clock
from backend.core.access_log import log_access
from backend.core.deps import CurrentUser, get_db, require_role
from backend.core.errors import ApiError
from backend.core.permissions import resume_visible
from backend.features.jobs.normalize import normalize_title

router = APIRouter(tags=["assignment"])
HR_ROLES = ("admin", "recruiter")


class AssignBody(BaseModel):
    job_id: int
    # 勾選後把履歷的平台原文加入別名表，之後同名信件自動歸入
    remember_alias: bool = False


@router.get("/pending-assignments")
def pending_assignments(
    _user: CurrentUser = Depends(require_role(*HR_ROLES)),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT r.id, r.received_at, r.name, r.source, r.platform_title, r.school, r.major, r.degree, "
        "r.experience_range, r.suggested_job_id, sj.title AS suggested_job_title "
        "FROM resumes r LEFT JOIN jobs sj ON sj.id = r.suggested_job_id "
        "WHERE r.job_id IS NULL AND r.closed_at IS NULL "
        "ORDER BY r.received_at DESC, r.id DESC LIMIT 200"
    ).fetchall()
    total = conn.execute(
        "SELECT COUNT(*) FROM resumes WHERE job_id IS NULL AND closed_at IS NULL"
    ).fetchone()[0]
    items = [
        {
            "id": r["id"],
            "received_at": r["received_at"],
            "name": r["name"],
            "source": r["source"],
            "platform_title": r["platform_title"],
            "school": r["school"],
            "major": r["major"],
            "degree": r["degree"],
            "experience_range": r["experience_range"],
            "suggested_job_id": r["suggested_job_id"],
            "suggested_job_title": r["suggested_job_title"],
        }
        for r in rows
    ]
    return {"total": total, "items": items}


@router.post("/resumes/{resume_id}/assign-job")
def assign_job(
    resume_id: int,
    body: AssignBody,
    user: CurrentUser = Depends(require_role(*HR_ROLES)),
    conn: sqlite3.Connection = Depends(get_db),
):
    resume = conn.execute(
        "SELECT id, job_id, closed_at, source, platform_title FROM resumes WHERE id = ?", (resume_id,)
    ).fetchone()
    if resume is None:
        raise ApiError(404, "NOT_FOUND", "找不到此履歷")
    if not resume_visible(conn, user, resume_id):
        raise ApiError(403, "FORBIDDEN", "你沒有權限執行此操作")
    if resume["closed_at"] is not None:
        raise ApiError(409, "RESUME_CLOSED", "已結案的履歷不能指派職缺，請先還原")

    job = conn.execute("SELECT id, title FROM jobs WHERE id = ?", (body.job_id,)).fetchone()
    if job is None:
        raise ApiError(400, "JOB_INVALID", "請選擇有效的職缺")

    if resume["job_id"] == body.job_id:
        return {"resume_id": resume_id, "job_id": job["id"], "job_title": job["title"], "changed": False}

    # 同一人在該職缺已有履歷：併入既有履歷（與匯入相同），不產生同一人同一職缺的第二筆
    target = _same_person_resume(conn, resume_id, body.job_id)
    if target is not None:
        _merge_into(conn, resume_id, target, user.id)
        from backend.features.resumes.edit import refresh_completeness
        from backend.features.resumes.matching import evaluate_resume

        refresh_completeness(conn, target)
        evaluate_resume(conn, target)
        if body.remember_alias and resume["source"] is not None and resume["platform_title"]:
            _remember_alias(conn, body.job_id, resume["source"], resume["platform_title"])
        log_access(conn, "assign_job", user_id=user.id, target_type="resume", target_id=target)
        conn.commit()
        return {
            "resume_id": target, "job_id": job["id"], "job_title": job["title"], "changed": True,
            "merged_from": resume_id,
        }

    conn.execute(
        "UPDATE resumes SET job_id = ?, job_assigned_by = ?, job_assigned_at = ?, updated_by = ? WHERE id = ?",
        (body.job_id, user.id, clock.now_str(), user.id, resume_id),
    )
    from backend.features.resumes.edit import refresh_completeness
    from backend.features.resumes.matching import evaluate_resume

    refresh_completeness(conn, resume_id)
    evaluate_resume(conn, resume_id)
    if body.remember_alias and resume["source"] is not None and resume["platform_title"]:
        _remember_alias(conn, body.job_id, resume["source"], resume["platform_title"])
    log_access(conn, "assign_job", user_id=user.id, target_type="resume", target_id=resume_id)
    conn.commit()
    return {"resume_id": resume_id, "job_id": job["id"], "job_title": job["title"], "changed": True}


_RESUME_CONTENT = (
    "source platform_title applied_at platform_code referrer name english_name email phone residence "
    "employment_status work_type expected_salary salary_negotiable expected_salary_amount available_date "
    "desired_location available_shifts contact_time school major degree graduation_year other_education "
    "experience_range experience_min_years certificates driving_license links cover_letter autobiography "
    "completeness parse_failed needs_manual_fill"
).split()


def _same_person_resume(conn: sqlite3.Connection, pending_id: int, job_id: int) -> Optional[int]:
    """同一人（Email 或手機相符）在目標職缺已有的履歷（最早那筆）；找不到回傳 None。"""
    person = conn.execute("SELECT email, phone FROM resumes WHERE id = ?", (pending_id,)).fetchone()
    if person is None or (person["email"] is None and person["phone"] is None):
        return None
    row = conn.execute(
        "SELECT id FROM resumes WHERE job_id = ? AND id != ? "
        "AND ((email IS NOT NULL AND email = ?) OR (phone IS NOT NULL AND phone = ?)) ORDER BY id LIMIT 1",
        (job_id, pending_id, person["email"], person["phone"]),
    ).fetchone()
    return int(row["id"]) if row else None


def _merge_into(conn: sqlite3.Connection, source_id: int, target_id: int, operator_id: int) -> None:
    """把 source 的信件、投遞、備註與歷程搬到 target，再刪除 source。
    最終版：source 的最新投遞比 target 的晚，才用 source 的內容取代 target 的內容（與匯入相同的規則）。
    target 已結案時恢復為結案前的配對與流程（同一人重新應徵）。"""
    now = clock.now_str()
    latest_source = conn.execute(
        "SELECT COALESCE(MAX(COALESCE(applied_at, received_at)), '') AS t FROM resume_deliveries WHERE resume_id = ?",
        (source_id,),
    ).fetchone()["t"]
    latest_target = conn.execute(
        "SELECT COALESCE(MAX(COALESCE(applied_at, received_at)), '') AS t FROM resume_deliveries WHERE resume_id = ?",
        (target_id,),
    ).fetchone()["t"]
    if latest_source > latest_target:
        cols_sql = ", ".join(f"{c} = (SELECT {c} FROM resumes WHERE id = ?)" for c in _RESUME_CONTENT)
        conn.execute(f"UPDATE resumes SET {cols_sql} WHERE id = ?", (*[source_id] * len(_RESUME_CONTENT), target_id))
        for table in ("work_experiences", "resume_skills", "resume_languages"):
            conn.execute(f"DELETE FROM {table} WHERE resume_id = ?", (target_id,))
            conn.execute(f"UPDATE {table} SET resume_id = ? WHERE resume_id = ?", (target_id, source_id))
    for table in ("emails", "resume_deliveries", "notes", "status_history"):
        conn.execute(f"UPDATE {table} SET resume_id = ? WHERE resume_id = ?", (target_id, source_id))
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, new_value, note, changed_at)"
        " VALUES (?, '指派', '手動', ?, ?, ?, ?)",
        (target_id, operator_id, str(source_id), f"併入履歷 #{source_id}（同一人同一職缺）", now),
    )
    target = conn.execute("SELECT closed_at, close_reason, pre_close_match_result, pre_close_stage FROM resumes WHERE id = ?",
                          (target_id,)).fetchone()
    if target["closed_at"] is not None:
        conn.execute(
            "UPDATE resumes SET match_result = pre_close_match_result, stage = pre_close_stage, closed_at = NULL,"
            " close_reason = NULL, closed_by = NULL, pre_close_match_result = NULL, pre_close_stage = NULL,"
            " updated_by = ? WHERE id = ?",
            (operator_id, target_id),
        )
        conn.execute(
            "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, note, changed_at)"
            " VALUES (?, '還原', '手動', ?, ?, ?, '重新投遞，恢復結案前的狀態', ?)",
            (target_id, operator_id, target["close_reason"], target["pre_close_stage"], now),
        )
    conn.execute("DELETE FROM resumes WHERE id = ?", (source_id,))


def _remember_alias(conn: sqlite3.Connection, job_id: int, source: str, platform_title: str) -> None:
    title = platform_title.strip()
    existing: Optional[sqlite3.Row] = conn.execute(
        "SELECT a.job_id, j.title FROM job_aliases a JOIN jobs j ON j.id = a.job_id "
        "WHERE a.source = ? AND a.platform_title = ?",
        (source, title),
    ).fetchone()
    if existing is not None:
        if existing["job_id"] == job_id:
            return
        raise ApiError(409, "ALIAS_CONFLICT", f"此名稱已對應到「{existing['title']}」")
    conn.execute(
        "INSERT INTO job_aliases (job_id, source, platform_title, normalized_title) VALUES (?, ?, ?, ?)",
        (job_id, source, title, normalize_title(title)),
    )
