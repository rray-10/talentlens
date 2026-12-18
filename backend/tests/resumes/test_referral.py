# 轉介：可轉介職缺、建立轉介、更新狀態、聯繫求職者，以及求職者同意後才能轉介成立
from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from backend.features.resumes import referral

from .conftest import ADMIN, JOB_A, JOB_B, RECRUITER_A, ResumeFactory, as_user


def _skill_condition(conn: sqlite3.Connection, job_id: int, keyword: str) -> None:
    batch = conn.execute(
        "INSERT INTO job_condition_batches (file_name, uploaded_by, row_count) VALUES ('t.xlsx', ?, 1)", (ADMIN,)
    ).lastrowid
    conn.execute(
        "INSERT INTO job_conditions (job_id, type, kind, operator, value, raw_text, import_batch_id, source_row)"
        " VALUES (?, '必要', '技能關鍵字', NULL, ?, ?, ?, 2)",
        (job_id, keyword, f"技能關鍵字：{keyword}", batch),
    )
    conn.commit()


def _referral(client: TestClient, rid: int, job_id: int = JOB_B) -> int:
    res = client.post(f"/api/resumes/{rid}/referrals", json={"target_job_id": job_id}, headers=as_user(RECRUITER_A))
    assert res.status_code == 200, res.text
    return res.json()["id"]


def _set_status(client: TestClient, rid: int, ref: int, status: str) -> None:
    # 狀態跟著聯繫結果走：記錄一次聯繫即可
    res = client.post(
        f"/api/resumes/{rid}/referrals/{ref}/contacts",
        json={"channel": "電話", "result": status},
        headers=as_user(RECRUITER_A),
    )
    assert res.status_code == 200, res.text


def test_eligible_targets_need_all_required_conditions(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    assert [j["id"] for j in referral.eligible_target_jobs(conn, rid)] == [JOB_B]
    no_skill = add_resume(job_id=JOB_A, match_result="不符合", skills=("Excel",))
    assert referral.eligible_target_jobs(conn, no_skill) == []


def test_open_resumes_of_any_result_can_be_referred(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    """A12：所有未結案的履歷都可轉介（待確認、符合、不符合）。"""
    _skill_condition(conn, JOB_B, "Figma")
    for result in ("待確認", "符合", "不符合"):
        rid = add_resume(job_id=JOB_A, match_result=result, skills=("Figma",))
        assert [j["id"] for j in referral.eligible_target_jobs(conn, rid)] == [JOB_B], result


def test_detail_lists_eligible_jobs_for_any_open_result(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    """A12：符合的履歷也要在詳情的轉介區塊列出可轉介的職缺（之前只列不符合者）。"""
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="符合", skills=("Figma",))
    res = client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_A))
    assert res.status_code == 200, res.text
    targets = [(ref["target_job_id"], ref["status"]) for ref in res.json()["referrals"]]
    assert targets == [(JOB_B, "未回覆")]


