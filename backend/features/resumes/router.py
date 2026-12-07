# 履歷 API（P03 履歷列表、P04 履歷詳情）
from __future__ import annotations

from contextlib import closing
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from backend import db

from . import repo
from .current_user import CurrentUser, get_current_user

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _bad_request(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=400, detail={"code": code, "message": message})


def _parse_date(value: str | None, label: str) -> str | None:
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise _bad_request("INVALID_DATE", f"{label}格式不正確，應為 YYYY-MM-DD") from None


def _parse_job(value: str | None) -> int | str | None:
    if value is None or value == "":
        return None
    if value == repo.UNCLASSIFIED:
        return repo.UNCLASSIFIED
    if value.isdigit():
        return int(value)
    raise _bad_request("INVALID_JOB", "應徵職缺參數不正確")


@router.get("/job-options")
def job_options(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict[str, object]:
    """篩選列「應徵職缺」的選項（依角色）。id 為 null 代表「未分類」，只有 admin 會有。

    注意：此路由要寫在 /{resume_id} 之前，否則會被當成履歷 id。
    """
    with closing(db.get_conn()) as conn:
        return {"items": repo.list_job_options(conn, user)}


@router.get("")
def list_resumes(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    job: str | None = None,
    source: str | None = None,
    status: str | None = None,
    received_from: str | None = None,
    received_to: str | None = None,
    exp_min: Annotated[int | None, Query(ge=0, le=50)] = None,
    exp_max: Annotated[int | None, Query(ge=0, le=50)] = None,
    parse_failed: bool = False,
    sort: str = repo.DEFAULT_SORT,
    order: str = repo.DEFAULT_ORDER,
    page: Annotated[int, Query(ge=1)] = 1,
) -> dict[str, object]:
    """履歷列表（未封存）。資料範圍依角色由後端過濾；每頁 20 筆。

    網址參數與前端 P03 的 query string 同名，首頁卡片與上一份／下一份都沿用同一組參數。
    """
    keyword = q.strip() if q else None
    if source and source not in repo.SOURCES:
        raise _bad_request("INVALID_SOURCE", "來源管道不正確")
    if status and status not in repo.STATUSES:
        raise _bad_request("INVALID_STATUS", "狀態不正確")
    if sort not in repo.SORT_COLUMNS:
        raise _bad_request("INVALID_SORT", "排序欄位不正確")
    if order not in ("asc", "desc"):
        raise _bad_request("INVALID_SORT", "排序方向不正確")

    date_from = _parse_date(received_from, "收信日期（起）")
    date_to = _parse_date(received_to, "收信日期（迄）")
    if date_from and date_to and date_to < date_from:
        raise _bad_request("INVALID_DATE_RANGE", "迄日不可早於起日")
    if exp_min is not None and exp_max is not None and exp_max < exp_min:
        raise _bad_request("INVALID_EXPERIENCE_RANGE", "年資上限不可小於下限")

    filters = repo.ResumeListFilters(
        q=keyword or None,
        job=_parse_job(job),
        source=source or None,
        status=status or None,
        received_from=date_from,
        received_to=date_to,
        exp_min=exp_min,
        exp_max=exp_max,
        parse_failed=parse_failed,
    )
    with closing(db.get_conn()) as conn:
        result = repo.list_resumes(conn, user, filters, sort=sort, order=order, page=page)
    return {
        "items": result.items,
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
    }
