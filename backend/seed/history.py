# 歷史紀錄的範例資料（migration 0019 的 candidate_history）。從種子履歷取前三位不同的人：
#   第 1 位：應徵（2025/03/10 行銷企劃）→ 面試（2025/03/20）→ 未錄取
#   第 2 位：應徵（2025/05/20 業務專員）→ 面試（2025/06/02）→ 未錄取；另有任職紀錄（2022–2024）
#   第 3 位：只有黑名單（紀錄類型留空，備註為內部原因）
# imported_by 為 NULL；清除種子時一併移除。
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
        (first, "應徵", "2025-03-10", None, "行銷企劃", "2025-03-20", "未錄取", 0, None),
        (second, "應徵", "2025-05-20", None, "業務專員", "2025-06-02", "未錄取", 0, None),
        (second, "任職", "2022-01-03", "2024-06-30", "研發部 後端工程師", None, None, 0, None),
        (third, None, None, None, None, None, None, 1, "範例：內部原因，不顯示在畫面上"),
    ]
    for person, kind, start, end, job_title, interview, outcome, blacklisted, note in samples:
        conn.execute(
            "INSERT INTO candidate_history (email, phone, name, kind, start_on, end_on, job_title, interview_on,"
            " outcome, blacklisted, note, imported_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
            (person["email"], person["phone"], person["name"], kind, start, end, job_title, interview, outcome,
             blacklisted, note),
        )
    return len(samples)
