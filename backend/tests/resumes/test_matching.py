"""配對判定：單一條件的判定、整體結果、資料庫寫入、提醒與人工審核（合成資料）。"""
from __future__ import annotations

import sqlite3

import pytest

from backend.features.resumes import matching
from backend.features.resumes.matching import Condition, Facts, evaluate_resume, judge, overall

from .conftest import ADMIN, JOB_A, RECRUITER_A, ResumeFactory


def cond(kind: str, value: str, type_: str = "必要", operator: str | None = None, unit: str | None = None) -> Condition:
    return Condition(1, type_, kind, operator, value, unit, f"{kind}：{value}")


def facts(**kw) -> Facts:
    base = dict(degree=None, skills=[], languages=[], certificates=None, experience_min_years=None,
                shifts=None, expected_amount=None, texts={})
    base.update(kw)
    return Facts(**base)


# ---------- 單一條件 ----------


def test_education_levels() -> None:
    f = facts(degree="學士")
    assert judge(cond("學歷", "大學"), f).verdict == "符合"
    assert judge(cond("學歷", "碩士"), f).verdict == "不符合"
    assert judge(cond("學歷", "大學"), facts()).verdict == "待確認"


def test_skill_match_in_skills_then_texts() -> None:
    assert judge(cond("技能關鍵字", "Java"), facts(skills=["Java", "MySQL"])).verdict == "符合"
    by_text = judge(cond("技能關鍵字", "客服系統"), facts(skills=["Excel"], texts={"自傳": "熟悉客服系統導入"}))
    assert by_text.verdict == "符合" and "自傳" in by_text.reason
    assert judge(cond("技能關鍵字", "Go"), facts(skills=["Excel"])).verdict == "不符合"
    assert judge(cond("技能關鍵字", "Go"), facts()).verdict == "待確認"


def test_language_level() -> None:
    langs = [("英文", 2)]
    assert judge(cond("語言", "英文 中"), facts(languages=langs)).verdict == "符合"
    assert judge(cond("語言", "英文 高"), facts(languages=langs)).verdict == "不符合"
    assert judge(cond("語言", "日文 中"), facts(languages=langs)).verdict == "不符合"
    assert judge(cond("語言", "英文 中"), facts()).verdict == "待確認"


def test_certificate_years_and_salary() -> None:
    assert judge(cond("證照", "TOEIC"), facts(certificates="TOEIC 800")).verdict == "符合"
    assert judge(cond("工作年資", "3", operator=">=", unit="年"), facts(experience_min_years=5)).verdict == "符合"
    assert judge(cond("工作年資", "3", operator=">=", unit="年"), facts(experience_min_years=1)).verdict == "不符合"
    assert judge(cond("工作年資", "3", operator=">=", unit="年"), facts()).verdict == "待確認"
    assert judge(cond("期望薪資", "50000", operator="<="), facts(expected_amount=45000)).verdict == "符合"
    assert judge(cond("期望薪資", "50000", operator="<="), facts(expected_amount=60000)).verdict == "不符合"


def test_shift_free_text_is_pending_unless_clear() -> None:
    assert judge(cond("可配合排班", "平日晚上"), facts(shifts="平日晚上、假日")).verdict == "符合"
    # 有否定就不判為符合，交給人工
    assert judge(cond("可配合排班", "平日晚上"), facts(shifts="週末可、平日晚上不行")).verdict == "待確認"
    assert judge(cond("自由文字", "有標案經驗"), facts()).verdict == "待確認"


def test_overall_only_required_conditions() -> None:
    assert overall([("必要", "符合"), ("加分", "不符合")]) == "符合"
    assert overall([("必要", "符合"), ("必要", "待確認")]) == "待確認"
    assert overall([("必要", "待確認"), ("必要", "不符合")]) == "不符合"
    assert overall([("加分", "符合")]) == "待確認"  # 沒有必要條件：不能判定


def test_stated_range_and_work_total() -> None:
    assert matching._stated_range("3~4年") == (3.0, 4.0)
    assert matching._stated_range("1年以下") == (0.0, 1.0)
    assert matching._stated_range("10年以上") == (10.0, 99.0)
    assert matching._stated_range(None) is None


