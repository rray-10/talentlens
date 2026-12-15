# 履歷 API（P03 履歷列表、P04 履歷詳情）
from __future__ import annotations

import calendar
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from backend.features.demo.guard import forbid_in_demo
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from backend import db
from backend.core.access_log import log_access

from . import detail, edit, export, flow, matching, referral, repo
from .flow import FlowError

TAIPEI = timezone(timedelta(hours=8))
from .current_user import CurrentUser, get_current_user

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


def _values(raw: list[str], allowed: tuple[str, ...] | None, code: str, message: str) -> tuple[str, ...]:
    """多選參數：去掉空字串、重複值；不在允許清單內的回 400。"""
    out = tuple(dict.fromkeys(v for v in raw if v != ""))
    if allowed is not None and any(v not in allowed for v in out):
        raise _bad_request(code, message)
    return out


def list_query(
    q: Annotated[str | None, Query(max_length=100)] = None,
    job: Annotated[list[str], Query()] = [],
    source: Annotated[list[str], Query()] = [],
    match_result: Annotated[list[str], Query()] = [],
    status: Annotated[list[str], Query()] = [],
    closed: str = "open",
    include_closed: bool = False,
    received_from: str | None = None,
    received_to: str | None = None,
    exp_min: Annotated[int | None, Query(ge=0, le=50)] = None,
    exp_max: Annotated[int | None, Query(ge=0, le=50)] = None,
    parse_failed: bool = False,
    sort: str = repo.DEFAULT_SORT,
    order: str = repo.DEFAULT_ORDER,
) -> ListQuery:
    """列表的篩選與排序參數（與前端 P03 的 query string 同名；多選以重複參數傳遞）。列表與上一份／下一份共用。"""
    keyword = q.strip() if q else None
    jobs = _values(job, None, "INVALID_JOB", "應徵職缺參數不正確")
    for value in jobs:
        if value != repo.UNCLASSIFIED and not value.isdigit():
            raise _bad_request("INVALID_JOB", "應徵職缺參數不正確")
    sources = _values(source, repo.SOURCES, "INVALID_SOURCE", "來源管道不正確")
    matches = _values(match_result, repo.MATCH_FILTERS, "INVALID_MATCH_RESULT", "配對結果不正確")
    statuses = _values(status, repo.FLOW_STATUSES, "INVALID_STATUS", "流程狀態不正確")
    if closed not in repo.CLOSED_MODES:
        raise _bad_request("INVALID_CLOSED", "結案篩選不正確")
    # 前端網址用 include_closed=true（勾選「包含已結案」）；與 closed=all 相同。列表與上一份／下一份都要讀到，否則兩邊結果不同
    if include_closed and closed == "open":
        closed = "all"
    # 選了「結案」就一定要包含已結案的履歷
    if repo.CLOSED_FLOW_STATUS in statuses and closed == "open":
        closed = "all"
    if sort not in repo.SORT_COLUMNS:
        raise _bad_request("INVALID_SORT", "排序欄位不正確")
    if order not in ("asc", "desc"):
        raise _bad_request("INVALID_SORT", "排序方向不正確")

    date_from = _parse_date(received_from, "投遞日期（起）")
    date_to = _parse_date(received_to, "投遞日期（迄）")
    if date_from and date_to and date_to < date_from:
        raise _bad_request("INVALID_DATE_RANGE", "迄日不可早於起日")
    if exp_min is not None and exp_max is not None and exp_max < exp_min:
        raise _bad_request("INVALID_EXPERIENCE_RANGE", "年資上限不可小於下限")

    filters = repo.ResumeListFilters(
        q=keyword or None,
        jobs=jobs,
        sources=sources,
        match_results=matches,
        statuses=statuses,
        closed=closed,
        received_from=date_from,
        received_to=date_to,
        since=_default_since(),
        exp_min=exp_min,
        exp_max=exp_max,
        parse_failed=parse_failed,
    )
    return ListQuery(filters=filters, sort=sort, order=order)


