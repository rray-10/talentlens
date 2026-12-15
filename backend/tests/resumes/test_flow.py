"""流程、結案、還原、人工審核的規則與存取紀錄（合成資料）。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .conftest import ADMIN, JOB_A, RECRUITER_A, RECRUITER_B, as_user

TAIPEI = timezone(timedelta(hours=8))


def _now() -> str:
    return datetime.now(TAIPEI).strftime("%Y-%m-%d %H:%M:%S")


def _in_flow(add_resume, stage="待聯繫", **extra):
    return add_resume(received_at=_now(), job_id=JOB_A, match_result="符合", stage=stage, **extra)


def test_stage_moves_forward_without_note(client, add_resume, conn):
    rid = _in_flow(add_resume)
    conn.commit()
    res = client.post(f"/api/resumes/{rid}/stage", json={"stage": "已聯繫"}, headers=as_user(ADMIN))
    assert res.status_code == 200 and res.json()["stage"] == "已聯繫"


def test_backward_move_requires_note(client, add_resume, conn):
    rid = _in_flow(add_resume, stage="已安排面試")
    conn.commit()
    res = client.post(f"/api/resumes/{rid}/stage", json={"stage": "已聯繫"}, headers=as_user(ADMIN))
    assert res.status_code == 400 and res.json()["code"] == "NOTE_REQUIRED"
    res = client.post(
        f"/api/resumes/{rid}/stage", json={"stage": "已聯繫", "note": "面試改期，先回到已聯繫"}, headers=as_user(ADMIN)
    )
    assert res.status_code == 200
    history = conn.execute(
        "SELECT event, source, old_value, new_value, note FROM status_history WHERE resume_id = ? ORDER BY id DESC LIMIT 1",
        (rid,),
    ).fetchone()
    assert (history["event"], history["source"], history["old_value"], history["new_value"]) == (
        "流程變更", "手動", "已安排面試", "已聯繫",
    )


def test_hiring_closes_and_restore_returns_to_previous_stage(client, add_resume, conn):
    rid = _in_flow(add_resume, stage="已安排面試")
    conn.commit()
    res = client.post(f"/api/resumes/{rid}/stage", json={"stage": "錄取"}, headers=as_user(ADMIN))
    assert res.json() == {"id": rid, "match_result": "符合", "stage": "錄取", "closed": True, "close_reason": "已錄取"}
    row = conn.execute("SELECT pre_close_match_result, pre_close_stage FROM resumes WHERE id = ?", (rid,)).fetchone()
    assert (row["pre_close_match_result"], row["pre_close_stage"]) == ("符合", "已安排面試")

    # 結案中不可改流程
    res = client.post(f"/api/resumes/{rid}/stage", json={"stage": "已聯繫", "note": "x"}, headers=as_user(ADMIN))
    assert res.status_code == 409 and res.json()["code"] == "RESUME_CLOSED"

    # 還原：回到結案前的流程，結案欄位清除
    res = client.post(f"/api/resumes/{rid}/restore", headers=as_user(ADMIN))
    assert res.status_code == 200 and res.json()["stage"] == "已安排面試" and res.json()["closed"] is False
    row = conn.execute("SELECT closed_at, pre_close_stage FROM resumes WHERE id = ?", (rid,)).fetchone()
    assert row["closed_at"] is None and row["pre_close_stage"] is None


def test_not_matched_cannot_enter_flow(client, add_resume, conn):
    rid = add_resume(received_at=_now(), job_id=JOB_A, match_result="不符合")
    conn.commit()
    res = client.post(f"/api/resumes/{rid}/stage", json={"stage": "待聯繫"}, headers=as_user(ADMIN))
    assert res.status_code == 400 and res.json()["code"] == "NOT_IN_FLOW"


def test_manual_close_keeps_result_and_stage(client, add_resume, conn):
    rid = _in_flow(add_resume, stage="已聯繫")
    conn.commit()
    bad = client.post(f"/api/resumes/{rid}/close", json={"reason": "已錄取"}, headers=as_user(ADMIN))
    assert bad.status_code == 400  # 已錄取只由流程產生
    res = client.post(
        f"/api/resumes/{rid}/close", json={"reason": "求職者婉拒", "note": "電話中婉拒"}, headers=as_user(ADMIN)
    )
    assert res.status_code == 200 and res.json()["closed"] is True
    row = conn.execute("SELECT match_result, stage, pre_close_stage FROM resumes WHERE id = ?", (rid,)).fetchone()
    assert (row["match_result"], row["stage"], row["pre_close_stage"]) == ("符合", "已聯繫", "已聯繫")


def test_manual_review_only_for_pending(client, add_resume, conn):
    pending = add_resume(received_at=_now(), job_id=JOB_A, match_result="待確認")
    conn.commit()
    res = client.post(
        f"/api/resumes/{pending}/match-review", json={"verdict": "符合", "reason": ""}, headers=as_user(ADMIN)
    )
    assert res.status_code == 400 and res.json()["code"] == "REASON_REQUIRED"
    res = client.post(
        f"/api/resumes/{pending}/match-review",
        json={"verdict": "符合", "reason": "週末可配合，符合排班需求"},
        headers=as_user(ADMIN),
    )
    assert res.status_code == 200 and res.json()["match_result"] == "符合" and res.json()["stage"] == "待聯繫"
    again = client.post(
        f"/api/resumes/{pending}/match-review", json={"verdict": "不符合", "reason": "x"}, headers=as_user(ADMIN)
    )
    assert again.status_code == 409 and again.json()["code"] == "NOT_PENDING"


def test_recruiter_outside_scope_is_forbidden(client, add_resume, conn):
    rid = _in_flow(add_resume)  # 職缺 A 由招募專員 A 負責
    conn.commit()
    res = client.post(f"/api/resumes/{rid}/stage", json={"stage": "已聯繫"}, headers=as_user(RECRUITER_B))
    assert res.status_code == 403
    ok = client.post(f"/api/resumes/{rid}/stage", json={"stage": "已聯繫"}, headers=as_user(RECRUITER_A))
    assert ok.status_code == 200


def test_actions_write_access_logs_without_content(client, add_resume, conn):
    rid = _in_flow(add_resume, stage="已安排面試")
    conn.commit()
    client.post(f"/api/resumes/{rid}/stage", json={"stage": "錄取"}, headers=as_user(ADMIN))
    client.post(f"/api/resumes/{rid}/restore", headers=as_user(ADMIN))
    actions = [r["action"] for r in conn.execute(
        "SELECT action FROM access_logs WHERE target_id = ? AND target_type = 'resume' ORDER BY id", (rid,)
    )]
    assert actions == ["stage_change", "close", "restore"]
    # 存取紀錄只含動作與對象，不含履歷內容
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(access_logs)")}
    assert not cols & {"note", "content", "reason", "email", "name"}


def test_unmatched_cannot_be_set_by_manual_close(client, add_resume, conn):
    rid = _in_flow(add_resume, stage="已聯繫")
    conn.commit()
    res = client.post(f"/api/resumes/{rid}/close", json={"reason": "未錄取"}, headers=as_user(ADMIN))
    assert res.status_code == 400 and res.json()["code"] == "INVALID_REASON"
