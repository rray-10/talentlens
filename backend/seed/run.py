# 種子資料的寫入與清除（版本見 dataset.py）。
#   load：建立或補齊資料，可重複執行（已存在的會對齊成種子內容，不會重複建立）
#   clear：只移除種子履歷（含附件），職缺與帳號保留，測試帳號仍可登入
#   clear(full=True)：另外移除種子的職缺，並停用種子帳號（帳號不可刪除，只能停用）
# 注意：完整清除不會刪除有履歷的職缺；若種子帳號仍被其他職缺引用，會回報原因並略過。
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.core.errors import ApiError
from backend import db
from backend.core.security import hash_password
from backend.db import DB_PATH, get_conn, init_db
from backend.features.accounts import service as accounts
from backend.features.demo.config import DEMO_PASSWORD, is_demo_email
from backend.features.jobs import service as jobs
from backend.seed.dataset import JOBS, PEOPLE, RECRUITER_EMAIL, SEED_VERSION
from backend.seed.resumes import add_resumes

# 種子履歷的信件 message_id 以 <dev- 開頭，用來辨識種子履歷（清除時只刪這些）
SEED_MESSAGE_PATTERN = "<dev-%"
SEED_ATTACHMENT_PREFIX = "emails/dev-attachments/"

# 履歷、歷史、職缺相關資料表（子表在前）。帳號、部門、存取紀錄、session 不在此列。
BUSINESS_TABLES = [
    "attachments", "resume_deliveries", "status_history", "notes", "resume_skills", "resume_languages",
    "work_experiences", "resume_match_results", "resume_reminders", "resume_manual_fields",
    "resume_field_edits", "resume_import_conflicts", "referral_contacts", "referrals", "forwards",
    "pending_followups", "processed_messages", "dev_parse_runs", "email_raw_fields", "emails", "resumes",
    "job_conditions", "job_condition_batches", "job_aliases", "jobs", "candidate_history",
]


def wipe_business_data(path: Path = DB_PATH) -> Dict[str, int]:
    """清空履歷、歷史、職缺資料（保留帳號、部門、存取紀錄）。回傳各表原本的列數。
    種子附件檔案會一併刪除；非種子路徑的檔案不動。"""
    conn = get_conn(path)
    try:
        before = {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in BUSINESS_TABLES}
        paths = [r[0] for r in conn.execute("SELECT file_path FROM attachments").fetchall()]
        conn.execute("PRAGMA foreign_keys = OFF")  # 必須在交易之外關閉
        try:
            conn.execute("BEGIN")
            for table in BUSINESS_TABLES:
                conn.execute(f'DELETE FROM "{table}"')
            violations = conn.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                conn.execute("ROLLBACK")
                raise RuntimeError("清空資料後外鍵不一致，已還原")
            conn.commit()
        finally:
            conn.execute("PRAGMA foreign_keys = ON")
    finally:
        conn.close()
    for relative in paths:
        if relative.startswith(SEED_ATTACHMENT_PREFIX):
            target = db.ROOT / "data" / relative
            if target.exists():
                target.unlink()
    return before


def reset_demo_data(path: Path = DB_PATH) -> Dict[str, Any]:
    """示範版每日重置：清空後重新寫入種子資料。回傳種子版本與寫入後的履歷、歷史筆數。"""
    wipe_business_data(path)
    report = load(path)
    conn = get_conn(path)
    try:
        resumes = conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0]
        history = conn.execute("SELECT COUNT(*) FROM candidate_history").fetchone()[0]
    finally:
        conn.close()
    return {"version": report["version"], "resumes": resumes, "history": history}


