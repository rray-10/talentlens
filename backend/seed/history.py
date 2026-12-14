# 歷史比對的範例資料（migration 0018）。從種子履歷取前三位不同的人，各放一種紀錄：
#   第 1 位：投遞過（2025/03，非錄取）
#   第 2 位：面試過（2025/06）、任職過（2022–2024）
#   第 3 位：黑名單（原因只放在內部備註，畫面只顯示「命中」）
# 清除種子時一併移除（created_by 為 NULL 的列）。
from __future__ import annotations

import sqlite3


def add_history_samples(conn: sqlite3.Connection) -> int:
    people = conn.execute(
        "SELECT email, phone, name FROM resumes WHERE email IS NOT NULL AND phone IS NOT NULL"
        " GROUP BY email ORDER BY MIN(id) LIMIT 3"
    ).fetchall()
    if len(people) < 3:
        return 0
    first, second, third = people
    samples = [
        (first, "投遞", "2025-03-10", None, "行銷企劃", "非錄取", None),
        (second, "面試", "2025-06-02", None, "業務專員", "未錄取", None),
        (second, "任職", "2022-01-03", "2024-06-30", "研發部 後端工程師", "離職", None),
        (third, "黑名單", None, None, None, None, "範例：內部原因，不顯示在畫面上"),
    ]
    for person, kind, occurred, ended, job_title, outcome, note in samples:
        conn.execute(
            "INSERT INTO candidate_history (kind, email, phone, name, occurred_on, ended_on, job_title, outcome, note,"
            " active, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, NULL)",
            (kind, person["email"], person["phone"], person["name"], occurred, ended, job_title, outcome, note),
        )
    return len(samples)
