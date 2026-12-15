# 歷史紀錄的假資料（migration 0019 的 candidate_history），由 backend.seed load 呼叫，內容固定。
#   共 count 列（預設 300），分配給 PEOPLE_TOTAL 位虛構人物；每人 2–3 列，一列一筆紀錄。
#   前 PEOPLE_LINKED 位使用種子履歷的 Email 與手機，讓「歷史比對」有命中的範例；其餘為虛構 example.com 信箱。
#   每位人物的黑名單旗標一致；黑名單人物的第一列只有黑名單資訊（紀錄類型留空）。
# imported_by 為 NULL = 種子資料；清除種子時一併移除（見 run.clear）。
from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta

from backend.seed.dataset import JOBS
from backend.seed.resumes import GIVEN, SURNAMES

PEOPLE_TOTAL = 120
PEOPLE_LINKED = 60
BLACKLIST_EVERY = 15  # 每 15 位人物有一位黑名單
OTHER_TITLES = ["行銷企劃", "客服人員", "財務助理", "採購專員", "人事專員"]
WORK_TITLES = ["研發部 後端工程師", "前端工程師", "行政助理", "業務助理", "軟體工程師", "客服專員"]


def _date_between(rng: random.Random, start: date, end: date) -> date:
    return start + timedelta(days=rng.randint(0, (end - start).days))


def _people(conn: sqlite3.Connection, rng: random.Random) -> list:
    linked = []
    seen = set()
    for row in conn.execute(
        "SELECT email, phone, name FROM resumes WHERE email IS NOT NULL AND phone IS NOT NULL ORDER BY id"
    ).fetchall():
        if row["email"] in seen:
            continue
        seen.add(row["email"])
        linked.append({"email": row["email"], "phone": row["phone"], "name": row["name"]})
        if len(linked) == PEOPLE_LINKED:
            break
    people = linked[:]
    index = len(people)
    while len(people) < PEOPLE_TOTAL:
        index += 1
        name = rng.choice(SURNAMES) + rng.choice(GIVEN)
        people.append({"email": f"hist{index:03d}@example.com", "phone": f"09{rng.randint(0, 99999999):08d}", "name": name})
    return people


def _record(rng: random.Random, person: dict, blacklisted: int, first: bool) -> tuple:
    base = (person["email"], person["phone"], person["name"])
    if blacklisted and first:
        return (*base, None, None, None, None, None, None, 1, "範例：黑名單，內部原因")
    if rng.random() < 0.6:  # 應徵
        start = _date_between(rng, date(2024, 1, 1), date(2026, 11, 15))
        title = rng.choice([j["title"] for j in JOBS] + OTHER_TITLES)
        interview = None
        outcome = None
        if rng.random() < 0.6:
            interview_day = start + timedelta(days=rng.randint(3, 20))
            interview = interview_day.isoformat()
            outcome = "錄取" if rng.random() < 0.15 else "未錄取"
        elif rng.random() < 0.7:
            outcome = "未通過篩選"
        return (*base, "應徵", start.isoformat(), None, title, interview, outcome, blacklisted, None)
    start = _date_between(rng, date(2015, 1, 1), date(2025, 1, 1))
    end = start + timedelta(days=rng.randint(180, 365 * 6))
    return (*base, "任職", start.isoformat(), end.isoformat(), rng.choice(WORK_TITLES), None, None, blacklisted, None)


def add_history_samples(conn: sqlite3.Connection, count: int = 300, seed: int = 42) -> int:
    """寫入 count 列歷史紀錄，回傳寫入列數。"""
    rng = random.Random(seed + 11)
    people = _people(conn, rng)
    written = 0
    for number in range(count):
        index = number % len(people)  # 每人依序輪流，列數平均分配
        person = people[index]
        blacklisted = int(index % BLACKLIST_EVERY == 0)
        first = number < len(people)
        record = _record(rng, person, blacklisted, first)
        conn.execute(
            "INSERT INTO candidate_history (email, phone, name, kind, start_on, end_on, job_title, interview_on,"
            " outcome, blacklisted, note, imported_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
            record,
        )
        written += 1
    return written