def _dept_id(conn, name: str) -> int:
    row = conn.execute("SELECT id FROM departments WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise ValueError(f"部門不存在：{name}（部門清單由 migration 管理）")
    return row["id"]


def _user_id(conn, email: str) -> int:
    row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if row is None:
        raise ValueError(f"種子帳號不存在：{email}")
    return row["id"]



def load(path: Path = DB_PATH, resumes: int = 200, history: int = 300) -> Dict[str, Any]:
    init_db(path)
    conn = get_conn(path)
    report: Dict[str, Any] = {"version": SEED_VERSION, "created": [], "existing": [], "issued": []}
    try:
        for person in PEOPLE:
            dept_id: Optional[int] = _dept_id(conn, person["department"]) if person["department"] else None
            row = conn.execute("SELECT id, role, is_active FROM users WHERE email = ?", (person["email"],)).fetchone()
            label = f"帳號：{person['email']}"
            demo_account = is_demo_email(person["email"])
            if row is None:
                result = accounts.create_account(conn, None, person["name"], person["email"], person["role"], dept_id)
                if demo_account:
                    # 示範帳號用固定密碼（見 features/demo/config.py），不發隨機密碼
                    conn.execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (hash_password(DEMO_PASSWORD), result["user"]["id"]),
                    )
                else:
                    report["issued"].append((person["role"], person["email"], result["initial_password"]))
                report["created"].append(label)
            else:
                if row["role"] != person["role"]:
                    raise ValueError(f"{person['email']} 已存在，但角色是 {row['role']}，與種子資料不同")
                if row["is_active"] == 0:
                    conn.execute("UPDATE users SET is_active = 1 WHERE id = ?", (row["id"],))
                if demo_account:
                    # 每次載入都把示範帳號密碼還原成固定值（即使被改過也會還原）
                    conn.execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (hash_password(DEMO_PASSWORD), row["id"]),
                    )
                conn.commit()
                report["existing"].append(label)

        recruiter_id = _user_id(conn, RECRUITER_EMAIL)
        for job in JOBS:
            dept_id = _dept_id(conn, job["department"])
            manager_id = _user_id(conn, job["manager"])
            aliases = [{"source": s, "platform_title": t} for s, t in job["aliases"]]
            data = {
                "title": job["title"],
                "department_id": dept_id,
                "recruiter_id": recruiter_id,
                "hiring_manager_id": manager_id,
                "aliases": aliases,
            }
            row = conn.execute("SELECT id FROM jobs WHERE title = ?", (job["title"],)).fetchone()
            label = f"職缺：{job['title']}"
            if row is None:
                jobs.create_job(conn, None, data)
                report["created"].append(label)
            else:
                changes = {k: v for k, v in data.items() if k != "title"}
                jobs.update_job(conn, None, row["id"], changes)
                report["existing"].append(label)

        from backend.seed.dataset import JOB_DETAILS

        for title, kind, headcount, opened, location, low, high, unit in JOB_DETAILS:
            conn.execute(
                "UPDATE jobs SET employment_type = ?, headcount = ?, opened_at = ?, work_location = ?,"
                " salary_min = ?, salary_max = ?, salary_unit = ? WHERE title = ?",
                (kind, headcount, opened, location, low, high, unit, title),
            )
        conn.commit()

        if resumes > 0:
            seeded = conn.execute(
                "SELECT COUNT(*) FROM emails WHERE message_id LIKE ?", (SEED_MESSAGE_PATTERN,)
            ).fetchone()[0]
            if seeded:
                report["existing"].append("履歷：種子履歷已存在")
            else:
                recruiter_id = _user_id(conn, RECRUITER_EMAIL)
                job_context = []
                for job in JOBS:
                    job_id = conn.execute("SELECT id FROM jobs WHERE title = ?", (job["title"],)).fetchone()[0]
                    job_context.append({"id": job_id, "manager_id": _user_id(conn, job["manager"])})
                written = add_resumes(conn, resumes, jobs=job_context, recruiter_id=recruiter_id)
                from backend.seed.history import add_history_samples
                history_rows = add_history_samples(conn, history)
                # 職缺條件 → 判定引擎 → 依判定結果推進流程（與正式流程相同的規則）
                from backend.features.jobs.conditions import store_conditions, validate
                from backend.seed.dataset import CONDITIONS
                from backend.seed.resumes import advance_flows

                rows = [
                    {"row": n, "job_title": title, "type": kind, "kind": cond_kind, "raw": raw}
                    for n, (title, kind, cond_kind, raw) in enumerate(CONDITIONS, start=2)
                ]
                checked = validate(conn, rows)
                if any(r["error"] for r in checked):
                    raise RuntimeError("種子條件有錯誤，請檢查 dataset.CONDITIONS")
                _, re_evaluated = store_conditions(conn, checked, "seed-conditions.xlsx", recruiter_id)
                counts = advance_flows(conn)
                conn.commit()
                report["created"].append(f"履歷：{written} 筆")
                report["created"].append(f"歷史紀錄：{history_rows} 筆")
                report["created"].append(f"職缺條件：{len(checked)} 列，判定 {re_evaluated} 筆履歷")
                report["created"].append(f"流程：推進 {counts['流程推進']} 筆、結案 {counts['結案']} 筆")
    finally:
        conn.close()
    return report


