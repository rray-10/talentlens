"""0010–0015：履歷流程、結案、投遞、轉介的資料表重建與規則（使用合成資料）。"""
import sqlite3

import pytest

from backend import db
from backend.db import get_conn, init_db

ORIGINAL_MIGRATIONS = db.MIGRATIONS_DIR


def _migrations_upto(tmp_path, last_number: int):
    dest = tmp_path / "migrations"
    dest.mkdir()
    for sql in sorted(ORIGINAL_MIGRATIONS.glob("*.sql")):
        if int(sql.name.split("_", 1)[0]) <= last_number:
            (dest / sql.name).write_bytes(sql.read_bytes())
    return dest


def _admin(conn) -> int:
    return conn.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES ('管理員', 'admin@example.com', 'x', 'admin')"
    ).lastrowid


def _resume(conn, **cols) -> int:
    cols.setdefault("received_at", "2026-12-01 09:00:00")
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    return conn.execute(f"INSERT INTO resumes ({names}) VALUES ({marks})", tuple(cols.values())).lastrowid


@pytest.fixture
def fresh(db_path):
    init_db(db_path)
    conn = get_conn(db_path)
    yield conn
    conn.close()


def test_old_statuses_map_to_result_stage_and_archived_rows_to_closed(db_path, tmp_path, monkeypatch):
    # 先停在 0010（舊的 resumes 結構），放入舊狀態與封存資料，再套用 0011 以後的 migration
    monkeypatch.setattr(db, "MIGRATIONS_DIR", _migrations_upto(tmp_path, 10))
    init_db(db_path)
    conn = get_conn(db_path)
    admin = _admin(conn)
    ids = {
        "pending": _resume(conn, status="待篩選", source="A 人力銀行", work_type="全職", email="a@example.com"),
        "forwarded": _resume(conn, status="已轉寄主管", source="B 人力銀行", email="b@example.com"),
        "interview": _resume(conn, status="面試中", source="C 打工平台", email="c@example.com"),
        "rejected_archived": _resume(conn, status="未錄取", archived_at="2026-12-03 10:00:00",
                                     archive_reason="已婉拒", archived_by=admin, source="D 人才網",
                                     email="d@example.com"),
        "hired_archived": _resume(conn, status="已錄取", archived_at="2026-12-04 10:00:00",
                                  archive_reason="重複投遞", archived_by=admin, email="e@example.com"),
    }
    conn.execute(
        "INSERT INTO emails (resume_id, kind, sender, received_at) VALUES (?, '應徵', 'a@example.com', '2026-12-01 09:00:00')",
        (ids["pending"],),
    )
    conn.execute(
        "INSERT INTO emails (resume_id, kind, sender, received_at) VALUES (?, '追問', 'a@example.com', '2026-12-02 09:00:00')",
        (ids["pending"],),
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(db, "MIGRATIONS_DIR", ORIGINAL_MIGRATIONS)
    init_db(db_path)
    conn = get_conn(db_path)
    try:
        def row(key):
            return conn.execute(
                "SELECT match_result, stage, closed_at, close_reason, pre_close_match_result, pre_close_stage, "
                "source, work_type, origin FROM resumes WHERE id = ?",
                (ids[key],),
            ).fetchone()

        pending = row("pending")
        assert (pending["match_result"], pending["stage"], pending["closed_at"]) == ("待確認", None, None)
        assert (pending["source"], pending["work_type"], pending["origin"]) == ("104", "正職", "應徵")

        forwarded = row("forwarded")
        assert (forwarded["match_result"], forwarded["stage"], forwarded["source"]) == ("符合", "待聯繫", "111")

        interview = row("interview")
        assert (interview["stage"], interview["source"]) == ("已安排面試", "小雞上工")

        rejected = row("rejected_archived")
        assert rejected["closed_at"] == "2026-12-03 10:00:00"
        assert rejected["close_reason"] == "求職者婉拒"
        assert (rejected["pre_close_match_result"], rejected["pre_close_stage"]) == ("符合", "已安排面試")  # 結案前的開放階段
        assert rejected["source"] == "其他（待確認）"

        hired = row("hired_archived")
        assert hired["close_reason"] == "其他"  # 「重複投遞」已不是結案原因
        assert (hired["pre_close_match_result"], hired["pre_close_stage"]) == ("符合", "已安排面試")

        # 應徵信轉為一筆投遞紀錄，追問信不算投遞
        deliveries = conn.execute("SELECT COUNT(*) FROM resume_deliveries WHERE resume_id = ?", (ids["pending"],)).fetchone()[0]
        assert deliveries == 1

        columns = {r["name"] for r in conn.execute("PRAGMA table_info(resumes)")}
        assert "nationality" not in columns and "status" not in columns and "archived_at" not in columns
    finally:
        conn.close()


def test_open_stages_move_both_ways_and_need_a_pass(fresh):
    rid = _resume(fresh, match_result="符合", stage="待聯繫")
    fresh.execute("UPDATE resumes SET stage = '已安排面試' WHERE id = ?", (rid,))
    fresh.execute("UPDATE resumes SET stage = '已聯繫' WHERE id = ?", (rid,))  # 往回允許（備註由服務層檢查）
    fresh.execute("UPDATE resumes SET stage = '待聯繫' WHERE id = ?", (rid,))
    with pytest.raises(sqlite3.IntegrityError):
        _resume(fresh, match_result="待確認", stage="待聯繫")  # 未通過必要條件者不進入流程


def test_hired_or_rejected_must_be_closed(fresh):
    admin = _admin(fresh)
    rid = _resume(fresh, match_result="符合", stage="已安排面試")
    with pytest.raises(sqlite3.IntegrityError):
        fresh.execute("UPDATE resumes SET stage = '錄取' WHERE id = ?", (rid,))  # 錄取必須同時結案
    fresh.execute(
        "UPDATE resumes SET stage = '錄取', closed_at = '2026-12-13 10:00:00', close_reason = '已錄取', "
        "closed_by = ?, pre_close_match_result = '符合', pre_close_stage = '已安排面試' WHERE id = ?",
        (admin, rid),
    )
    with pytest.raises(sqlite3.IntegrityError):
        fresh.execute("UPDATE resumes SET stage = '已聯繫' WHERE id = ?", (rid,))  # 已結案，不可改流程


def test_closed_resume_cannot_change_flow_until_restored(fresh):
    admin = _admin(fresh)
    rid = _resume(fresh, match_result="符合", stage="已安排面試")
    fresh.execute(
        "UPDATE resumes SET closed_at = '2026-12-09 10:00:00', close_reason = '未錄取', closed_by = ?, "
        "pre_close_match_result = '符合', pre_close_stage = '已安排面試' WHERE id = ?",
        (admin, rid),
    )
    with pytest.raises(sqlite3.IntegrityError, match="已結案"):
        fresh.execute("UPDATE resumes SET stage = '錄取' WHERE id = ?", (rid,))
    # 還原：同一筆 UPDATE 清除結案欄位並寫回流程，允許
    fresh.execute(
        "UPDATE resumes SET closed_at = NULL, close_reason = NULL, closed_by = NULL, "
        "pre_close_match_result = NULL, pre_close_stage = NULL, stage = '已安排面試' WHERE id = ?",
        (rid,),
    )
    assert fresh.execute("SELECT stage FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == "已安排面試"


def test_only_non_matching_resume_can_be_referred(fresh):
    admin = _admin(fresh)
    job_a = fresh.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]
    recruiter = fresh.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES ('招募', 'rec@example.com', 'x', 'recruiter')"
    ).lastrowid
    job1 = fresh.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('職缺甲', ?, ?, ?)",
        (job_a, recruiter, _manager(fresh, job_a)),
    ).lastrowid
    job2 = fresh.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('職缺乙', ?, ?, ?)",
        (job_a, recruiter, _manager(fresh, job_a, "mgr2@example.com")),
    ).lastrowid
    passing = _resume(fresh, job_id=job1, match_result="符合", stage="待聯繫")
    failing = _resume(fresh, job_id=job1, match_result="不符合")
    # 0022：所有完整且已判定的履歷（符合或不符合）都可以轉介；履歷資料不完整不算履歷
    incomplete = _resume(fresh, job_id=job1, match_result="不符合", parse_failed=1, completeness=None)
    with pytest.raises(sqlite3.IntegrityError, match="只有完整"):
        fresh.execute("INSERT INTO referrals (source_resume_id, target_job_id, created_by) VALUES (?, ?, ?)",
                      (incomplete, job2, admin))
    fresh.execute("INSERT INTO referrals (source_resume_id, target_job_id, created_by) VALUES (?, ?, ?)",
                  (passing, job2, admin))
    with pytest.raises(sqlite3.IntegrityError, match="原職缺"):
        fresh.execute("INSERT INTO referrals (source_resume_id, target_job_id, created_by) VALUES (?, ?, ?)",
                      (failing, job1, admin))
    ref = fresh.execute("INSERT INTO referrals (source_resume_id, target_job_id, created_by) VALUES (?, ?, ?)",
                        (failing, job2, admin)).lastrowid
    # 未回覆時不可成立轉介；求職者同意後才可
    new_resume = _resume(fresh, job_id=job2, origin="轉介", referred_from_id=failing, match_result="待確認")
    with pytest.raises(sqlite3.IntegrityError):
        fresh.execute("UPDATE referrals SET converted_resume_id = ?, converted_at = '2026-12-10 09:00:00' WHERE id = ?",
                      (new_resume, ref))
    fresh.execute("UPDATE referrals SET status = '求職者同意' WHERE id = ?", (ref,))
    fresh.execute("UPDATE referrals SET converted_resume_id = ?, converted_at = '2026-12-10 09:00:00' WHERE id = ?",
                  (new_resume, ref))


