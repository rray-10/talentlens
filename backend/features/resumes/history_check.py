# 歷史比對（P04）：依 Email 或手機（任一相符即同一人）撈出投遞過、面試過、任職過、黑名單。
# 資料來源是 candidate_history（migration 0018）。內部備註不回傳，黑名單只回傳是否命中。
from __future__ import annotations

import sqlite3


def history_check(conn: sqlite3.Connection, resume_id: int) -> dict[str, object]:
    person = conn.execute("SELECT email, phone FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    email = person["email"] if person is not None else None
    phone = person["phone"] if person is not None else None
    rows = conn.execute(
        "SELECT kind, occurred_on, ended_on, job_title, outcome, active FROM candidate_history"
        " WHERE (? IS NOT NULL AND email = ?) OR (? IS NOT NULL AND phone = ?)"
        " ORDER BY occurred_on DESC, id DESC",
        (email, email, phone, phone),
    ).fetchall()

    def entries(match) -> list[dict[str, object]]:
        return [
            {
                "date": r["occurred_on"],
                "ended_on": r["ended_on"],
                "job_title": r["job_title"],
                "outcome": r["outcome"],
            }
            for r in rows
            if r["active"] and match(r)
        ]

    # 面試過：有面試紀錄；或投遞的結果是非錄取、未錄取（在本系統只會發生在面試之後）
    def interviewed(r: sqlite3.Row) -> bool:
        return r["kind"] == "面試" or (r["kind"] == "投遞" and r["outcome"] in ("非錄取", "未錄取"))

    return {
        "applications": entries(lambda r: r["kind"] == "投遞"),
        "interviews": entries(interviewed),
        "employment": entries(lambda r: r["kind"] == "任職"),
        # 只回傳是否命中，不回傳原因
        "blacklist_hit": any(r["kind"] == "黑名單" and r["active"] for r in rows),
    }
