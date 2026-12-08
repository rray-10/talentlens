"""首頁統計與週報 API。

網址：
- GET /dashboard/cards                                    四張即時卡片
- GET /dashboard/trend?job_ids=1&job_ids=2                近四週收件趨勢
- GET /dashboard/report?start=YYYY-MM-DD&end=YYYY-MM-DD&job_ids=...   週報（畫面與 PDF 共用）
- GET /dashboard/jobs                                     目前使用者可選的職缺
"""

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from ..common.database import get_db
from ..common.errors import AppError
from ..common.session import current_user_id
from .service import Period, cards, report, taipei_today, visible_jobs, weekly_trend

router = APIRouter(prefix="/dashboard", tags=["首頁統計"])


def get_today() -> date:
    return taipei_today()


def _raise(exc: AppError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/cards")
def get_cards(
    user_id: int = Depends(current_user_id),
    conn=Depends(get_db),
    today: date = Depends(get_today),
) -> dict:
    try:
        return cards(conn, user_id, today)
    except AppError as exc:
        _raise(exc)


@router.get("/trend")
def get_trend(
    job_ids: Optional[List[int]] = Query(default=None),
    user_id: int = Depends(current_user_id),
    conn=Depends(get_db),
    today: date = Depends(get_today),
) -> list:
    try:
        return weekly_trend(conn, user_id, today, job_ids)
    except AppError as exc:
        _raise(exc)


@router.get("/report")
def get_report(
    start: date,
    end: date,
    job_ids: Optional[List[int]] = Query(default=None),
    user_id: int = Depends(current_user_id),
    conn=Depends(get_db),
) -> dict:
    try:
        return report(conn, user_id, Period(start, end), job_ids)
    except AppError as exc:
        _raise(exc)


@router.get("/jobs")
def get_jobs(
    user_id: int = Depends(current_user_id),
    conn=Depends(get_db),
) -> list:
    try:
        return visible_jobs(conn, user_id)
    except AppError as exc:
        _raise(exc)
