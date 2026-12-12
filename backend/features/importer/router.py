# 匯入信件 API（US-17）：POST /api/imports/eml，一次最多 50 封 .eml，單檔 10 MB。
# 只有 admin、recruiter 可用；用人主管回 403（後端判斷，前端不渲染按鈕只是體驗）。
from __future__ import annotations

from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from backend.core.access_log import log_access
from backend.core.deps import CurrentUser, require_role

from .service import MAX_FILE_BYTES, MAX_FILES, SKIPPED, ImportLimitError, import_files
from backend.db import get_conn

router = APIRouter(prefix="/imports", tags=["匯入信件"])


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


@router.post("/eml", response_model=ImportResultOut)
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

    return ImportResultOut(
        total=len(summary.results),
        added=summary.count("新增"),
        duplicate=summary.count("已存在略過"),
        followup=summary.count("追問掛回"),
        skipped=summary.count(SKIPPED),
        unreadable=summary.count("無法讀取"),
        results=[FileResultOut(file_name=r.file_name, outcome=r.outcome, detail=r.detail) for r in summary.results],
    )
