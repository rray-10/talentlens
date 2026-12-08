# 履歷 API（P03 履歷列表、P04 履歷詳情）
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend import db
from backend.core.access_log import log_access

from . import detail, repo
from . import permanent
from .archive import ARCHIVE_REASONS, archive_resume, restore_resume
from .current_user import CurrentUser, get_current_user
from .status import StatusChangeError, change_status, manual_next_statuses

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _bad_request(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=400, detail={"code": code, "message": message})


def _forbidden() -> HTTPException:
    return HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "你沒有權限執行此操作"})


def _require_editor(user: CurrentUser) -> None:
    # 用人主管全部唯讀
    if user.role not in ("admin", "recruiter"):
        raise _forbidden()


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "找不到這份履歷"})


def _check_access(conn, user: CurrentUser, resume_id: int) -> None:
    """不存在 404；不在資料範圍 403（待確認事項 #7：照規格書回 403）。"""
    access = repo.resume_access(conn, user, resume_id)
    if access == "not_found":
        raise _not_found()
    if access == "forbidden":
        raise _forbidden()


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
    """篩選列「應徵職缺」的選項（依角色）。id 為 null 代表「待指派」，只有 admin 會有。

    注意：此路由要寫在 /{resume_id} 之前，否則會被當成履歷 id。
    """
    with closing(db.get_conn()) as conn:
        return {"items": repo.list_job_options(conn, user)}


@dataclass(frozen=True)
class ListQuery:
    filters: repo.ResumeListFilters
    sort: str
    order: str


def list_query(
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
) -> ListQuery:
    """列表的篩選與排序參數（與前端 P03 的 query string 同名）；列表與上一份／下一份共用。"""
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
    return ListQuery(filters=filters, sort=sort, order=order)


@router.get("")
def list_resumes(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    query: Annotated[ListQuery, Depends(list_query)],
    page: Annotated[int, Query(ge=1)] = 1,
) -> dict[str, object]:
    """履歷列表（未封存）。資料範圍依角色由後端過濾；每頁 20 筆。

    網址參數與前端 P03 的 query string 同名，首頁卡片與上一份／下一份都沿用同一組參數。
    """
    with closing(db.get_conn()) as conn:
        result = repo.list_resumes(
            conn, user, query.filters, sort=query.sort, order=query.order, page=page
        )
    return {
        "items": result.items,
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
    }


@router.get("/archived")
def list_archived(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    query: Annotated[ListQuery, Depends(list_query)],
    page: Annotated[int, Query(ge=1)] = 1,
) -> dict[str, object]:
    """P05 已封存履歷列表。資料範圍與 P03 相同；用人主管 403。status 為封存前的狀態。

    注意：此路由要寫在 /{resume_id} 之前，否則會被當成履歷 id。
    """
    if user.role not in ("admin", "recruiter"):
        raise _forbidden()
    with closing(db.get_conn()) as conn:
        result = repo.list_resumes(
            conn, user, query.filters, sort=query.sort, order=query.order, page=page, archived=True
        )
    return {
        "items": result.items,
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
    }


class StatusChangeBody(BaseModel):
    status: str


class BatchStatusBody(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=100)
    status: str