def _default_since() -> str:
    """預設只顯示近三個月的投遞（台北時間，同一日的三個月前）；超過的需要調整收信日期範圍。"""
    today = datetime.now(TAIPEI).date()
    month = today.month - 3
    year = today.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    day = min(today.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


@router.get("")
def list_resumes(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    query: Annotated[ListQuery, Depends(list_query)],
    page: Annotated[int, Query(ge=1)] = 1,
) -> dict[str, object]:
    """履歷列表（預設只列未結案、近三個月）。資料範圍依角色由後端過濾；每頁 20 筆。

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
    """已結案履歷列表（取代原 P05 已封存頁；只列 closed_at 有值者，不套用近三個月的預設範圍）。
    資料範圍與 P03 相同；用人主管 403。

    注意：此路由要寫在 /{resume_id} 之前，否則會被當成履歷 id。
    """
    if user.role not in ("admin", "recruiter"):
        raise _forbidden()
    filters = replace(query.filters, closed="only", since=None)
    with closing(db.get_conn()) as conn:
        result = repo.list_resumes(
            conn, user, filters, sort=query.sort, order=query.order, page=page
        )
    return {
        "items": result.items,
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
    }


@router.get("/export.xlsx", dependencies=[Depends(forbid_in_demo)])
def export_resumes(
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    query: Annotated[ListQuery, Depends(list_query)],
) -> Response:
    """P03「匯出 Excel」：依目前的篩選、搜尋與排序匯出全部符合的履歷（不分頁）。
    資料範圍與列表相同；用人主管 403；超過 MAX_EXPORT_ROWS 筆回 400。

    注意：此路由要寫在 /{resume_id} 之前，否則會被當成履歷 id。
    """
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        try:
            items = repo.list_resumes_for_export(
                conn, user, query.filters, sort=query.sort, order=query.order,
                limit=export.MAX_EXPORT_ROWS,
            )
        except repo.ExportTooLargeError as err:
            raise _bad_request(
                "EXPORT_TOO_LARGE",
                f"符合條件的履歷有 {err.total} 筆，一次最多匯出 {err.limit} 筆，請縮小篩選範圍",
            ) from None
        content = export.build_workbook(items)
        # 紀錄只寫動作，不含履歷內容與篩選關鍵字（硬性規則 12）
        log_access(conn, "export_excel", user_id=user.id, target_type="resume_list", ip=_client_ip(request))
        conn.commit()

    filename = f"履歷_{datetime.now(TAIPEI):%Y%m%d}.xlsx"
    return Response(
        content=content,
        media_type=export.XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f"attachment; filename=\"resumes.xlsx\"; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "no-store",
        },
    )


class StageBody(BaseModel):
    stage: str
    note: str | None = Field(default=None, max_length=500)


class CloseBody(BaseModel):
    reason: str
    note: str | None = Field(default=None, max_length=500)


class MatchReviewBody(BaseModel):
    verdict: str
    reason: str = Field(max_length=500)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _flow_error(err: FlowError) -> HTTPException:
    return HTTPException(status_code=err.http_status, detail={"code": err.code, "message": err.message})


@router.post("/{resume_id}/stage")
def change_stage(
    resume_id: int,
    body: StageBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """變更流程階段。往回移動需要備註；錄取、未錄取同時結案。已結案回 409（需先還原）。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            result = flow.change_stage(conn, resume_id, body.stage, operator_id=user.id, note=body.note)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        log_access(conn, "stage_change", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        if result["closed"]:
            log_access(conn, "close", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return result


@router.post("/{resume_id}/close")
def close(
    resume_id: int,
    body: CloseBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """結案（獨立旗標）：保存結案前的配對結果與流程階段，不改變兩者。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            result = flow.close_resume(conn, resume_id, body.reason, operator_id=user.id, note=body.note)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        log_access(conn, "close", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return result


@router.post("/{resume_id}/restore")
def restore(
    resume_id: int,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """還原：回到結案前的配對結果與流程階段。未結案回 409。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            result = flow.restore_resume(conn, resume_id, operator_id=user.id)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        log_access(conn, "restore", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return result


class ConditionReviewBody(BaseModel):
    verdict: str
    reason: str = Field(max_length=500)


_REVIEW_ERRORS = {
    "NOT_FOUND": (404, "NOT_FOUND", "找不到這個條件的判定"),
    "RESUME_CLOSED": (409, "RESUME_CLOSED", "這份履歷已結案，請先還原"),
    "REASON_REQUIRED": (400, "REASON_REQUIRED", "請填寫判定理由"),
    "INVALID_VERDICT": (400, "INVALID_VERDICT", "審核結果只能是符合或不符合"),
}


@router.post("/{resume_id}/match-results/{condition_id}/review")
def review_condition(
    resume_id: int,
    condition_id: int,
    body: ConditionReviewBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """逐條件人工審核：待確認的條件改為符合或不符合，理由必填。所有必要條件判定完成後才更新整體結果。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            result = matching.review_condition(conn, resume_id, condition_id, body.verdict, body.reason, user.id)
        except ValueError as err:
            conn.rollback()
            status, code, message = _REVIEW_ERRORS.get(str(err), (400, "INVALID", "審核失敗"))
            raise HTTPException(status_code=status, detail={"code": code, "message": message}) from None
        log_access(conn, "match_review", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return {"resume_id": resume_id, **result}


@router.post("/{resume_id}/match-review")
def match_review(
    resume_id: int,
    body: MatchReviewBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """人工審核：只用於待確認的履歷；理由必填；寫入判定紀錄並標示人工審核。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            result = flow.review_match(conn, resume_id, body.verdict, body.reason, operator_id=user.id)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        log_access(conn, "match_review", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return result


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


class ReferralBody(BaseModel):
    target_job_id: int


@router.get("/{resume_id}/referral-targets")
def referral_targets(
    resume_id: int,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """可以轉介的職缺（開放中、必要條件全部符合）。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        return {"items": referral.eligible_target_jobs(conn, resume_id)}


@router.post("/{resume_id}/referrals")
def create_referral(
    resume_id: int,
    body: ReferralBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """建立轉介（狀態：未回覆）；同一職缺已有轉介時回傳既有的那一筆（冪等）。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            referral_id, created = referral.create_referral(conn, resume_id, body.target_job_id, user.id)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        if created:
            log_access(conn, "referral_create", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return {"id": referral_id, "created": created}


class ReferralContactBody(BaseModel):
    channel: str
    result: str
    note: str | None = Field(default=None, max_length=500)


@router.post("/{resume_id}/referrals/{referral_id}/contacts")
def add_referral_contact(
    resume_id: int,
    referral_id: int,
    body: ReferralContactBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """聯繫求職者：記錄管道、結果與備註（不改變轉介狀態）。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            result = referral.add_contact(conn, resume_id, referral_id, body.channel, body.result, body.note, user.id)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        log_access(conn, "referral_contact", user_id=user.id, target_type="resume", target_id=resume_id, ip=_client_ip(request))
        conn.commit()
    return result


@router.post("/{resume_id}/referrals/{referral_id}/convert")
def convert_referral(
    resume_id: int,
    referral_id: int,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """轉介成立（求職者同意後才能執行）：建立目標職缺的新履歷，原履歷結案為「已轉介」。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            result = referral.convert(conn, resume_id, referral_id, user.id)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        log_access(conn, "referral_create", user_id=user.id, target_type="resume",
                   target_id=int(result["converted_resume_id"]), ip=_client_ip(request))
        conn.commit()
    return result


class FieldsBody(BaseModel):
    changes: dict[str, Any]


@router.patch("/{resume_id}/fields")
def save_fields(
    resume_id: int,
    body: FieldsBody,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """人工編輯履歷欄位：一次儲存；沒有實際變動不寫入、不留存取紀錄。結案後唯讀。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            result = edit.save(conn, resume_id, body.changes, user.id)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        if result["changed"]:
            log_access(conn, "resume_edit", user_id=user.id, target_type="resume", target_id=resume_id,
                       ip=_client_ip(request))
        conn.commit()
    return result


@router.post("/{resume_id}/import-conflicts/{field}/apply")
def apply_import_conflict(
    resume_id: int,
    field: str,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, object]:
    """執意覆蓋：套用重新匯入時被保留的值。"""
    _require_editor(user)
    with closing(db.get_conn()) as conn:
        _check_access(conn, user, resume_id)
        try:
            edit.apply_conflict(conn, resume_id, field, user.id)
        except FlowError as err:
            conn.rollback()
            raise _flow_error(err) from None
        log_access(conn, "resume_edit", user_id=user.id, target_type="resume", target_id=resume_id,
                   ip=_client_ip(request))
        conn.commit()
    return {"field": field, "applied": True}

