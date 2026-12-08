# 本機開發用假資料（只寫入 data/app.db，不進版控）
# 履歷的生成邏輯已移到 backend/seed/resumes.py（共用）。本檔保留阿崴自己的固定帳號 id，供效能測試與舊流程使用。
#
# 一般開發請用種子資料（會一併寫入履歷，所有人內容相同）：
#   .venv/bin/python -m backend.seed load            # 預設 80 筆履歷
#   .venv/bin/python -m backend.seed load --resumes 200
from __future__ import annotations

import argparse
from contextlib import closing

from backend import db
from backend.core.security import hash_password
from backend.seed.resumes import add_resumes

# 開發帳號的密碼皆為 DEV_PASSWORD（只供本機開發，不要用於正式環境）
DEV_PASSWORD = "Demo-password-1"
USERS = [
    (1, "示範管理員", "admin@demo", "admin", None),
    (2, "林佳慧", "recruiter@demo", "recruiter", None),
    (3, "王小明", "recruiter2@demo", "recruiter", None),
    (4, "黃建宏", "manager@demo", "manager", "研發部"),
    # 原資料為「設計部」，部門清單中沒有此部門，暫歸研發部（待確認）
    (5, "吳美玲", "manager2@demo", "manager", "研發部"),
]
# (id, 職缺, 部門, 招募專員 id, 用人主管 id)
JOBS = [
    (1, "Java 後端工程師", "研發部", 2, 4),
    (2, "前端工程師", "研發部", 2, 4),
    (3, "UI／UX 設計師", "研發部", 3, 5),
]


def seed(count: int) -> None:
    db.init_db()
    with closing(db.get_conn()) as conn:
        if conn.execute("SELECT count(*) FROM users").fetchone()[0] > 0:
            print("資料庫已有帳號，未寫入任何資料。要重來請先刪除 data/app.db。")
            return
        pw_hash = hash_password(DEV_PASSWORD)
        conn.executemany(
            "INSERT INTO users (id, name, email, password_hash, role, department_id) "
            "VALUES (?,?,?,?,?,(SELECT id FROM departments WHERE name = ?))",
            [(i, n, e, pw_hash, role, dept) for i, n, e, role, dept in USERS],
        )
        conn.executemany(
            "INSERT INTO jobs (id, title, department_id, recruiter_id, hiring_manager_id) "
            "VALUES (?,?,(SELECT id FROM departments WHERE name = ?),?,?)",
            JOBS,
        )
        jobs = [{"id": job_id, "manager_id": manager} for job_id, _, _, _, manager in JOBS]
        written = add_resumes(conn, count, jobs=jobs, recruiter_id=2)
        conn.commit()
    print(f"已寫入 {len(USERS)} 個帳號、{len(JOBS)} 個職缺、{written} 筆履歷。")
    print("開發帳號（密碼皆為 Demo-password-1）：admin@demo、recruiter@demo、recruiter2@demo、manager@demo、manager2@demo")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=80)
    seed(parser.parse_args().count)