def _manager(conn, department_id: int, email: str = "mgr@example.com") -> int:
    return conn.execute(
        "INSERT INTO users (name, email, password_hash, role, department_id) VALUES ('主管', ?, 'x', 'manager', ?)",
        (email, department_id),
    ).lastrowid


def test_access_log_accepts_new_actions_and_keeps_old_rows(fresh):
    fresh.execute(
        "INSERT INTO access_logs (occurred_at, action, target_type, target_id) VALUES ('2026-12-09 10:00:00', 'export_excel', 'resume', NULL)"
    )
    fresh.execute(
        "INSERT INTO access_logs (occurred_at, action, target_type, target_id) VALUES ('2026-12-09 10:00:00', 'batch_close', 'resume', 1)"
    )
    with pytest.raises(sqlite3.IntegrityError):
        fresh.execute("INSERT INTO access_logs (occurred_at, action) VALUES ('2026-12-09 10:00:00', 'not_an_action')")
    with pytest.raises(sqlite3.IntegrityError, match="不可修改"):
        fresh.execute("UPDATE access_logs SET action = 'login_success'")


def test_jobs_have_new_fields_and_condition_batches_link(fresh):
    job_dep = fresh.execute("SELECT id FROM departments LIMIT 1").fetchone()[0]
    recruiter = fresh.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES ('招募', 'rec2@example.com', 'x', 'recruiter')"
    ).lastrowid
    manager = _manager(fresh, job_dep, "mgr3@example.com")
    job = fresh.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id, employment_type, headcount, "
        "work_location, salary_min, salary_max, salary_unit) VALUES ('測試職缺', ?, ?, ?, '兼職', 2, '中正區', 28000, 30000, '時')",
        (job_dep, recruiter, manager),
    ).lastrowid
    admin = _admin(fresh)
    batch = fresh.execute(
        "INSERT INTO job_condition_batches (file_name, uploaded_by, row_count) VALUES ('職缺.xlsx', ?, 2)", (admin,)
    ).lastrowid
    fresh.execute(
        "INSERT INTO job_conditions (job_id, type, kind, operator, value, unit, raw_text, import_batch_id, source_row) "
        "VALUES (?, '必要', '學歷', '>=', '大學', NULL, '學歷要求：大學以上', ?, 2)",
        (job, batch),
    )
    with pytest.raises(sqlite3.IntegrityError):
        fresh.execute(
            "INSERT INTO job_conditions (job_id, type, kind, value, raw_text, import_batch_id, source_row) "
            "VALUES (?, '必要', '不存在的類型', 'x', 'x', ?, 3)",
            (job, batch),
        )
