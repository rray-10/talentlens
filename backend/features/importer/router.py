# 匯入信件 API（US-17）：POST /api/imports/eml，一次最多 50 封 .eml，單檔 10 MB。
# POST /api/imports/sync：從收信信箱同步新信（見 sync.py）。
# 只有 admin、recruiter 可用；用人主管回 403（後端判斷，前端不渲染按鈕只是體驗）。
from __future__ import annotations

import logging
from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from backend.features.demo.guard import forbid_in_demo
from pydantic import BaseModel

from backend.core.access_log import log_access
from backend.core.deps import CurrentUser, require_role

from .mailbox import MailboxError, MailboxNotConfigured, mailbox_from_env
from .service import MAX_FILE_BYTES, MAX_FILES, SKIPPED, ImportLimitError, ImportSummary, import_files
from .sync import SyncInProgress, run_sync
from backend.db import get_conn

router = APIRouter(prefix="/imports", tags=["匯入信件"])
logger = logging.getLogger(__name__)


class FileResultOut(BaseModel):
    file_name: str
    outcome: str
    detail: str


class ImportResultOut(BaseModel):
    total: int
    added: int
    duplicate: int
    followup: int
    skipped: int
    unreadable: int
    results: list[FileResultOut]


class SyncResultOut(ImportResultOut):
    has_more: bool
    """還有新信超過單次上限未處理，可再按一次同步"""


def _result_out(summary: ImportSummary) -> ImportResultOut:
    return ImportResultOut(
        total=len(summary.results),
        added=summary.count("新增"),
        duplicate=summary.count("已存在略過"),
        followup=summary.count("追問掛回"),
        skipped=summary.count(SKIPPED),
        unreadable=summary.count("無法讀取"),
        results=[FileResultOut(file_name=r.file_name, outcome=r.outcome, detail=r.detail) for r in summary.results],
    )


@router.post("/eml", response_model=ImportResultOut, dependencies=[Depends(forbid_in_demo)])
def import_eml(
    request: Request,
    files: Annotated[list[UploadFile], File(...)],
    user: Annotated[CurrentUser, Depends(require_role("admin", "recruiter"))],
) -> ImportResultOut:
    if len(files) > MAX_FILES:
        raise HTTPException(
            status_code=400,
            detail={"code": "TOO_MANY_FILES", "message": f"一次最多匯入 {MAX_FILES} 封，請分批"},
        )

    # 多讀一個位元組，用來判斷是否超過單檔上限（超過者在結果中標示，不整批拒絕）
    payload: list[tuple[str, bytes]] = [
        (upload.filename or "", upload.file.read(MAX_FILE_BYTES + 1)) for upload in files
    ]

    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            summary = import_files(conn, payload, user_id=user.id)
        except ImportLimitError as err:
            raise HTTPException(
                status_code=400, detail={"code": "TOO_MANY_FILES", "message": str(err)}
            ) from None
        log_access(
            conn,
            "import_emails",
            user_id=user.id,
            target_type="import",
            ip=request.client.host if request.client else None,
        )
        conn.commit()

    return _result_out(summary)


@router.post("/sync", response_model=SyncResultOut, dependencies=[Depends(forbid_in_demo)])
def sync_emails(
    request: Request,
    user: Annotated[CurrentUser, Depends(require_role("admin", "recruiter"))],
) -> SyncResultOut:
    """P03「同步信件」：從收信信箱抓最近幾天的新信並匯入（與每日 09:00 排程同一個流程）。

    - 尚未設定信箱 400 MAILBOX_NOT_CONFIGURED
    - 已經有同步在執行（按鈕或排程）409 SYNC_IN_PROGRESS
    - 信箱無法連線或授權失敗 502 MAILBOX_UNAVAILABLE
    """
    try:
        mailbox = mailbox_from_env()
    except MailboxNotConfigured as err:
        raise HTTPException(
            status_code=400, detail={"code": "MAILBOX_NOT_CONFIGURED", "message": f"{err}，請聯絡系統管理員"}
        ) from None

    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            summary = run_sync(conn, mailbox, user_id=user.id, ip=request.client.host if request.client else None)
        except SyncInProgress:
            raise HTTPException(
                status_code=409, detail={"code": "SYNC_IN_PROGRESS", "message": "正在同步信件，請稍後再試"}
            ) from None
        except MailboxError as err:
            logger.warning("同步信件失敗：%s", err)
            raise HTTPException(
                status_code=502,
                detail={"code": "MAILBOX_UNAVAILABLE", "message": f"無法讀取收信信箱：{err}"},
            ) from None

    return SyncResultOut(**_result_out(summary).model_dump(), has_more=summary.has_more)
