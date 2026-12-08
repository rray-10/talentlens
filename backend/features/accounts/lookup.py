# 下拉選單與收件人清單的查詢 API（負責人：欣芮）
#   GET /api/lookup/departments：固定部門清單，登入者皆可讀（帳號表單的部門選單）
#   GET /api/lookup/teams：啟用中的組別，登入者皆可讀
#   GET /api/lookup/recruiters：啟用中的招募專員，只給系統管理員（職缺表單）
#   GET /api/lookup/jobs：職缺選項，只給 admin、recruiter（待指派的指派彈窗）
#   GET /api/lookup/managers：啟用中的用人主管，只給 admin、recruiter（轉寄勾選清單）
# 用人主管本身不能使用轉寄，因此 manager 讀取此清單回 403。
import sqlite3

from fastapi import APIRouter, Depends

from backend.core.deps import CurrentUser, get_current_user, get_db, require_role
from backend.features.accounts import service
from backend.features.jobs import service as jobs_service

router = APIRouter(prefix="/lookup", tags=["lookup"])


@router.get("/departments")
def departments(
    _user: CurrentUser = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"items": service.list_departments(conn)}


@router.get("/teams")
def teams(
    _user: CurrentUser = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"items": service.list_teams(conn)}


@router.get("/recruiters")
def recruiters(
    _user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"items": service.list_recruiters(conn)}


@router.get("/jobs")
def jobs(
    _user: CurrentUser = Depends(require_role("admin", "recruiter")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"items": jobs_service.list_job_options(conn)}


@router.get("/managers")
def managers(
    _user: CurrentUser = Depends(require_role("admin", "recruiter")),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"items": service.list_active_managers(conn)}
