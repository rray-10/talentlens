from backend.db import get_conn, init_db
from backend.seed import run
from backend.seed.dataset import JOBS, PEOPLE


def _counts(db_path):
    conn = get_conn(db_path)
    try:
        return {
            "jobs": conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
            "aliases": conn.execute("SELECT COUNT(*) FROM job_aliases").fetchone()[0],
            "active_people": conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0],
        }
    finally:
        conn.close()


def test_load_creates_dataset_and_second_load_is_idempotent(db_path):
    first = run.load(db_path)
    assert len(first["issued"]) == len(PEOPLE)
    counts = _counts(db_path)
    assert counts["jobs"] == len(JOBS)
    assert counts["aliases"] == sum(len(j["aliases"]) for j in JOBS)

    second = run.load(db_path)
    assert second["issued"] == []  # 已存在的帳號不再產生新密碼
    assert _counts(db_path) == counts


def test_load_adopts_existing_job_and_fixes_its_fields(db_path):
    init_db(db_path)
    conn = get_conn(db_path)
    conn.execute("INSERT INTO departments (name) VALUES ('測試部')")
    conn.commit()
    conn.close()
    run.load(db_path)

    conn = get_conn(db_path)
    rd = conn.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]
    conn.execute("UPDATE jobs SET department_id = (SELECT id FROM departments WHERE name = '測試部') WHERE title = 'Java 後端工程師'")
    conn.commit()
    conn.close()

    report = run.load(db_path)
    assert "職缺：Java 後端工程師" in report["existing"]
    conn = get_conn(db_path)
    restored = conn.execute("SELECT department_id FROM jobs WHERE title = 'Java 後端工程師'").fetchone()[0]
    conn.close()
    assert restored == rd


def test_full_clear_removes_jobs_and_deactivates_people(db_path):
    run.load(db_path)
    report = run.clear(db_path, full=True)

    assert any(label.startswith("職缺：") for label in report["removed"])
    counts = _counts(db_path)
    assert counts["jobs"] == 0
    assert counts["aliases"] == 0
    assert counts["active_people"] == 0


def test_load_after_full_clear_restores_dataset(db_path):
    run.load(db_path)
    run.clear(db_path, full=True)
    report = run.load(db_path)

    assert report["issued"] == []  # 帳號被停用後會重新啟用，不另外發密碼
    assert _counts(db_path)["jobs"] == len(JOBS)
    assert _counts(db_path)["active_people"] == len(PEOPLE)


def test_clear_keeps_job_that_has_resumes(db_path):
    run.load(db_path)
    conn = get_conn(db_path)
    job_id = conn.execute("SELECT id FROM jobs WHERE title = 'Java 後端工程師'").fetchone()[0]
    conn.execute("INSERT INTO resumes (received_at, job_id) VALUES ('2026-12-08 10:00:00', ?)", (job_id,))
    conn.commit()
    conn.close()

    report = run.clear(db_path, full=True)
    assert any("Java 後端工程師" in label for label in report["skipped"])
    assert _counts(db_path)["jobs"] == 1


def _resume_count(db_path):
    conn = get_conn(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0]
    finally:
        conn.close()


def test_load_writes_resumes_once_and_clear_removes_them(db_path):
    first = run.load(db_path, resumes=30)
    assert any(label.startswith("履歷：") for label in first["created"])
    assert _resume_count(db_path) == 30

    second = run.load(db_path, resumes=30)
    assert "履歷：種子履歷已存在" in second["existing"]
    assert _resume_count(db_path) == 30

    report = run.clear(db_path, full=True)
    assert any("種子履歷" in label for label in report["removed"])
    assert _resume_count(db_path) == 0
    assert _counts(db_path)["jobs"] == 0


def test_default_clear_removes_only_resumes_and_keeps_accounts_active(db_path):
    run.load(db_path, resumes=30)
    before = _counts(db_path)

    report = run.clear(db_path)
    assert any("種子履歷" in label for label in report["removed"])
    assert report["deactivated"] == []
    assert _resume_count(db_path) == 0
    assert _counts(db_path) == before  # 職缺、啟用中的帳號都不變

    again = run.load(db_path, resumes=30)
    assert again["issued"] == []
    assert _resume_count(db_path) == 30


def test_resume_seed_is_identical_on_every_run(db_path, tmp_path):
    run.load(db_path, resumes=20)
    conn = get_conn(db_path)
    first = [tuple(r) for r in conn.execute(
        "SELECT job_id, match_result, stage, name, received_at FROM resumes ORDER BY id").fetchall()]
    conn.close()

    other = tmp_path / "other.db"
    run.load(other, resumes=20)
    conn = get_conn(other)
    second = [tuple(r) for r in conn.execute(
        "SELECT job_id, match_result, stage, name, received_at FROM resumes ORDER BY id").fetchall()]
    conn.close()
    assert first == second


def test_default_load_writes_200_resumes_300_history_rows_and_5_jobs(db_path):
    report = run.load(db_path)

    # 轉介成立會另外產生「轉介」來源的履歷，所以只計算應徵來源
    conn = get_conn(db_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM resumes WHERE origin = '應徵'").fetchone()[0] == 200
        # 300 列（120 人，60 人與履歷相連）＋ 80 人 240 列應徵 ＋ 20 人任職
        assert conn.execute("SELECT COUNT(*) FROM candidate_history").fetchone()[0] == 560
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 5
        assert conn.execute("SELECT COUNT(*) FROM candidate_history WHERE imported_by IS NOT NULL").fetchone()[0] == 0
        # 每位人物的黑名單旗標一致
        mixed = conn.execute(
            "SELECT COUNT(*) FROM (SELECT COALESCE(email, phone) AS who FROM candidate_history GROUP BY who"
            " HAVING MIN(blacklisted) <> MAX(blacklisted))"
        ).fetchone()[0]
        assert mixed == 0
    finally:
        conn.close()
    assert "歷史紀錄：560 筆" in report["created"]
