# 履歷人工編輯：一次儲存、權限、結案唯讀、欄位檢查、人工修改標記、解析失敗自動清除、存取紀錄只留一筆
from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from backend.features.importer import store
from backend.features.importer.models import ParsedResume, WorkExperience
from backend.features.resumes import edit

from .conftest import ADMIN, JOB_A, MANAGER_A, RECRUITER_A, ResumeFactory, as_user

REQUIRED = {"name": "王小華", "phone": "0912345678", "email": "wang@example.com", "school": "某大學",
            "major": "資訊工程", "degree": "學士"}


def _patch(client: TestClient, rid: int, changes: dict, user: int = ADMIN):
    return client.patch(f"/api/resumes/{rid}/fields", json={"changes": changes}, headers=as_user(user))


def _edit_logs(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM access_logs WHERE action = 'resume_edit'").fetchone()[0]


def test_save_many_fields_in_one_request_and_marks_them_manual(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A, name="舊名字", school=None)
    res = _patch(client, rid, {"name": "新名字", "school": "某大學", "residence": "台北市"})
    assert res.status_code == 200, res.text
    assert set(res.json()["changed"]) == {"name", "school", "residence"}
    row = conn.execute("SELECT name, school, residence FROM resumes WHERE id = ?", (rid,)).fetchone()
    assert (row["name"], row["school"], row["residence"]) == ("新名字", "某大學", "台北市")
    manual = {r[0] for r in conn.execute("SELECT field FROM resume_manual_fields WHERE resume_id = ?", (rid,))}
    assert manual == {"name", "school", "residence"}
    # 一次儲存只寫入一筆存取紀錄，且不含欄位內容
    assert _edit_logs(conn) == 1
    assert "新名字" not in str([tuple(r) for r in conn.execute("SELECT * FROM access_logs WHERE action = 'resume_edit'")])


def test_no_change_writes_nothing_and_no_log(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A, name="王小華")
    res = _patch(client, rid, {"name": "王小華"})
    assert res.status_code == 200 and res.json()["changed"] == []
    assert _edit_logs(conn) == 0
    assert conn.execute("SELECT COUNT(*) FROM resume_manual_fields").fetchone()[0] == 0


def test_closed_resume_is_read_only(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A, closed_at="2026-12-05 10:00:00", close_reason="未回覆",
                     pre_close_match_result="不符合")
    res = _patch(client, rid, {"name": "新名字"})
    assert res.status_code == 409 and res.json()["code"] == "ALREADY_CLOSED"


def test_manager_cannot_edit(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A)
    assert _patch(client, rid, {"name": "新名字"}, user=MANAGER_A).status_code == 403


def test_invalid_values_are_rejected(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A)
    assert _patch(client, rid, {"email": "not-an-email"}).json()["code"] == "INVALID_FIELD"
    assert _patch(client, rid, {"phone": "12345"}).json()["code"] == "INVALID_FIELD"
    assert _patch(client, rid, {"work_type": "全職"}).json()["code"] == "INVALID_FIELD"
    assert _patch(client, rid, {"match_result": "符合"}).json()["code"] == "INVALID_FIELD"  # 不可編輯的欄位
    assert _patch(client, rid, {"autobiography": "改寫"}).json()["code"] == "INVALID_FIELD"  # 自傳不可編輯
    assert _patch(client, rid, {"email": "Mixed@Example.com"}).status_code == 200  # 自動轉小寫


def test_lists_are_replaced_as_a_whole(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A, skills=("Excel",))
    work = [{"company": "甲公司", "title": "專員", "start_month": "2020-01", "end_month": "2021-06",
             "is_current": False, "industry": "零售", "company_size": None, "description": "客服"}]
    res = _patch(client, rid, {"work_experiences": work, "skills": ["Python", "Python", "SQL"],
                               "languages": [{"language": "英文", "listening": "中", "speaking": None,
                                              "reading": None, "writing": None}]})
    assert res.status_code == 200, res.text
    assert conn.execute("SELECT company, end_month FROM work_experiences WHERE resume_id = ?", (rid,)).fetchone()[0:2] == (
        "甲公司", "2021-06")
    assert [r[0] for r in conn.execute("SELECT skill FROM resume_skills WHERE resume_id = ? ORDER BY rowid", (rid,))] == [
        "Python", "SQL"]
    assert conn.execute("SELECT language FROM resume_languages WHERE resume_id = ?", (rid,)).fetchone()[0] == "英文"
    bad = _patch(client, rid, {"work_experiences": [{"company": "x", "start_month": "2021/01"}]})
    assert bad.json()["code"] == "INVALID_FIELD"


def test_experience_range_updates_min_years(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A)
    _patch(client, rid, {"experience_range": "3~4年"})
    assert conn.execute("SELECT experience_min_years FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == 3


def test_parse_failure_cleared_when_required_fields_complete(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A, parse_failed=1, name=None, email=None, phone=None, school=None, major=None,
                     degree=None, completeness=None)
    res = _patch(client, rid, {**REQUIRED, "work_experiences": [{"company": "甲", "title": "專員"}],
                               "skills": ["Excel"]})
    assert res.status_code == 200, res.text
    row = conn.execute("SELECT parse_failed, completeness FROM resumes WHERE id = ?", (rid,)).fetchone()
    assert row["parse_failed"] == 0 and row["completeness"] == "完整"


def test_parse_failure_kept_while_required_missing(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A, parse_failed=1, name=None, degree=None, completeness=None)
    _patch(client, rid, {"name": "王小華"})  # 最高學歷仍缺
    assert conn.execute("SELECT parse_failed FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == 1
    _patch(client, rid, {"degree": "學士"})  # 必要欄位齊全，清除不完整標記
    assert conn.execute("SELECT parse_failed FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == 0


def test_only_unentered_resumes_are_reevaluated(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    # 已進入流程的履歷不會因為儲存而改流程
    in_flow = add_resume(job_id=JOB_A, match_result="符合", stage="已聯繫")
    _patch(client, in_flow, {"residence": "台中市"})
    row = conn.execute("SELECT match_result, stage FROM resumes WHERE id = ?", (in_flow,)).fetchone()
    assert (row["match_result"], row["stage"]) == ("符合", "已聯繫")


def test_reimport_does_not_overwrite_manual_field_and_force_apply_works(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A, name="王小華", email="wang@example.com")
    _patch(client, rid, {"name": "人資修正"})
    incoming = ParsedResume(source="104", name="匯入的名字", email="wang@example.com", experiences=[
        WorkExperience(company="乙公司", title="助理", start_month="2019-01", end_month="2020-01")], skills=["Word"])
    store._replace_content(conn, rid, incoming, "2026-12-07 10:00:00")
    conn.commit()
    assert conn.execute("SELECT name FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == "人資修正"
    conflicts = {r["field"]: r["imported_value"] for r in conn.execute(
        "SELECT field, imported_value FROM resume_import_conflicts WHERE resume_id = ?", (rid,))}
    assert '"匯入的名字"' in conflicts["name"]
    assert "work_experiences" not in conflicts  # 沒有人工修改的經歷照常匯入
    assert [r[0] for r in conn.execute("SELECT skill FROM resume_skills WHERE resume_id = ?", (rid,))] == ["Word"]
    detail = client.get(f"/api/resumes/{rid}", headers=as_user(ADMIN)).json()
    assert detail["manual_fields"] == ["name"]
    assert [c["field"] for c in detail["import_conflicts"]] == ["name"]
    # 執意覆蓋：套用匯入的值，該欄位不再是人工修改
    res = client.post(f"/api/resumes/{rid}/import-conflicts/name/apply", headers=as_user(ADMIN))
    assert res.status_code == 200
    assert conn.execute("SELECT name FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == "匯入的名字"
    assert conn.execute("SELECT COUNT(*) FROM resume_import_conflicts WHERE resume_id = ?", (rid,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM resume_manual_fields WHERE resume_id = ? AND field = 'name'", (rid,)).fetchone()[0] == 0


def test_detail_shows_edit_permission(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    open_rid = add_resume(job_id=JOB_A)
    closed_rid = add_resume(job_id=JOB_A, closed_at="2026-12-05 10:00:00", close_reason="未回覆",
                            pre_close_match_result="不符合")
    assert client.get(f"/api/resumes/{open_rid}", headers=as_user(RECRUITER_A)).json()["can_edit_fields"] is True
    assert client.get(f"/api/resumes/{closed_rid}", headers=as_user(RECRUITER_A)).json()["can_edit_fields"] is False


def test_edit_appears_in_detail_history_without_field_content(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    # 人工編輯要出現在詳情的操作紀錄（事件「編輯」、操作人），且不含欄位內容
    rid = add_resume(job_id=JOB_A, name="舊名字", school=None)
    assert _patch(client, rid, {"name": "祕密新名字"}, user=ADMIN).status_code == 200
    history = client.get(f"/api/resumes/{rid}", headers=as_user(RECRUITER_A)).json()["status_history"]
    edits = [h for h in history if h["event"] == "編輯"]
    assert len(edits) == 1
    assert edits[0]["operator"] is not None
    assert edits[0]["note"] == "編輯履歷"
    assert "祕密新名字" not in str(history)


def test_incomplete_unentered_resume_is_reset_to_pending(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    # 尚未進入流程的履歷若變成不完整（例如學歷被清空），舊的配對結果撤回為待確認，不再進入比對
    from backend.features.resumes.matching import evaluate_resume

    rid = add_resume(job_id=JOB_A, match_result="符合")
    conn.execute("INSERT INTO resume_match_results (resume_id, condition_id, verdict, rule_version, evaluated_at)"
                 " SELECT ?, id, '符合', 1, datetime('now') FROM job_conditions WHERE job_id = ? LIMIT 1", (rid, JOB_A))
    conn.execute("UPDATE resumes SET degree = NULL WHERE id = ?", (rid,))
    conn.commit()
    assert evaluate_resume(conn, rid, reevaluate=True) is None
    row = conn.execute("SELECT match_result FROM resumes WHERE id = ?", (rid,)).fetchone()
    assert row["match_result"] == "待確認"
    assert conn.execute("SELECT COUNT(*) FROM resume_match_results WHERE resume_id = ?", (rid,)).fetchone()[0] == 0
