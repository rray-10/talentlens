# 歷史比對（P04）：依 Email 或手機（任一相符即同一人）撈出應徵、面試、任職紀錄與黑名單。
# 資料來源是 candidate_history（一列一筆紀錄，見 migration 0019）。內部備註不回傳，黑名單只回傳是否命中。
from __future__ import annotations

import sqlite3


def history_check(conn: sqlite3.Connection, resume_id: int) -> dict[str, object]:
    person = conn.execute("SELECT email, phone FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    email = person["email"] if person is not None else None
    phone = person["phone"] if person is not None else None
    rows = conn.execute(
        "SELECT kind, start_on, end_on, job_title, interview_on, outcome, blacklisted FROM candidate_history"
        " WHERE (? IS NOT NULL AND email = ?) OR (? IS NOT NULL AND phone = ?)"
        " ORDER BY start_on DESC, id DESC",
        (email, email, phone, phone),
    ).fetchall()

    applications = [
        {"date": r["start_on"], "job_title": r["job_title"], "outcome": r["outcome"]}
        for r in rows
        if r["kind"] == "應徵"
    ]
    interviews = sorted(
        (
            {"date": r["interview_on"], "job_title": r["job_title"], "outcome": r["outcome"]}
            for r in rows
            if r["kind"] == "應徵" and r["interview_on"] is not None
        ),
        key=lambda entry: entry["date"],
        reverse=True,
    )
    employment = [
        {"date": r["start_on"], "ended_on": r["end_on"], "job_title": r["job_title"], "outcome": None}
        for r in rows
        if r["kind"] == "任職"
    ]
    return {
        "applications": applications,
        "interviews": interviews,
        "employment": employment,
        # 只回傳是否命中，不回傳原因（備註不外流）
        "blacklist_hit": any(r["blacklisted"] for r in rows),
    }
