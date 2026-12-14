# 歷史比對：依 Email 或手機同一人撈出應徵、面試、任職紀錄與黑名單；黑名單原因不回傳
from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from .conftest import ADMIN, JOB_A, ResumeFactory, as_user


def _row(conn: sqlite3.Connection, **fields: object) -> None:
    cols = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    conn.execute(f"INSERT INTO candidate_history ({cols}) VALUES ({marks})", list(fields.values()))
    conn.commit()


def test_matches_by_email_or_phone_and_groups_records(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A, email="same@example.com", phone="0912345678")
    _row(conn, email="same@example.com", kind="應徵", start_on="2025-03-10", job_title="行銷企劃", outcome="未通過篩選")
    _row(conn, phone="0912345678", kind="應徵", start_on="2025-05-20", job_title="業務專員",
         interview_on="2025-06-02", outcome="未錄取")
    _row(conn, email="same@example.com", kind="任職", start_on="2022-01-03", end_on="2024-06-30", job_title="後端工程師")
    _row(conn, email="other@example.com", kind="應徵", start_on="2025-01-01", job_title="不相干", outcome="未錄取")

    check = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()["history_check"]
    assert [a["job_title"] for a in check["applications"]] == ["業務專員", "行銷企劃"]
    assert [(i["date"], i["outcome"]) for i in check["interviews"]] == [("2025-06-02", "未錄取")]
    assert check["employment"] == [{"date": "2022-01-03", "ended_on": "2024-06-30", "job_title": "後端工程師", "outcome": None}]
    assert check["blacklist_hit"] is False


def test_blacklist_hit_does_not_return_note(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A, email="black@example.com", phone="0977000111")
    _row(conn, email="black@example.com", blacklisted=1, note="機密原因：不得外流")
    res = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN))
    check = res.json()["history_check"]
    assert check["blacklist_hit"] is True
    assert "機密原因" not in res.text
    assert "note" not in check


def test_non_hire_application_is_listed_as_interview_only_when_dated(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    # 只有填了面試日期的應徵才列入面試紀錄；沒有面試日期的只在應徵紀錄
    rid = add_resume(job_id=JOB_A, email="nh@example.com", phone="0933444555")
    _row(conn, email="nh@example.com", kind="應徵", start_on="2025-03-10", job_title="行銷企劃", outcome="未通過篩選")
    check = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()["history_check"]
    assert [a["job_title"] for a in check["applications"]] == ["行銷企劃"]
    assert check["interviews"] == []


def test_blacklist_only_row_has_no_records(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A, email="bl@example.com", phone="0988000222")
    _row(conn, email="bl@example.com", blacklisted=1)
    check = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()["history_check"]
    assert (check["applications"], check["interviews"], check["employment"]) == ([], [], [])
    assert check["blacklist_hit"] is True
