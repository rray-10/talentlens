# 本機開發用假資料（只寫入 data/app.db，不進版控）
# 正式的帳號種子資料由欣芮負責、職缺種子與 1,000 筆效能資料由 Aiden 負責；本檔只供阿崴開發 P03／P04 時看畫面。
#
# 用法（在專案根目錄）：
#   python -m backend.features.resumes.dev_seed           # 資料庫沒有任何帳號時才寫入
#   python -m backend.features.resumes.dev_seed --count 1000
from __future__ import annotations

import argparse
import random
from contextlib import closing
from datetime import datetime, timedelta

from backend import db

USERS = [
    (1, "示範管理員", "admin@demo", "admin", None),
    (2, "林佳慧", "recruiter@demo", "recruiter", None),
    (3, "王小明", "recruiter2@demo", "recruiter", None),
    (4, "黃建宏", "manager@demo", "manager", "研發部"),
    (5, "吳美玲", "manager2@demo", "manager", "設計部"),
]
JOBS = [
    (1, "Java 後端工程師", "研發部", 2),
    (2, "前端工程師", "研發部", 2),
    (3, "UI／UX 設計師", "設計部", 3),
]
SOURCES = ["A 人力銀行", "B 人力銀行", "C 打工平台", "D 人才網", "內推", "自行投遞"]
SURNAMES = "陳林黃張李王吳劉蔡楊許鄭謝郭洪"
GIVEN = ["怡君", "志豪", "雅婷", "冠宇", "佳穎", "承恩", "宗翰", "欣妤", "柏翰", "詩涵", "家豪", "品妍"]
SCHOOLS = [("國立臺灣大學", "資訊工程系"), ("國立中央大學", "資訊管理系"), ("國立臺灣科技大學", "設計系"),
           ("國立成功大學", "電機工程系"), ("輔仁大學", "大眾傳播系")]
DEGREES = ["學士", "碩士"]
EXPERIENCE = [(0, "1年以下"), (1, "1~2年"), (3, "3~4年"), (5, "5~10年"), (10, "10年以上")]
SKILLS = ["Java", "Spring Boot", "MySQL", "React", "TypeScript", "Figma", "Python", "Docker"]


def seed(count: int) -> None:
    db.init_db()
    rng = random.Random(42)
    now = datetime(2026, 12, 7, 10, 0, 0)
    with closing(db.get_conn()) as conn:
        if conn.execute("SELECT count(*) FROM users").fetchone()[0] > 0:
            print("資料庫已有帳號，未寫入任何資料。要重來請先刪除 data/app.db。")
            return
        conn.executemany(
            "INSERT INTO users (id, name, email, password_hash, role, department) VALUES (?,?,?,'dev-only',?,?)",
            USERS,
        )
        conn.executemany("INSERT INTO jobs (id, title, department, recruiter_id) VALUES (?,?,?,?)", JOBS)

        for i in range(count):
            received = now - timedelta(minutes=rng.randint(0, 60 * 24 * 40))
            source = rng.choice(SOURCES)
            parse_failed = rng.random() < 0.05
            # 解析失敗：職缺對不到（未分類），還停在待篩選，也不會被轉寄
            job_id = None if parse_failed or rng.random() < 0.08 else rng.choice(JOBS)[0]
            school, major = rng.choice(SCHOOLS)
            exp_min, exp_range = rng.choice(EXPERIENCE)
            status = (
                "待篩選"
                if parse_failed
                else rng.choices(["待篩選", "已轉寄主管", "面試中", "已錄取", "未錄取"], [50, 20, 12, 5, 13])[0]
            )
            archived = rng.random() < 0.1
            row = {
                "job_id": job_id,
                "status": status,
                "parse_failed": int(parse_failed),
                "needs_manual_fill": int(source == "自行投遞" and not parse_failed),
                "completeness": None if parse_failed else ("部分" if source in ("C 打工平台", "D 人才網") else "完整"),
                "is_read": int(rng.random() < 0.6),
                "received_at": received.strftime("%Y-%m-%d %H:%M:%S"),
                "source": source,
                "name": None if parse_failed else rng.choice(SURNAMES) + rng.choice(GIVEN),
                "email": None if parse_failed else f"dev{i + 1}@example.com",
                "school": None if parse_failed else school,
                "major": None if parse_failed else major,
                "degree": None if parse_failed else rng.choice(DEGREES),
                "experience_range": None if parse_failed or rng.random() < 0.1 else exp_range,
                "archived_at": (received + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S") if archived else None,
                "archive_reason": rng.choice(["不符資格", "已婉拒", "其他"]) if archived else None,
                "archived_by": 2 if archived else None,
            }
            row["experience_min_years"] = exp_min if row["experience_range"] else None
            cols = ", ".join(row)
            cur = conn.execute(f"INSERT INTO resumes ({cols}) VALUES ({', '.join('?' for _ in row)})", list(row.values()))
            resume_id = cur.lastrowid
            if not parse_failed:
                conn.executemany(
                    "INSERT INTO resume_skills (resume_id, skill) VALUES (?, ?)",
                    [(resume_id, s) for s in rng.sample(SKILLS, 3)],
                )
            # 轉寄過的履歷狀態至少是「已轉寄主管」；未錄取的有一部分是轉寄後才被刷掉
            if status in ("已轉寄主管", "面試中", "已錄取") or (status == "未錄取" and rng.random() < 0.3):
                manager = 4 if job_id in (1, 2) else 5
                conn.execute(
                    "INSERT INTO forwards (batch_id, resume_id, sender_id, recipient_id, subject, result)"
                    " VALUES (?, ?, 2, ?, '[履歷推薦]', '成功')",
                    (f"dev-{resume_id}", resume_id, manager),
                )
        conn.commit()
    print(f"已寫入 {len(USERS)} 個帳號、{len(JOBS)} 個職缺、{count} 筆履歷。")
    print("使用者 id：1 管理員、2／3 招募專員、4／5 用人主管（開發時以 X-Dev-User-Id 或 TALENTLENS_DEV_USER_ID 指定）")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=80)
    seed(parser.parse_args().count)