def test_closed_resumes_cannot_be_referred(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    conn.execute("UPDATE resumes SET closed_at = '2026-12-01 10:00:00', close_reason = '其他', pre_close_match_result = '不符合' WHERE id = ?", (rid,))
    assert referral.eligible_target_jobs(conn, rid) == []


def test_blacklisted_resume_is_rejected_and_cannot_be_referred(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    """A9：黑名單是必要條件；命中即不符合，且不能轉介。"""
    _skill_condition(conn, JOB_B, "Figma")
    _skill_condition(conn, JOB_A, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="待確認", skills=("Figma",))
    email = conn.execute("SELECT email FROM resumes WHERE id = ?", (rid,)).fetchone()["email"]
    conn.execute(
        "INSERT INTO candidate_history (email, name, blacklisted) VALUES (?, '黑名單測試', 1)", (email,)
    )
    assert referral.eligible_target_jobs(conn, rid) == []
    from backend.features.resumes.matching import evaluate_resume
    assert evaluate_resume(conn, rid, reevaluate=True) == "不符合"


def test_create_referral_api_and_duplicate(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    res = client.get(f"/api/resumes/{rid}/referral-targets", headers=as_user(RECRUITER_A))
    assert res.status_code == 200 and [i["id"] for i in res.json()["items"]] == [JOB_B]
    ref_id = _referral(client, rid)
    # 同一職缺重複建立：回傳既有的那一筆（冪等），不會新增第二筆
    again = client.post(f"/api/resumes/{rid}/referrals", json={"target_job_id": JOB_B}, headers=as_user(RECRUITER_A))
    assert again.status_code == 200 and again.json() == {"id": ref_id, "created": False}
    assert conn.execute("SELECT COUNT(*) FROM referrals WHERE source_resume_id = ?", (rid,)).fetchone()[0] == 1
    bad = client.post(f"/api/resumes/{rid}/referrals", json={"target_job_id": JOB_A}, headers=as_user(RECRUITER_A))
    assert bad.status_code == 400 and bad.json()["code"] == "INVALID_TARGET"


def test_contact_result_sets_status_and_is_logged(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    ref = _referral(client, rid)
    res = client.post(
        f"/api/resumes/{rid}/referrals/{ref}/contacts",
        json={"channel": "電話", "result": "未回覆", "note": "未接，改日再試"},
        headers=as_user(RECRUITER_A),
    )
    assert res.status_code == 200, res.text
    assert conn.execute("SELECT status FROM referrals WHERE id = ?", (ref,)).fetchone()["status"] == "未回覆"
    _set_status(client, rid, ref, "求職者婉拒")
    assert conn.execute("SELECT status FROM referrals WHERE id = ?", (ref,)).fetchone()["status"] == "求職者婉拒"
    _set_status(client, rid, ref, "求職者同意")
    assert conn.execute("SELECT status FROM referrals WHERE id = ?", (ref,)).fetchone()["status"] == "求職者同意"
    assert conn.execute("SELECT COUNT(*) FROM referral_contacts WHERE referral_id = ?", (ref,)).fetchone()[0] == 3


def test_status_defaults_to_not_replied_until_contact(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    ref = _referral(client, rid)
    body = client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_A)).json()
    assert body["referrals"][0]["status"] == "未回覆"  # 尚未聯繫的預設狀態
    _set_status(client, rid, ref, "未回覆")
    body = client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_A)).json()
    assert body["referrals"][0]["status"] == "未回覆"


def test_contact_rejects_bad_channel_and_result(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    ref = _referral(client, rid)
    bad_channel = client.post(f"/api/resumes/{rid}/referrals/{ref}/contacts", json={"channel": "LINE", "result": "未回覆"}, headers=as_user(RECRUITER_A))
    assert bad_channel.status_code == 400 and bad_channel.json()["code"] == "INVALID_CHANNEL"
    bad_result = client.post(f"/api/resumes/{rid}/referrals/{ref}/contacts", json={"channel": "電話", "result": "未接"}, headers=as_user(RECRUITER_A))
    assert bad_result.status_code == 400 and bad_result.json()["code"] == "INVALID_RESULT"


def test_convert_needs_acceptance_first(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    ref = _referral(client, rid)
    early = client.post(f"/api/resumes/{rid}/referrals/{ref}/convert", headers=as_user(RECRUITER_A))
    assert early.status_code == 409 and early.json()["code"] == "NOT_ACCEPTED"
    assert conn.execute("SELECT closed_at FROM resumes WHERE id = ?", (rid,)).fetchone()["closed_at"] is None


def test_convert_creates_target_resume_and_closes_source(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma", "Sketch"), school="某大學", name="王小華")
    ref = _referral(client, rid)
    _set_status(client, rid, ref, "求職者同意")
    res = client.post(f"/api/resumes/{rid}/referrals/{ref}/convert", headers=as_user(RECRUITER_A))
    assert res.status_code == 200, res.text
    new_id = res.json()["converted_resume_id"]

    new = conn.execute("SELECT * FROM resumes WHERE id = ?", (new_id,)).fetchone()
    assert (new["origin"], new["referred_from_id"], new["job_id"], new["name"]) == ("轉介", rid, JOB_B, "王小華")
    assert new["match_result"] == "符合" and new["stage"] == "已聯繫"  # 求職者同意後直接進入已聯繫
    assert sorted(r["skill"] for r in conn.execute("SELECT skill FROM resume_skills WHERE resume_id = ?", (new_id,))) == [
        "Figma", "Sketch"
    ]
    src = conn.execute("SELECT closed_at, close_reason, pre_close_match_result FROM resumes WHERE id = ?", (rid,)).fetchone()
    assert src["close_reason"] == "已轉介" and src["closed_at"] is not None and src["pre_close_match_result"] == "不符合"
    ref_row = conn.execute("SELECT status, converted_resume_id FROM referrals WHERE id = ?", (ref,)).fetchone()
    assert (ref_row["status"], ref_row["converted_resume_id"]) == ("求職者同意", new_id)

    again = client.post(f"/api/resumes/{rid}/referrals/{ref}/convert", headers=as_user(RECRUITER_A))
    assert again.status_code == 409
    blocked = client.post(
        f"/api/resumes/{rid}/referrals/{ref}/contacts", json={"channel": "電話", "result": "未回覆"}, headers=as_user(RECRUITER_A)
    )
    assert blocked.status_code == 409 and blocked.json()["code"] == "ALREADY_CONVERTED"

    detail = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()
    assert detail["referrals"][0]["converted_resume_id"] == new_id


def test_convert_refused_when_target_closed(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    ref = _referral(client, rid)
    _set_status(client, rid, ref, "求職者同意")
    conn.execute("UPDATE jobs SET is_open = 0 WHERE id = ?", (JOB_B,))
    conn.commit()
    res = client.post(f"/api/resumes/{rid}/referrals/{ref}/convert", headers=as_user(RECRUITER_A))
    assert res.status_code == 409 and res.json()["code"] == "TARGET_CLOSED"
    assert conn.execute("SELECT closed_at FROM resumes WHERE id = ?", (rid,)).fetchone()["closed_at"] is None


def test_manager_cannot_refer(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    res = client.post(f"/api/resumes/{rid}/referrals", json={"target_job_id": JOB_B}, headers=as_user(4))
    assert res.status_code == 403


def test_detail_lists_each_eligible_target_without_writing(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    # 可轉介職缺直接呈現在轉介區塊（沒有紀錄者為待建立）；讀取詳情不會寫入任何轉介紀錄
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    body = client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_A)).json()
    assert [(r["id"], r["target_job_id"], r["status"]) for r in body["referrals"]] == [(None, JOB_B, "未回覆")]
    assert body["referrals"][0]["fit"]["required_pass"] == body["referrals"][0]["fit"]["required_total"] == 1
    assert conn.execute("SELECT COUNT(*) FROM referrals").fetchone()[0] == 0
    # 第一次操作時才建立，之後同一筆
    ref = _referral(client, rid)
    body = client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_A)).json()
    assert [(r["id"], r["status"]) for r in body["referrals"]] == [(ref, "未回覆")]


def test_converted_resume_timeline_starts_at_contacted(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    # 轉介成立的新履歷直接進入「已聯繫」：原為不符合者沒有待聯繫列，時間軸上只有已聯繫有進入時間
    _skill_condition(conn, JOB_B, "Figma")
    rid = add_resume(job_id=JOB_A, match_result="不符合", skills=("Figma",))
    ref = _referral(client, rid)
    _set_status(client, rid, ref, "求職者同意")
    new_id = client.post(f"/api/resumes/{rid}/referrals/{ref}/convert", headers=as_user(RECRUITER_A)).json()["converted_resume_id"]
    body = client.get(f"/api/resumes/{new_id}", headers=as_user(ADMIN)).json()
    entered = {t["stage"]: t["entered_at"] for t in body["stage_timeline"]}
    assert entered["待聯繫"] is None
    assert entered["已聯繫"] is not None
    assert entered["已安排面試"] is None
    assert body["resume"]["stage"] == "已聯繫"
