"""首頁統計與週報 API。

網址：
- GET /dashboard/cards                                    四張即時卡片
- GET /dashboard/trend?job_ids=1&job_ids=2                近四週收件趨勢
- GET /dashboard/report?start=YYYY-MM-DD&end=YYYY-MM-DD&job_ids=...   週報（畫面與 PDF 共用）
- GET /dashboard/jobs                                     目前使用者可選的職缺
"""

from contextlib import closing
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from urllib.parse import quote

from backend.db import get_conn

from ..common.errors import AppError
from ..common.session import current_user_id
from .excel import build_report_xlsx
from .pdf import render_report_pdf
from .service import Period, cards, report, taipei_today, trend_range, visible_jobs, weekly_trend

router = APIRouter(prefix="/dashboard", tags=["首頁統計"])


def get_today() -> date:
    return taipei_today()


def _raise(exc: AppError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/cards")
def get_cards(
    request: Request,
    user_id: int = Depends(current_user_id),
    today: date = Depends(get_today),
) -> dict:
    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            return cards(conn, user_id, today)
        except AppError as exc:
            _raise(exc)


@router.get("/trend")
def get_trend(
    request: Request,
    job_ids: Optional[List[int]] = Query(default=None),
    user_id: int = Depends(current_user_id),
    today: date = Depends(get_today),
) -> list:
    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            return weekly_trend(conn, user_id, today, job_ids)
        except AppError as exc:
            _raise(exc)


@router.get("/trend/range")
def get_trend_range(
    request: Request,
    start: date,
    end: date,
    granularity: str = Query(default="week", pattern="^(week|month)$"),
    job_ids: Optional[List[int]] = Query(default=None),
    user_id: int = Depends(current_user_id),
    today: date = Depends(get_today),
) -> list:
    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            return trend_range(conn, user_id, today, start, end, granularity, job_ids)
        except AppError as exc:
            _raise(exc)


@router.get("/report")
def get_report(
    request: Request,
    start: date,
    end: date,
    job_ids: Optional[List[int]] = Query(default=None),
    compare_mode: str = Query(default="off", pattern="^(off|lastYear|custom)$"),
    compare_start: Optional[date] = None,
    user_id: int = Depends(current_user_id),
) -> dict:
    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            return report(conn, user_id, Period(start, end), job_ids, compare_mode, compare_start)
        except AppError as exc:
            _raise(exc)


@router.get("/report.pdf")
def get_report_pdf(
    request: Request,
    start: date,
    end: date,
    job_ids: Optional[List[int]] = Query(default=None),
    compare_mode: str = Query(default="off", pattern="^(off|lastYear|custom)$"),
    compare_start: Optional[date] = None,
    user_id: int = Depends(current_user_id),
) -> Response:
    with closing(get_conn(request.app.state.db_path)) as conn:
        """週報 PDF（US-15）：與畫面共用 report() 資料，權限同週報。"""
        try:
            data = report(conn, user_id, Period(start, end), job_ids, compare_mode, compare_start)
        except AppError as exc:
            _raise(exc)
        exporter = conn.execute("SELECT name FROM users WHERE id = ?", (user_id,)).fetchone()["name"]
        # 與畫面一致：未選職缺為總計一張漏斗；有選職缺則每個職缺各一張
        per_job = bool(job_ids)
        if per_job:
            titles = [row["title"] for row in data["funnel"]["by_job"]]
            job_label = "、".join(titles) if titles else "（期間內無資料）"
        else:
            job_label = "全部職缺"
        pdf = render_report_pdf(data, exporter=exporter, job_label=job_label, per_job=per_job)
        filename = f"招募統計_{start:%Y%m%d}_{end:%Y%m%d}.pdf"
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
        )


@router.get("/report.xlsx")
def get_report_xlsx(
    request: Request,
    start: date,
    end: date,
    job_ids: Optional[List[int]] = Query(default=None),
    compare_mode: str = Query(default="off", pattern="^(off|lastYear|custom)$"),
    compare_start: Optional[date] = None,
    user_id: int = Depends(current_user_id),
) -> Response:
    """週報 Excel（A11）：與 PDF 相同的範圍與篩選，全部區塊放在同一個工作表。"""
    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            data = report(conn, user_id, Period(start, end), job_ids, compare_mode, compare_start)
        except AppError as exc:
            _raise(exc)
        exporter = conn.execute("SELECT name FROM users WHERE id = ?", (user_id,)).fetchone()["name"]
        per_job = bool(job_ids)
        if per_job:
            titles = [row["title"] for row in data["funnel"]["by_job"]]
            job_label = "、".join(titles) if titles else "（期間內無資料）"
        else:
            job_label = "全部職缺"
        content = build_report_xlsx(data, exporter=exporter, job_label=job_label, per_job=per_job)
        filename = f"招募統計_{start:%Y%m%d}_{end:%Y%m%d}.xlsx"
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
        )


@router.get("/jobs")
def get_jobs(
    request: Request,
    user_id: int = Depends(current_user_id),
) -> list:
    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            return visible_jobs(conn, user_id)
        except AppError as exc:
            _raise(exc)
