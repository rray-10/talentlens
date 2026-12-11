# 自動收信 API 與每日排程。
#   POST /api/imports/fetch：手動「立即抓信」，在背景執行、立即回 202；正在抓信時回 409。
#   GET  /api/imports/fetch/status：最近一次抓信（手動或排程）的狀態與結果，前端輪詢用。
#   兩者只有 admin、recruiter 可用（用人主管 403）。
#   每日排程：TL_AUTO_FETCH_AT 指定台北時間 HH:MM（預設 08:00），設為 off 關閉。
# 排程掛在這個 router 的 lifespan 上（在 main.py 註冊），不改平台層的 app.py。
# 兩者都寫存取紀錄 import_emails：手動 target_type='mailbox'；排程 user_id 為空、target_type='mailbox_auto'。
from __future__ import annotations

import logging
import os
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, closing
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel

from backend.core import clock
from backend.core.access_log import log_access
from backend.core.deps import CurrentUser, require_role
from backend.db import get_conn

from .fetch import FetchRunningError, FetchStatus, FetchSummary, fetch_mailbox, start_background, status

logger = logging.getLogger(__name__)

DEFAULT_RUN_AT = "08:00"


def run_at_from_env() -> time | None:
    """讀 TL_AUTO_FETCH_AT；off／空白表示不排程。格式錯誤時不排程並記警告。"""
    value = os.environ.get("TL_AUTO_FETCH_AT", DEFAULT_RUN_AT).strip()
    if value.lower() in {"", "off", "0"}:
        return None
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError:
        logger.warning("TL_AUTO_FETCH_AT 格式應為 HH:MM，收到 %r，不啟用每日抓信", value)
        return None


def next_run_after(run_at: time, moment: datetime) -> datetime:
    """moment 之後（不含）下一個 run_at 時刻（與 moment 同時區）；今天已過或剛好就是，排到明天。"""
    target = moment.replace(hour=run_at.hour, minute=run_at.minute, second=0, microsecond=0)
    if target <= moment:
        target += timedelta(days=1)
    return target


class _Waiter(Protocol):
    def wait(self, timeout: float) -> bool: ...


def run_scheduled(db_path: Path) -> None:
    """排程觸發的一次抓信。任何錯誤都只記錄，不能讓排程執行緒停掉。"""
    try:
        with closing(get_conn(db_path)) as conn:
            summary = fetch_mailbox(conn)
            log_access(conn, "import_emails", target_type="mailbox_auto")
            conn.commit()
        logger.info("每日抓信完成：%s", dict(summary.outcomes))
    except FetchRunningError:
        logger.info("每日抓信略過：已有抓信正在進行")
    except Exception:
        logger.exception("每日抓信失敗")


def _scheduler_loop(
    db_path: Path,
    run_at: time,
    stop: _Waiter,
    now: Callable[[], datetime] = clock.now,
    run: Callable[[Path], None] = run_scheduled,
) -> None:
    """記住下一次要跑的時刻：計時器提早醒來就繼續等；跑完後直接排到下一個時刻（隔天），
    不會因為醒來時差幾毫秒就同一天跑兩次。stop.wait 回傳 True 時結束。"""
    next_run = next_run_after(run_at, now())
    while True:
        remaining = (next_run - now()).total_seconds()
        if remaining > 0:
            if stop.wait(remaining):
                return
            continue  # 醒來後重新檢查是否真的到了
        run(db_path)
        next_run = next_run_after(run_at, max(now(), next_run))


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    run_at = run_at_from_env()
    stop = threading.Event()
    if run_at is not None:
        thread = threading.Thread(
            target=_scheduler_loop, args=(app.state.db_path, run_at, stop), name="auto-fetch", daemon=True
        )
        thread.start()
        logger.info("每日抓信已啟用：每天 %s（台北時間）", run_at.strftime("%H:%M"))
    try:
        yield
    finally:
        stop.set()


router = APIRouter(prefix="/imports", tags=["匯入信件"], lifespan=_lifespan)


class ProblemOut(BaseModel):
    file_name: str
    outcome: str
    reason: str
    subject: str | None


class FetchResultOut(BaseModel):
    total: int
    added: int  # 新增履歷（不含重複投遞）
    duplicate_submission: int  # 重複投遞：有建立履歷，並標記為既有履歷的重複
    skipped: int  # 之前已處理過的信，這次略過、不建立履歷
    followup: int
    not_application: int
    kept: int  # 留在收件資料夾、下次再試
    gave_up: int  # 處理失敗已達重試上限，移到收件資料夾的 failed/，需 HR 手動處理
    reparsed: int
    outcomes: dict[str, int]
    problems: list[ProblemOut]  # 沒處理完的信（kept 與 gave_up），供 HR 逐封確認


def _to_out(summary: FetchSummary) -> FetchResultOut:
    counts = summary.outcomes
    return FetchResultOut(
        total=summary.total,
        added=counts["新增"],
        duplicate_submission=counts["重複投遞"],
        skipped=counts["已處理過"],
        followup=counts["追問"],
        not_application=counts["非應徵信"],
        kept=summary.kept,
        gave_up=summary.gave_up,
        reparsed=summary.reparsed,
        outcomes=dict(counts),
        problems=[
            ProblemOut(file_name=p.file_name, outcome=p.outcome, reason=p.reason, subject=p.subject)
            for p in summary.problems
        ],
    )


class FetchStatusOut(BaseModel):
    running: bool
    trigger: str | None  # 手動／排程；後端啟動後尚未抓過信時為 null
    started_at: str | None
    finished_at: str | None
    failed: bool  # 抓信過程發生錯誤（細節只記在伺服器紀錄）
    result: FetchResultOut | None  # 成功完成後才有值


def _status_out(current: FetchStatus) -> FetchStatusOut:
    return FetchStatusOut(
        running=current.running,
        trigger=current.trigger,
        started_at=current.started_at,
        finished_at=current.finished_at,
        failed=current.failed,
        result=_to_out(current.summary) if current.summary is not None else None,
    )


@router.post("/fetch", status_code=202, response_model=FetchStatusOut)
def fetch_now(
    request: Request,
    user: Annotated[CurrentUser, Depends(require_role("admin", "recruiter"))],
) -> FetchStatusOut:
    try:
        start_background(request.app.state.db_path)
    except FetchRunningError as err:
        raise HTTPException(status_code=409, detail={"code": "FETCH_RUNNING", "message": str(err)}) from None
    with closing(get_conn(request.app.state.db_path)) as conn:  # 紀錄「誰觸發了抓信」
        log_access(
            conn,
            "import_emails",
            user_id=user.id,
            target_type="mailbox",
            ip=request.client.host if request.client else None,
        )
        conn.commit()
    return _status_out(status())


@router.get("/fetch/status", response_model=FetchStatusOut)
def fetch_status(
    user: Annotated[CurrentUser, Depends(require_role("admin", "recruiter"))],
) -> FetchStatusOut:
    return _status_out(status())