@router.patch("/{resume_id}/status")
def update_status(
    resume_id: int,
    body: StatusChangeBody,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """HR 手動變更狀態（P04 下拉）。不合法回 400；已封存或同時被改回 409；manager 與範圍外回 403。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            new_status = change_status(conn, resume_id, body.status, operator_id=user.id)
        except StatusChangeError as err:
            conn.rollback()
            raise HTTPException(
                status_code=err.http_status, detail={"code": err.code, "message": err.message}
            ) from None
        conn.commit()
    return {"id": resume_id, "status": new_status, "next_statuses": manual_next_statuses(new_status)}


@router.post("/batch-status")
def batch_update_status(
    body: BatchStatusBody,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """P03 批次變更狀態。逐筆處理，部分失敗不影響其他筆；回傳成功的 id 與失敗原因。"""
    _require_editor(user)
    succeeded: list[int] = []
    failed: list[dict[str, object]] = []
    with closing(db.get_conn()) as conn:
        for resume_id in dict.fromkeys(body.ids):  # 去除重複、保留順序
            access = repo.resume_access(conn, user, resume_id)
            if access != "ok":
                # 不區分「不存在」與「無權限」，避免透露別人職缺的履歷編號
                failed.append({"id": resume_id, "code": "NOT_FOUND", "message": "找不到這份履歷或沒有權限"})
                continue
            try:
                change_status(conn, resume_id, body.status, operator_id=user.id)
                succeeded.append(resume_id)
            except StatusChangeError as err:
                failed.append({"id": resume_id, "code": err.code, "message": err.message})
        conn.commit()
    return {"succeeded": succeeded, "failed": failed}


# ---------- 封存與還原（欣芮，US-12、US-13）----------


class ArchiveBody(BaseModel):
    reason: str


class BatchArchiveBody(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=100)
    reason: str


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _state_error(err: StatusChangeError) -> HTTPException:
    return HTTPException(status_code=err.http_status, detail={"code": err.code, "message": err.message})


@router.post("/{resume_id}/archive")
def archive_one(
    resume_id: int,
    body: ArchiveBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """封存（P04）。原因必填；已封存回 409；用人主管與範圍外回 403。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            archive_resume(conn, resume_id, body.reason, operator_id=user.id)
        except StatusChangeError as err:
            conn.rollback()
            raise _state_error(err) from None
        log_access(conn, "archive", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return {"id": resume_id, "archived": True}


@router.post("/{resume_id}/restore")
def restore(
    resume_id: int,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """還原（P04、P05）。狀態回到封存前；未封存回 409；用人主管與範圍外回 403。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            restore_resume(conn, resume_id, operator_id=user.id)
        except StatusChangeError as err:
            conn.rollback()
            raise _state_error(err) from None
        log_access(conn, "restore", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return {"id": resume_id, "archived": False}


@router.post("/{resume_id}/permanent-delete")
def permanent_delete(
    resume_id: int,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """永久刪除（P05，僅系統管理員）。須先封存；刪除資料列與 .eml、附件檔案，並寫入存取紀錄。"""
    if user.role != "admin":
        raise _forbidden()
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            paths = permanent.delete_resume(conn, resume_id, operator_id=user.id)
        except StatusChangeError as err:
            conn.rollback()
            raise _state_error(err) from None
        log_access(
            conn, "permanent_delete", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request)
        )
        conn.commit()
    files_failed = permanent.remove_files(paths)
    return {"id": resume_id, "deleted": True, "files_failed": files_failed}


@router.post("/batch-archive")
def batch_archive(
    body: BatchArchiveBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """批次封存（P03）。逐筆處理，部分失敗不影響其他筆；回傳成功的 id 與失敗原因。"""
    _require_editor(user)
    if body.reason not in ARCHIVE_REASONS:
        raise _bad_request("INVALID_REASON", "封存原因不正確")
    succeeded: list[int] = []
    failed: list[dict[str, object]] = []
    ip = _client_ip(request)
    with closing(db.get_conn()) as conn:
        for resume_id in dict.fromkeys(body.ids):
            if repo.resume_access(conn, user, resume_id) != "ok":
                failed.append({"id": resume_id, "code": "NOT_FOUND", "message": "找不到這份履歷或沒有權限"})
                continue
            try:
                archive_resume(conn, resume_id, body.reason, operator_id=user.id)
            except StatusChangeError as err:
                failed.append({"id": resume_id, "code": err.code, "message": err.message})
                continue
            log_access(conn, "archive", user_id=user.id, target_type="resume", target_id=resume_id, ip=ip)
            succeeded.append(resume_id)
        conn.commit()
    return {"succeeded": succeeded, "failed": failed}


# ---------- P04 履歷詳情 ----------


@router.get("/{resume_id}")
def get_resume(
    resume_id: int, user: Annotated[CurrentUser, Depends(get_current_user)]
) -> dict[str, object]:
    """詳情。同時把這份履歷標為已讀。無權 403、不存在 404。"""
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        result = detail.get_detail(conn, user, resume_id)
        detail.mark_resume_read(conn, resume_id)
        conn.commit()
    return result


@router.get("/{resume_id}/neighbors")
def get_neighbors(
    resume_id: int,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    query: Annotated[ListQuery, Depends(list_query)],
) -> dict[str, object]:
    """上一份／下一份：依網址上與列表相同的篩選與排序（可跨頁）。沒有條件時依預設列表順序。"""
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        prev_id, next_id = repo.neighbor_ids(
            conn, user, resume_id, query.filters, sort=query.sort, order=query.order
        )
    return {"prev_id": prev_id, "next_id": next_id}


@router.get("/{resume_id}/attachments/{attachment_id}")
def download_attachment(
    resume_id: int,
    attachment_id: int,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    download: bool = False,
) -> FileResponse:
    """附件（需登入、需有權看這份履歷）。PDF 預設 inline 供 iframe 預覽；download=true 或 DOCX 一律下載。"""
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        row = detail.find_attachment(conn, resume_id, attachment_id)
    path = detail.attachment_file(row["file_path"]) if row is not None else None
    if row is None or path is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "找不到附件"})
    is_pdf = str(row["file_name"]).lower().endswith(".pdf")
    media_type = row["mime_type"] or (
        "application/pdf"
        if is_pdf
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return FileResponse(
        path,
        media_type=media_type,
        filename=row["file_name"],
        content_disposition_type="inline" if is_pdf and not download else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/{resume_id}/emails/read", status_code=204)
def read_emails(resume_id: int, user: Annotated[CurrentUser, Depends(get_current_user)]) -> None:
    """切到「原始信件」分頁時呼叫：信件紀錄的「新」標記消失。"""
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        detail.mark_emails_read(conn, resume_id)
        conn.commit()


class NoteBody(BaseModel):
    content: str


@router.post("/{resume_id}/notes", status_code=201)
def create_note(
    resume_id: int,
    body: NoteBody,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """新增備註（1–500 字，不可編輯或刪除）。用人主管 403。"""
    _require_editor(user)
    content = body.content.strip()
    if not content:
        raise _bad_request("NOTE_EMPTY", "備註不可空白")
    if len(content) > detail.NOTE_MAX_LENGTH:
        raise _bad_request("NOTE_TOO_LONG", f"備註最多 {detail.NOTE_MAX_LENGTH} 字")
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        note = detail.add_note(conn, resume_id, user.id, content)
        conn.commit()
    return note
