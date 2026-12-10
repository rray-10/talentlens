# 狀態變更共用函式（給欣芮、阿圭呼叫的部分）
from __future__ import annotations

import sqlite3

import pytest

from backend.features.resumes.status import (
    StatusChangeError,
    change_status,
    manual_next_statuses,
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
