# 種子資料的寫入與清除（版本見 dataset.py）。
#   load：建立或補齊資料，可重複執行（已存在的會對齊成種子內容，不會重複建立）
#   clear：移除種子的職缺與組別，並停用種子帳號（帳號不可刪除，只能停用）
# 注意：clear 不會刪除有履歷的職缺；若種子帳號仍被其他職缺引用，會回報原因並停止。
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.core.errors import ApiError
from backend.db import DB_PATH, get_conn, init_db
from backend.features.accounts import service as accounts
from backend.features.jobs import service as jobs
from backend.features.org import service as org
from backend.seed.dataset import JOBS, PEOPLE, RECRUITER_EMAIL, SEED_VERSION, TEAMS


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


def _team_id(conn, department_name: str, team_name: str) -> int:
    row = conn.execute(
        "SELECT t.id FROM teams t JOIN departments d ON d.id = t.department_id WHERE d.name = ? AND t.name = ?",
        (department_name, team_name),
    ).fetchone()
    if row is None:
        raise ValueError(f"組別不存在：{department_name}／{team_name}")
    return row["id"]


def load(path: Path = DB_PATH) -> Dict[str, Any]:
    init_db(path)
    conn = get_conn(path)
    report: Dict[str, Any] = {"version": SEED_VERSION, "created": [], "existing": [], "issued": []}
    try:
        for dept_name, team_name in TEAMS:
            dept_id = _dept_id(conn, dept_name)
            row = conn.execute(
                "SELECT id, is_active FROM teams WHERE department_id = ? AND name = ?", (dept_id, team_name)
            ).fetchone()
            label = f"組別：{dept_name}／{team_name}"
            if row is None:
                org.create_team(conn, team_name, dept_id)
                report["created"].append(label)
            else:
                if row["is_active"] == 0:
                    conn.execute("UPDATE teams SET is_active = 1 WHERE id = ?", (row["id"],))
                    conn.commit()
                report["existing"].append(label)

        for person in PEOPLE:
            dept_id: Optional[int] = _dept_id(conn, person["department"]) if person["department"] else None
            row = conn.execute("SELECT id, role, is_active FROM users WHERE email = ?", (person["email"],)).fetchone()
            label = f"帳號：{person['email']}"
            if row is None:
                result = accounts.create_account(conn, None, person["name"], person["email"], person["role"], dept_id)
                report["issued"].append((person["role"], person["email"], result["initial_password"]))
                report["created"].append(label)
            else:
                if row["role"] != person["role"]:
                    raise ValueError(f"{person['email']} 已存在，但角色是 {row['role']}，與種子資料不同")
                if row["is_active"] == 0:
                    conn.execute("UPDATE users SET is_active = 1 WHERE id = ?", (row["id"],))
                    conn.commit()
                report["existing"].append(label)

        recruiter_id = _user_id(conn, RECRUITER_EMAIL)
        for job in JOBS:
            dept_id = _dept_id(conn, job["department"])
            team_id = _team_id(conn, job["department"], job["team"]) if job["team"] else None
            manager_id = _user_id(conn, job["manager"])
            aliases = [{"source": s, "platform_title": t} for s, t in job["aliases"]]
            data = {
                "title": job["title"],
                "department_id": dept_id,
                "team_id": team_id,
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
    finally:
        conn.close()
    return report


def clear(path: Path = DB_PATH) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"找不到資料庫：{path}")
    conn = get_conn(path)
    report: Dict[str, Any] = {"version": SEED_VERSION, "removed": [], "skipped": [], "deactivated": []}
    try:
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

        for dept_name, team_name in TEAMS:
            row = conn.execute(
                "SELECT t.id FROM teams t JOIN departments d ON d.id = t.department_id WHERE d.name = ? AND t.name = ?",
                (dept_name, team_name),
            ).fetchone()
            if row is None:
                continue
            refs = conn.execute(
                "SELECT (SELECT COUNT(*) FROM jobs WHERE team_id = ?) + (SELECT COUNT(*) FROM users WHERE team_id = ?)",
                (row["id"], row["id"]),
            ).fetchone()[0]
            if refs:
                report["skipped"].append(f"組別：{dept_name}／{team_name}（仍被其他資料使用，保留）")
                continue
            conn.execute("DELETE FROM teams WHERE id = ?", (row["id"],))
            conn.commit()
            report["removed"].append(f"組別：{dept_name}／{team_name}")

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
