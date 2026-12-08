# 狀態變更共用函式（給欣芮、阿圭呼叫的部分）
from __future__ import annotations

import sqlite3

import pytest

from backend.features.resumes.status import (
    StatusChangeError,
    change_status,
    manual_next_statuses,
    mark_forwarded,
)

from .conftest import ADMIN, RECRUITER_A, ResumeFactory


def status_of(conn: sqlite3.Connection, resume_id: int) -> str:
    return conn.execute("SELECT status FROM resumes WHERE id = ?", (resume_id,)).fetchone()[0]


def history(conn: sqlite3.Connection, resume_id: int) -> list[tuple[object, ...]]:
    return [
        tuple(r)
        for r in conn.execute(
            "SELECT event, operator_id, old_status, new_status FROM status_history"
            " WHERE resume_id = ? ORDER BY id",
            (resume_id,),
        )
    ]


def test_manual_next_statuses() -> None:
    assert manual_next_statuses("待篩選") == ["未錄取"]
    assert manual_next_statuses("已轉寄主管") == ["面試中", "未錄取"]
    assert manual_next_statuses("面試中") == ["已錄取", "未錄取"]
    assert manual_next_statuses("已錄取") == []
    assert manual_next_statuses("未錄取") == []


@pytest.mark.parametrize(
    ("current", "new"),
    [("已轉寄主管", "面試中"), ("面試中", "已錄取"), ("面試中", "未錄取"), ("待篩選", "未錄取")],
)
def test_legal_transitions(conn: sqlite3.Connection, add_resume: ResumeFactory, current: str, new: str) -> None:
    rid = add_resume(status=current)
    assert change_status(conn, rid, new, operator_id=RECRUITER_A) == new
    conn.commit()
    assert status_of(conn, rid) == new
    assert history(conn, rid)[-1] == ("狀態變更", RECRUITER_A, current, new)


@pytest.mark.parametrize(
    ("current", "new", "code"),
    [
        ("待篩選", "面試中", "INVALID_TRANSITION"),
        ("已錄取", "未錄取", "INVALID_TRANSITION"),  # 結案
        ("未錄取", "面試中", "INVALID_TRANSITION"),
        ("面試中", "面試中", "INVALID_TRANSITION"),
        ("待篩選", "已轉寄主管", "FORWARD_ONLY"),  # 只能經轉寄
        ("待篩選", "封存", "INVALID_STATUS"),
    ],
)
def test_illegal_transitions(
    conn: sqlite3.Connection, add_resume: ResumeFactory, current: str, new: str, code: str
) -> None:
    rid = add_resume(status=current)
    with pytest.raises(StatusChangeError) as err:
        change_status(conn, rid, new, operator_id=ADMIN)
    assert (err.value.http_status, err.value.code) == (400, code)
    assert status_of(conn, rid) == current


def test_not_found(conn: sqlite3.Connection) -> None:
    with pytest.raises(StatusChangeError) as err:
        change_status(conn, 999, "未錄取", operator_id=ADMIN)
    assert (err.value.http_status, err.value.code) == (404, "NOT_FOUND")


def test_archived_cannot_change(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(archived_at="2026-12-02 10:00:00", archive_reason="其他", archived_by=ADMIN)
    with pytest.raises(StatusChangeError) as err:
        change_status(conn, rid, "未錄取", operator_id=ADMIN)
    assert (err.value.http_status, err.value.code) == (409, "ARCHIVED")


def test_concurrent_change_is_not_overwritten(
    conn: sqlite3.Connection, add_resume: ResumeFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """讀到狀態之後、寫入之前，別人先改成「未錄取」：不可蓋掉對方，回 409。"""
    from backend.features.resumes import status as status_module

    rid = add_resume(status="面試中")
    original_load = status_module._load

    def load_then_someone_else_changes(c: sqlite3.Connection, resume_id: int) -> sqlite3.Row:
        row = original_load(c, resume_id)
        c.execute("UPDATE resumes SET status = '未錄取', updated_by = ? WHERE id = ?", (RECRUITER_A, resume_id))
        return row

    monkeypatch.setattr(status_module, "_load", load_then_someone_else_changes)
    with pytest.raises(StatusChangeError) as err:
        change_status(conn, rid, "已錄取", operator_id=ADMIN)
    assert (err.value.http_status, err.value.code) == (409, "CONFLICT")
    assert status_of(conn, rid) == "未錄取"


def test_does_not_commit(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    """呼叫端決定交易：rollback 後狀態與紀錄都不留下。"""
    rid = add_resume(status="面試中")
    change_status(conn, rid, "已錄取", operator_id=ADMIN)
    conn.rollback()
    assert status_of(conn, rid) == "面試中"
    assert [h[0] for h in history(conn, rid)] == ["建立"]


def test_system_change_has_no_operator(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    mark_forwarded(conn, rid, operator_id=None)
    conn.commit()
    assert history(conn, rid)[-1] == ("狀態變更", None, "待篩選", "已轉寄主管")


# ---------- 轉寄（阿圭呼叫） ----------


def test_mark_forwarded_from_pending(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="待篩選")
    assert mark_forwarded(conn, rid, operator_id=RECRUITER_A) == "已轉寄主管"
    conn.commit()
    assert status_of(conn, rid) == "已轉寄主管"
    assert history(conn, rid)[-1] == ("狀態變更", RECRUITER_A, "待篩選", "已轉寄主管")


@pytest.mark.parametrize("current", ["已轉寄主管", "面試中", "已錄取", "未錄取"])
def test_mark_forwarded_keeps_other_statuses(
    conn: sqlite3.Connection, add_resume: ResumeFactory, current: str
) -> None:
    rid = add_resume(status=current)
    assert mark_forwarded(conn, rid, operator_id=RECRUITER_A) == current
    conn.commit()
    assert status_of(conn, rid) == current
    assert [h[0] for h in history(conn, rid)] == ["建立"]  # 沒有多寫狀態紀錄


def test_mark_forwarded_rejects_archived(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(archived_at="2026-12-02 10:00:00", archive_reason="其他", archived_by=ADMIN)
    with pytest.raises(StatusChangeError) as err:
        mark_forwarded(conn, rid, operator_id=RECRUITER_A)
    assert err.value.code == "ARCHIVED"


# ---------- 還原（欣芮）：不需要呼叫狀態變更，狀態自然回到封存前 ----------


def test_restore_keeps_status_before_archive(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="面試中")
    conn.execute(
        "UPDATE resumes SET archived_at = '2026-12-05 10:00:00', archive_reason = '其他', archived_by = ? WHERE id = ?",
        (ADMIN, rid),
    )
    conn.execute(
        "UPDATE resumes SET archived_at = NULL, archive_reason = NULL, archived_by = NULL, updated_by = ? WHERE id = ?",
        (RECRUITER_A, rid),
    )
    conn.commit()
    assert status_of(conn, rid) == "面試中"
    assert history(conn, rid)[-2:] == [("封存", ADMIN, "面試中", "面試中"), ("還原", RECRUITER_A, "面試中", "面試中")]
