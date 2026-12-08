"""轉寄 API：送出轉寄、重寄失敗的收件人。

網址：
- POST /resumes/{resume_id}/forwards                         送出（可多位收件人）
- POST /resumes/{resume_id}/forwards/{recipient_id}/retry    重寄給上次失敗的收件人
"""

from contextlib import closing
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.db import get_conn

from ..common.errors import AppError
from ..common.session import current_user_id
from .mailer import Mailer, get_mailer
from .service import forward_resume, retry_recipient

router = APIRouter(prefix="/resumes", tags=["轉寄"])


class ForwardIn(BaseModel):
    recipient_ids: List[int] = Field(min_length=1)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=5000)
    include_attachment: bool = True


class RecipientOut(BaseModel):
    recipient_id: int
    email: str
    ok: bool
    error: Optional[str] = None


class ForwardOut(BaseModel):
    batch_id: str
    results: List[RecipientOut]
    status_changed: bool


def _raise(exc: AppError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("/{resume_id}/forwards", response_model=ForwardOut)
def send_forward(
    request: Request,
    resume_id: int,
    payload: ForwardIn,
    sender_id: int = Depends(current_user_id),
    mailer: Mailer = Depends(get_mailer),
) -> ForwardOut:
    # 連線在端點內開關：sync 依賴與端點可能跑在不同執行緒，sqlite 連線不能跨執行緒使用
    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            outcome = forward_resume(
                conn,
                resume_id=resume_id,
                sender_id=sender_id,
                recipient_ids=payload.recipient_ids,
                subject=payload.subject,
                body=payload.body,
                include_attachment=payload.include_attachment,
                mailer=mailer,
            )
        except AppError as exc:
            _raise(exc)
    return ForwardOut(
        batch_id=outcome.batch_id,
        results=[RecipientOut(**r.__dict__) for r in outcome.results],
        status_changed=outcome.status_changed,
    )


@router.post("/{resume_id}/forwards/{recipient_id}/retry", response_model=RecipientOut)
def retry_forward(
    request: Request,
    resume_id: int,
    recipient_id: int,
    sender_id: int = Depends(current_user_id),
    mailer: Mailer = Depends(get_mailer),
) -> RecipientOut:
    with closing(get_conn(request.app.state.db_path)) as conn:
        try:
            result = retry_recipient(
                conn,
                resume_id=resume_id,
                sender_id=sender_id,
                recipient_id=recipient_id,
                mailer=mailer,
            )
        except AppError as exc:
            _raise(exc)
    return RecipientOut(**result.__dict__)
