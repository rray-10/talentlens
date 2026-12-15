# 職缺與負責人 API（P07，只有系統管理員）。負責人：欣芮。
import sqlite3
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.core.deps import CurrentUser, get_db, require_role
from backend.features.jobs import service

router = APIRouter(prefix="/admin/jobs", tags=["jobs"])


class AliasIn(BaseModel):
    source: str = Field(max_length=20)
    platform_title: str = Field(max_length=200)


class JobCreate(BaseModel):
    title: str = Field(max_length=200)
    department_id: Optional[int] = None
    recruiter_id: Optional[int] = None
    hiring_manager_id: Optional[int] = None
    aliases: List[AliasIn] = []


class JobUpdate(BaseModel):
    # 只更新請求中有帶的欄位（exclude_unset）；aliases 帶入時整批取代
    title: Optional[str] = Field(default=None, max_length=200)
    department_id: Optional[int] = None
    recruiter_id: Optional[int] = None
    hiring_manager_id: Optional[int] = None
    aliases: Optional[List[AliasIn]] = None


@router.get("")
def list_jobs(
    _user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"items": service.list_jobs(conn)}


@router.get("/{job_id}/conditions")
def get_job_conditions(
    job_id: int,
    _user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return service.job_conditions(conn, job_id)


@router.get("/{job_id}")
def get_job(
    job_id: int,
    _user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"job": service.get_job(conn, job_id)}


@router.post("", status_code=201)
def create_job(
    body: JobCreate,
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    data = body.model_dump()
    return {"job": service.create_job(conn, user.id, data)}


@router.patch("/{job_id}")
def update_job(
    job_id: int,
    body: JobUpdate,
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    changes = body.model_dump(exclude_unset=True)
    if "aliases" in changes and changes["aliases"] is not None:
        changes["aliases"] = [dict(a) for a in changes["aliases"]]
    return {"job": service.update_job(conn, user.id, job_id, changes)}


@router.post("/{job_id}/close")
def close_job(
    job_id: int,
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"job": service.set_open(conn, user.id, job_id, False)}


@router.post("/{job_id}/open")
def open_job(
    job_id: int,
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"job": service.set_open(conn, user.id, job_id, True)}
