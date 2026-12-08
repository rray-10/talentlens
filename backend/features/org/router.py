# 組別管理 API（僅系統管理員）
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.core.deps import CurrentUser, get_db, require_role
from backend.features.org import service

router = APIRouter(prefix="/admin/teams", tags=["teams"])


class TeamCreate(BaseModel):
    name: str = Field(max_length=200)
    department_id: Optional[int] = None


class TeamUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=200)
    department_id: Optional[int] = None


@router.get("")
def list_teams(
    _user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"items": service.list_teams(conn)}


@router.post("", status_code=201)
def create_team(
    body: TeamCreate,
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"team": service.create_team(conn, user.id, body.name, body.department_id)}


@router.patch("/{team_id}")
def update_team(
    team_id: int,
    body: TeamUpdate,
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"team": service.update_team(conn, user.id, team_id, body.model_dump(exclude_unset=True))}


@router.post("/{team_id}/disable")
def disable_team(
    team_id: int,
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"team": service.set_active(conn, user.id, team_id, False)}


@router.post("/{team_id}/enable")
def enable_team(
    team_id: int,
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"team": service.set_active(conn, user.id, team_id, True)}
