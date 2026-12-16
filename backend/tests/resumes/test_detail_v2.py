"""改版後的履歷詳情（P04）：配對結果與引用段落、投遞版本、轉介來源、流程與結案狀態。（合成資料）"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .conftest import ADMIN, JOB_A, RECRUITER_B, as_user

TAIPEI = timezone(timedelta(hours=8))


def _days_ago(days: int) -> str:
    return (datetime.now(TAIPEI) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def _condition(conn, job_id: int, kind: str, value: str, type_: str = "必要") -> int:
    batch = conn.execute(
        "INSERT INTO job_condition_batches (file_name, uploaded_by, row_count) VALUES ('t.xlsx', ?, 1)", (ADMIN,)
    ).lastrowid
    cid = conn.execute(
        "INSERT INTO job_conditions (job_id, type, kind, operator, value, raw_text, import_batch_id, source_row)"
        " VALUES (?, ?, ?, '>=', ?, ?, ?, 2)",
        (job_id, type_, kind, value, f"{kind}：{value}", batch),
    ).lastrowid
    return int(cid)


def test_detail_returns_match_deliveries_and_stage(client, add_resume, conn):
    rid = add_resume(received_at=_days_ago(4), match_result="符合", stage="已聯繫", job_id=JOB_A)
    cond = _condition(conn, JOB_A, "學歷", "大學")
    conn.execute(
        "INSERT INTO resume_match_results (resume_id, condition_id, verdict, reason, evidence)"
        " VALUES (?, ?, '符合', '學歷通過', '○○大學 資訊工程 學士')",
        (rid, cond),
    )
    email_old = conn.execute(
        "INSERT INTO emails (resume_id, kind, sender, received_at) VALUES (?, '應徵', 'a@example.com', ?)",
        (rid, _days_ago(4)),
    ).lastrowid
    email_new = conn.execute(
        "INSERT INTO emails (resume_id, kind, sender, received_at) VALUES (?, '應徵', 'a@example.com', ?)",
        (rid, _days_ago(1)),
    ).lastrowid
    conn.execute(
        "INSERT INTO resume_deliveries (resume_id, email_id, platform, applied_at, received_at)"
        " VALUES (?, ?, '104', ?, ?)", (rid, email_old, _days_ago(4), _days_ago(4)),
    )
    conn.execute(
        "INSERT INTO resume_deliveries (resume_id, email_id, platform, applied_at, received_at)"
        " VALUES (?, ?, '111', ?, ?)", (rid, email_new, _days_ago(1), _days_ago(1)),
    )
    conn.commit()

    body = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()
    assert body["resume"]["stage"] == "已聯繫"
    # 第一列為黑名單（非條件），條件列從第二列開始
    assert body["match_results"][0]["kind"] == "黑名單"
    assert body["match_results"][1]["evidence"] == "○○大學 資訊工程 學士"
    latest = [d for d in body["deliveries"] if d["is_latest"]]
    assert len(latest) == 1 and latest[0]["platform"] == "111"
    assert body["allowed_stages"] == ["待聯繫", "已安排面試", "錄取", "未錄取"]
    assert body["can_close"] is True and body["can_restore"] is False
    assert "nationality" not in body["resume"] and "status" not in body["resume"]


def test_closed_resume_cannot_change_stage_and_can_restore(client, add_resume, conn):
    rid = add_resume(
        received_at=_days_ago(10), match_result="符合", stage="錄取",
        closed_at=_days_ago(1), close_reason="已錄取", pre_close_match_result="符合",
        pre_close_stage="已安排面試",
    )
    conn.commit()
    body = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()
    assert body["closed"] is True
    assert body["allowed_stages"] == []
    assert body["can_restore"] is True


def test_referred_resume_links_back_to_source(client, add_resume, conn):
    source = add_resume(received_at=_days_ago(6), match_result="不符合", job_id=JOB_A)
    target = add_resume(
        received_at=_days_ago(2), job_id=2, origin="轉介", referred_from_id=source,
        match_result="待確認",
    )
    conn.commit()
    body = client.get(f"/api/resumes/{target}", headers=as_user(ADMIN)).json()
    assert body["referred_from"]["id"] == source
    assert body["referred_from"]["accessible"] is True


def test_recruiter_cannot_see_other_jobs_detail(client, add_resume, conn):
    rid = add_resume(received_at=_days_ago(3), job_id=2, match_result="待確認")  # 職缺 2 由招募專員 B 負責
    conn.commit()
    res = client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_B))
    assert res.status_code == 200
    from .conftest import RECRUITER_A
    assert client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_A)).status_code == 403
