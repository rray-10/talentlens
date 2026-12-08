# 帳號管理 API（P06，只有系統管理員）。新密碼只在回應中出現一次，回應標記為不可快取。
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from backend.core.deps import CurrentUser, get_db, require_role
from backend.features.accounts import service

router = APIRouter(prefix="/admin/accounts", tags=["accounts"])


class AccountCreate(BaseModel):
    name: str = Field(max_length=200)
    email: str = Field(max_length=300)
    role: str = Field(max_length=20)
    department_id: Optional[int] = None  # 用人主管必填，其他角色忽略


class AccountUpdate(BaseModel):
    # 只更新請求中有帶的欄位（exclude_unset）
    name: Optional[str] = Field(default=None, max_length=200)
    email: Optional[str] = Field(default=None, max_length=300)
    role: Optional[str] = Field(default=None, max_length=20)
    department_id: Optional[int] = None


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get("")
def list_accounts(
    actor: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"items": service.list_accounts(conn)}


@router.post("", status_code=201)
def create_account(
    body: AccountCreate,
    response: Response,
    actor: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    _no_store(response)
    return service.create_account(conn, actor.id, body.name, body.email, body.role, body.department_id)


@router.patch("/{user_id}")
def update_account(
    user_id: int,
    body: AccountUpdate,
    actor: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    changes = body.model_dump(exclude_unset=True)
    return {"user": service.update_account(conn, actor.id, user_id, changes)}


@router.post("/{user_id}/disable")
def disable_account(
    user_id: int,
    actor: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"user": service.set_active(conn, actor.id, user_id, False)}


@router.post("/{user_id}/enable")
def enable_account(
    user_id: int,
    actor: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"user": service.set_active(conn, actor.id, user_id, True)}


@router.post("/{user_id}/reset-password")
def reset_password(
    user_id: int,
    response: Response,
    actor: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    _no_store(response)
    return service.reset_password(conn, actor.id, user_id)


@router.post("/{user_id}/unlock")
def unlock_account(
    user_id: int,
    actor: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"user": service.unlock(conn, actor.id, user_id)}