def clear(path: Path = DB_PATH, full: bool = False) -> Dict[str, Any]:
    """預設只移除種子履歷；full=True 時另外移除種子職缺並停用種子帳號。"""
    if not path.exists():
        raise FileNotFoundError(f"找不到資料庫：{path}")
    conn = get_conn(path)
    report: Dict[str, Any] = {"version": SEED_VERSION, "removed": [], "skipped": [], "deactivated": []}
    try:
        # 先移除種子履歷（只移除 <dev- 開頭的信件所屬履歷），才能清除職缺
        resume_ids = [
            row[0]
            for row in conn.execute(
                "SELECT DISTINCT resume_id FROM emails WHERE message_id LIKE ?", (SEED_MESSAGE_PATTERN,)
            ).fetchall()
        ]
        attachment_paths = [
            row[0]
            for row in conn.execute(
                "SELECT a.file_path FROM attachments a JOIN emails e ON e.id = a.email_id WHERE e.message_id LIKE ?",
                (SEED_MESSAGE_PATTERN,),
            ).fetchall()
        ]
        # 轉介成立時產生的新履歷（referred_from_id 指向種子履歷）與轉介紀錄一併移除，否則外鍵會擋住刪除
        derived_ids: list[int] = []
        for resume_id in resume_ids:
            derived_ids += [
                row[0] for row in conn.execute("SELECT id FROM resumes WHERE referred_from_id = ?", (resume_id,)).fetchall()
            ]
        all_ids = list(dict.fromkeys(derived_ids + resume_ids))  # 轉介產生的新履歷要先刪（它指向種子履歷）
        for resume_id in all_ids:
            conn.execute(
                "DELETE FROM referrals WHERE source_resume_id = ? OR converted_resume_id = ?", (resume_id, resume_id)
            )
        for resume_id in all_ids:
            conn.execute("DELETE FROM resumes WHERE id = ?", (resume_id,))
        # 歷史比對的種子列（created_by 為 NULL）一併移除
        conn.execute("DELETE FROM candidate_history WHERE imported_by IS NULL")
        conn.commit()
        for relative in attachment_paths:
            if relative.startswith(SEED_ATTACHMENT_PREFIX):
                target = db.ROOT / "data" / relative
                if target.exists():
                    target.unlink()
        if resume_ids:
            report["removed"].append(f"履歷：{len(resume_ids)} 筆（種子履歷）")

        if not full:
            return report

        for job in JOBS:
            row = conn.execute("SELECT id FROM jobs WHERE title = ?", (job["title"],)).fetchone()
            if row is None:
                continue
            refs = conn.execute("SELECT COUNT(*) FROM resumes WHERE job_id = ?", (row["id"],)).fetchone()[0]
            if refs:
                report["skipped"].append(f"職缺：{job['title']}（已有 {refs} 筆履歷，保留）")
                continue
            conn.execute("DELETE FROM job_aliases WHERE job_id = ?", (row["id"],))
            conn.execute("DELETE FROM jobs WHERE id = ?", (row["id"],))
            conn.commit()
            report["removed"].append(f"職缺：{job['title']}")

        for person in PEOPLE:
            row = conn.execute("SELECT id, is_active FROM users WHERE email = ?", (person["email"],)).fetchone()
            if row is None or row["is_active"] == 0:
                continue
            try:
                accounts.set_active(conn, None, row["id"], False)
                report["deactivated"].append(person["email"])
            except ApiError as error:
                report["skipped"].append(f"帳號：{person['email']}（{error.message}）")
    finally:
        conn.close()
    return report
