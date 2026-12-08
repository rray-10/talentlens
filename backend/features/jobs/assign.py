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
        "WHERE r.job_id IS NULL AND r.archived_at IS NULL "
        "ORDER BY r.received_at DESC, r.id DESC LIMIT 200"
    ).fetchall()
    total = conn.execute(
        "SELECT COUNT(*) FROM resumes WHERE job_id IS NULL AND archived_at IS NULL"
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
        "SELECT id, job_id, archived_at, source, platform_title FROM resumes WHERE id = ?", (resume_id,)
    ).fetchone()
    if resume is None:
        raise ApiError(404, "NOT_FOUND", "找不到此履歷")
    if not resume_visible(conn, user, resume_id):
        raise ApiError(403, "FORBIDDEN", "你沒有權限執行此操作")
    if resume["archived_at"] is not None:
        raise ApiError(409, "RESUME_ARCHIVED", "已封存的履歷不能指派職缺，請先還原")

    job = conn.execute("SELECT id, title FROM jobs WHERE id = ?", (body.job_id,)).fetchone()
    if job is None:
        raise ApiError(400, "JOB_INVALID", "請選擇有效的職缺")

    if resume["job_id"] == body.job_id:
        return {"resume_id": resume_id, "job_id": job["id"], "job_title": job["title"], "changed": False}

    conn.execute(
        "UPDATE resumes SET job_id = ?, job_assigned_by = ?, job_assigned_at = ?, updated_by = ? WHERE id = ?",
        (body.job_id, user.id, clock.now_str(), user.id, resume_id),
    )
    if body.remember_alias and resume["source"] is not None and resume["platform_title"]:
        _remember_alias(conn, body.job_id, resume["source"], resume["platform_title"])
    log_access(conn, "assign_job", user_id=user.id, target_type="resume", target_id=resume_id)
    conn.commit()
    return {"resume_id": resume_id, "job_id": job["id"], "job_title": job["title"], "changed": True}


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