# ---------- 資料庫 ----------


def _job_conditions(conn: sqlite3.Connection, job_id: int, *rows: tuple[str, str, str, str | None]) -> None:
    batch = conn.execute(
        "INSERT INTO job_condition_batches (file_name, uploaded_by, row_count) VALUES ('t.xlsx', ?, ?)", (ADMIN, len(rows))
    ).lastrowid
    for n, (type_, kind, value, operator) in enumerate(rows, start=2):
        conn.execute(
            "INSERT INTO job_conditions (job_id, type, kind, operator, value, raw_text, import_batch_id, source_row)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (job_id, type_, kind, operator, value, f"{kind}：{value}", batch, n),
        )
    conn.commit()


def test_evaluate_sets_result_stage_and_evidence(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _job_conditions(conn, JOB_A, ("必要", "學歷", "大學", ">="), ("必要", "技能關鍵字", "Java", "包含"))
    rid = add_resume(degree="學士", skills=("Java", "Spring"))
    assert evaluate_resume(conn, rid) == "符合"
    row = conn.execute("SELECT match_result, stage FROM resumes WHERE id = ?", (rid,)).fetchone()
    assert (row["match_result"], row["stage"]) == ("符合", "待聯繫")
    evidences = [r["evidence"] for r in conn.execute(
        "SELECT evidence FROM resume_match_results WHERE resume_id = ? ORDER BY condition_id", (rid,))]
    assert evidences == ["學士", "Java"]


def test_required_failure_makes_not_matched(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _job_conditions(conn, JOB_A, ("必要", "學歷", "碩士", ">="))
    rid = add_resume(degree="學士")
    assert evaluate_resume(conn, rid) == "不符合"
    assert conn.execute("SELECT match_result, stage FROM resumes WHERE id = ?", (rid,)).fetchone()[:] == ("不符合", None)


def test_manual_review_and_closed_are_not_reevaluated(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _job_conditions(conn, JOB_A, ("必要", "學歷", "大學", ">="))
    manual = add_resume(degree=None)
    conn.execute(
        "INSERT INTO resume_match_results (resume_id, condition_id, verdict, reason, is_manual, reviewed_by, reviewed_at)"
        " VALUES (?, (SELECT MIN(id) FROM job_conditions), '符合', '人工確認', 1, ?, '2026-12-10 10:00:00')",
        (manual, ADMIN),
    )
    conn.commit()
    assert evaluate_resume(conn, manual) is None
    closed = add_resume(degree="學士", match_result="待確認", closed_at="2026-12-09 10:00:00", close_reason="其他",
                        closed_by=ADMIN, pre_close_match_result="待確認")
    assert evaluate_resume(conn, closed) is None


def test_unassigned_or_no_conditions_is_not_evaluated(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_A)
    assert evaluate_resume(conn, rid) is None  # 職缺沒有條件
    pending = add_resume(job_id=None)
    assert evaluate_resume(conn, pending) is None


def test_reminders_commute_salary_and_years(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    _job_conditions(conn, JOB_A, ("必要", "學歷", "大學", ">="))
    conn.execute("UPDATE jobs SET work_location = '台北市中正區', salary_max = 40000, salary_unit = '月' WHERE id = ?", (JOB_A,))
    rid = add_resume(degree="學士", residence="高雄市", expected_salary_amount=50000,
                     experience_range="1年以下", available_date="2027-03-01",
                     received_at="2026-12-01 09:00:00")
    conn.execute(
        "INSERT INTO work_experiences (resume_id, company, title, start_month, end_month, is_current)"
        " VALUES (?, '甲', '工程師', '2015-01', '2020-12', 0)", (rid,))
    conn.commit()
    evaluate_resume(conn, rid)
    kinds = {r["kind"] for r in conn.execute("SELECT kind FROM resume_reminders WHERE resume_id = ?", (rid,))}
    assert kinds == {"通勤", "到職日", "期望薪資", "年資不一致"}


# ---------- 逐條件人工審核與重新判定 ----------


def test_per_condition_review_updates_overall_when_all_required_decided(
    conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    from backend.features.resumes.matching import review_condition

    _job_conditions(conn, JOB_A, ("必要", "證照", "TOEIC", None), ("必要", "學歷", "大學", ">="))
    rid = add_resume(degree="學士", certificates=None)
    assert evaluate_resume(conn, rid) == "待確認"
    cert = conn.execute(
        "SELECT condition_id FROM resume_match_results m JOIN job_conditions c ON c.id = m.condition_id"
        " WHERE m.resume_id = ? AND c.kind = '證照'", (rid,)).fetchone()[0]
    result = review_condition(conn, rid, cert, "符合", "履歷附件有成績單", ADMIN)
    assert result["match_result"] == "符合" and result["stage"] == "待聯繫" and result["pending_conditions"] == 0
    row = conn.execute("SELECT is_manual, reviewed_by, reason FROM resume_match_results WHERE resume_id = ? AND condition_id = ?",
                       (rid, cert)).fetchone()
    assert (row["is_manual"], row["reviewed_by"], row["reason"]) == (1, ADMIN, "履歷附件有成績單")
    events = [r["event"] for r in conn.execute("SELECT event FROM status_history WHERE resume_id = ? ORDER BY id", (rid,))]
    # 人工審核後進入流程：歷程有「人工審核」與「待聯繫」（符合即進入流程）
    assert events[-2:] == ["人工審核", "流程變更"]


def test_review_requires_reason_and_rejects_closed(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    from backend.features.resumes.matching import review_condition

    _job_conditions(conn, JOB_A, ("必要", "證照", "TOEIC", None))
    rid = add_resume(certificates=None)
    evaluate_resume(conn, rid)
    cond = conn.execute("SELECT condition_id FROM resume_match_results WHERE resume_id = ?", (rid,)).fetchone()[0]
    with pytest.raises(ValueError, match="REASON_REQUIRED"):
        review_condition(conn, rid, cond, "符合", "  ", ADMIN)
    conn.execute("UPDATE resumes SET closed_at = '2026-12-09 10:00:00', close_reason = '其他', closed_by = ?,"
                 " pre_close_match_result = '待確認' WHERE id = ?", (ADMIN, rid))
    with pytest.raises(ValueError, match="RESUME_CLOSED"):
        review_condition(conn, rid, cond, "符合", "理由", ADMIN)


def test_reevaluate_keeps_resumes_already_in_flow(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    from backend.features.resumes.matching import evaluate_job

    _job_conditions(conn, JOB_A, ("必要", "學歷", "碩士", ">="))
    in_flow = add_resume(degree="學士", match_result="符合", stage="已聯繫")
    fresh = add_resume(degree="學士", match_result="待確認")
    evaluate_job(conn, JOB_A)
    assert conn.execute("SELECT match_result, stage FROM resumes WHERE id = ?", (in_flow,)).fetchone()[:] == ("符合", "已聯繫")
    assert conn.execute("SELECT match_result FROM resumes WHERE id = ?", (fresh,)).fetchone()[0] == "不符合"
    # 條件已判定，但流程保留：判定列仍會寫入
    assert conn.execute("SELECT COUNT(*) FROM resume_match_results WHERE resume_id = ?", (in_flow,)).fetchone()[0] == 1


def test_entering_flow_records_waiting_entry(conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    # 符合即進入流程：歷程要有「流程變更（無 → 待聯繫）」，時間為判定時間
    _job_conditions(conn, JOB_A, ("必要", "學歷", "大學", ">="))
    rid = add_resume(degree="學士")
    assert evaluate_resume(conn, rid) == "符合"
    rows = conn.execute(
        "SELECT event, old_value, new_value, changed_at FROM status_history WHERE resume_id = ? AND new_value = '待聯繫'",
        (rid,),
    ).fetchall()
    assert len(rows) == 1
    assert (rows[0]["event"], rows[0]["old_value"]) == ("流程變更", None)
    assert rows[0]["changed_at"] is not None
