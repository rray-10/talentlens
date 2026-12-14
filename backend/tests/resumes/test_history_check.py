# 歷史比對：依 Email 或手機同一人撈出投遞、面試、任職、黑名單；黑名單原因不回傳
from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from .conftest import ADMIN, JOB_A, RECRUITER_A, ResumeFactory, as_user


def _history(conn: sqlite3.Connection, **fields: object) -> None:
    cols = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    conn.execute(f"INSERT INTO candidate_history ({cols}) VALUES ({marks})", list(fields.values()))
    conn.commit()


def test_matches_by_email_or_phone_and_groups_kinds(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A, email="same@example.com", phone="0912345678")
    _history(conn, kind="投遞", email="same@example.com", occurred_on="2025-03-10", job_title="行銷企劃", outcome="非錄取")
    _history(conn, kind="面試", phone="0912345678", occurred_on="2025-06-02", job_title="業務專員", outcome="未錄取")
    _history(conn, kind="任職", email="same@example.com", occurred_on="2022-01-03", ended_on="2024-06-30", job_title="後端工程師", outcome="離職")
    _history(conn, kind="投遞", email="other@example.com", occurred_on="2025-01-01", job_title="不相干", outcome="非錄取")

    body = client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_A)).json()
    check = body["history_check"]
    assert [a["job_title"] for a in check["applications"]] == ["行銷企劃"]
    # 面試紀錄（未錄取）＋ 投遞的非錄取（推定有面試）
    assert [i["outcome"] for i in check["interviews"]] == ["未錄取", "非錄取"]
    assert check["employment"] == [{"date": "2022-01-03", "ended_on": "2024-06-30", "job_title": "後端工程師", "outcome": "離職"}]
    assert check["blacklist_hit"] is False


def test_blacklist_hit_does_not_return_reason(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A, email="black@example.com", phone="0977000111")
    _history(conn, kind="黑名單", email="black@example.com", note="機密原因：不得外流")
    res = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN))
    check = res.json()["history_check"]
    assert check["blacklist_hit"] is True
    assert "機密原因" not in res.text
    assert "note" not in check


def test_inactive_entries_are_ignored(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A, email="old@example.com", phone="0988000222")
    _history(conn, kind="黑名單", email="old@example.com", active=0)
    check = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()["history_check"]
    assert check["blacklist_hit"] is False


def test_non_hire_application_counts_as_interview(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    # 投遞的結果是非錄取，在本系統只會發生在面試之後，所以面試過也要列出
    rid = add_resume(job_id=JOB_A, email="nh@example.com", phone="0933444555")
    _history(conn, kind="投遞", email="nh@example.com", occurred_on="2025-03-10", job_title="行銷企劃", outcome="非錄取")
    check = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()["history_check"]
    assert [i["job_title"] for i in check["interviews"]] == ["行銷企劃"]
    assert [a["job_title"] for a in check["applications"]] == ["行銷企劃"]
