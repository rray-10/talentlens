# 歷史紀錄的假資料（candidate_history），依「歷史紀錄與外部API規劃.md」第 3.3 節的檔案格式產生，
# 並走真正的匯入流程（parse_rows → validate → store），格式有問題會在這裡就失敗。
#   共 count 列（預設 300），分配給 PEOPLE_TOTAL 位人物；每人 2–3 列，一列一筆紀錄。
#   前 PEOPLE_LINKED 位使用種子履歷的 Email 與手機，讓「歷史比對」有命中的範例；其餘為虛構 example.com 信箱，
#   其中一部分只留 Email 或只留手機，用來展示「二擇一」的情況。
#   黑名單：每 BLACKLIST_EVERY 位人物有一位；同一人的每一列黑名單都是「是」，黑名單人物有一列只有黑名單資訊。
# 匯入的列沒有操作者（imported_by 為 NULL），所以 clear 會把它們當成種子資料一併移除。
from __future__ import annotations

import io
import random
import sqlite3
from datetime import date, timedelta
from typing import Any

from openpyxl import Workbook

from backend.features.resumes.history_import import parse_rows, store, validate
from backend.seed.dataset import JOBS
from backend.seed.resumes import GIVEN, SURNAMES

PEOPLE_TOTAL = 120
PEOPLE_LINKED = 60
BLACKLIST_EVERY = 15
OTHER_TITLES = ["行銷企劃", "客服人員", "財務助理", "採購專員", "人事專員"]
WORK_TITLES = ["研發部 後端工程師", "前端工程師", "行政助理", "業務助理", "軟體工程師", "客服專員"]
NOTES = ["範例：有面試", "範例：內部備註，不顯示", "範例：未進入面試", "範例：電話約過兩次", None]
COLUMNS = ["Email", "手機", "姓名", "紀錄類型", "起始日", "結束日", "職缺／職稱", "面試日期", "結果", "黑名單", "備註"]


def _date_between(rng: random.Random, start: date, end: date) -> date:
    return start + timedelta(days=rng.randint(0, (end - start).days))


def _people(conn: sqlite3.Connection, rng: random.Random) -> list[dict[str, Any]]:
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
        # 70% 兩者都有、15% 只有 Email、15% 只有手機
        pick = rng.random()
        people.append({
            "email": None if pick >= 0.85 else f"hist{index:03d}@example.com",
            "phone": None if 0.70 <= pick < 0.85 else f"09{rng.randint(0, 99999999):08d}",
            "name": name,
        })
    return people


def _record(rng: random.Random, person: dict[str, Any], blacklisted: str, first: bool) -> dict[str, Any]:
    base = {"Email": person["email"], "手機": person["phone"], "姓名": person["name"], "黑名單": blacklisted}
    if blacklisted == "是" and first:
        return {**base, "紀錄類型": None, "起始日": None, "結束日": None, "職缺／職稱": None,
                "面試日期": None, "結果": None, "備註": "範例：黑名單，內部原因"}
    note = rng.choice(NOTES)
    if rng.random() < 0.6:  # 應徵
        start = _date_between(rng, date(2024, 1, 1), date(2026, 11, 15))
        interview = None
        outcome = None
        roll = rng.random()
        if roll < 0.5:  # 有面試，結果錄取或未錄取
            interview = (start + timedelta(days=rng.randint(3, 20))).isoformat()
            outcome = "錄取" if rng.random() < 0.15 else "未錄取"
        elif roll < 0.7:  # 有面試但還沒有結果
            interview = (start + timedelta(days=rng.randint(3, 20))).isoformat()
        elif roll < 0.9:  # 沒有面試，未通過篩選
            outcome = "未通過篩選"
        # 其餘：沒有面試、沒有結果
        return {**base, "紀錄類型": "應徵", "起始日": start.isoformat(), "結束日": None,
                "職缺／職稱": rng.choice([j["title"] for j in JOBS] + OTHER_TITLES),
                "面試日期": interview, "結果": outcome, "備註": note}
    # 任職：六成有結束日，四成目前在職（結束日留空）
    start = _date_between(rng, date(2015, 1, 1), date(2025, 1, 1))
    end = start + timedelta(days=rng.randint(180, 365 * 6)) if rng.random() < 0.6 else None
    return {**base, "紀錄類型": "任職", "起始日": start.isoformat(),
            "結束日": end.isoformat() if end else None, "職缺／職稱": rng.choice(WORK_TITLES),
            "面試日期": None, "結果": None, "備註": note}


def build_rows(conn: sqlite3.Connection, count: int, seed: int) -> list[dict[str, Any]]:
    rng = random.Random(seed + 11)
    people = _people(conn, rng)
    rows: list[dict[str, Any]] = []
    keys: set[tuple] = set()
    for number in range(count * 2):  # 重複的列會略過，多產生一些備用
        if len(rows) >= count:
            break
        index = number % len(people)  # 每人依序輪流，列數平均分配
        person = people[index]
        blacklisted = "是" if index % BLACKLIST_EVERY == 0 else "否"
        record = _record(rng, person, blacklisted, first=number < len(people))
        key = (person["email"] or person["phone"], record["紀錄類型"], record["起始日"], record["職缺／職稱"])
        if record["紀錄類型"] is not None and key in keys:
            continue
        keys.add(key)
        rows.append(record)
    return rows


def _workbook(rows: list[dict[str, Any]]) -> bytes:
    wb = Workbook()
    sheet = wb.active
    sheet.title = "歷史紀錄"
    sheet.append(COLUMNS)
    for row in rows:
        sheet.append([row[column] for column in COLUMNS])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


MATCHED_PEOPLE = 80  # 從履歷隨機抽出的人數（排除已經與履歷相連的 PEOPLE_LINKED 人）
MATCHED_HIRED = 20   # 其中錄取的人數；錄取者多一列任職（起始日為就業日）


def build_interview_rows(conn: sqlite3.Connection, seed: int = 42) -> list[dict[str, Any]]:
    """從履歷隨機抽 MATCHED_PEOPLE 人（排除既有的 60 位連結人物），每人 3 列應徵：
    投遞日有先後；第 1 列未通過篩選、第 2 列有面試未錄取、第 3 列有面試；其中 MATCHED_HIRED 人在第 3 列錄取，
    並多一列任職（起始日為錄取後 14 天，職稱為該履歷的應徵職缺）。
    應徵職缺一律用該履歷自己的職缺。"""
    rng = random.Random(seed + 31)
    # 已經在歷史資料中的人（含 60 位與履歷相連的人物與黑名單）不再抽，避免同一人有兩批紀錄
    linked = {row["email"] for row in conn.execute("SELECT email FROM candidate_history WHERE email IS NOT NULL")}
    candidates = [dict(row) for row in conn.execute(
        "SELECT r.email, r.phone, r.name, j.title AS job_title FROM resumes r JOIN jobs j ON j.id = r.job_id"
        " WHERE r.parse_failed = 0 AND r.origin = '應徵' AND r.email IS NOT NULL AND r.phone IS NOT NULL"
        " ORDER BY r.id")]
    # 同一人只算一次；排除已經與履歷相連的人
    seen: set[str] = set(linked)
    pool = []
    for person in candidates:
        if person["email"] in seen:
            continue
        seen.add(person["email"])
        pool.append(person)
    # 履歷不夠多時（例如測試用的小資料）就全部使用，不會出錯
    chosen = rng.sample(pool, min(MATCHED_PEOPLE, len(pool)))
    hired = set(rng.sample(range(len(chosen)), min(MATCHED_HIRED, len(chosen))))
    rows: list[dict[str, Any]] = []
    for index, person in enumerate(chosen):
        base = {"Email": person["email"], "手機": person["phone"], "姓名": person["name"],
                "黑名單": "否", "備註": None}
        start = date(2025, 7, 1) + timedelta(days=rng.randint(0, 200))
        first_apply = start
        second_apply = first_apply + timedelta(days=rng.randint(60, 120))
        third_apply = second_apply + timedelta(days=rng.randint(60, 120))
        second_interview = second_apply + timedelta(days=rng.randint(7, 14))
        third_interview = third_apply + timedelta(days=rng.randint(7, 14))
        rows.append({**base, "紀錄類型": "應徵", "起始日": first_apply.isoformat(), "結束日": None,
                     "職缺／職稱": person["job_title"], "面試日期": None, "結果": "未通過篩選"})
        rows.append({**base, "紀錄類型": "應徵", "起始日": second_apply.isoformat(), "結束日": None,
                     "職缺／職稱": person["job_title"], "面試日期": second_interview.isoformat(), "結果": "未錄取"})
        is_hired = index in hired
        rows.append({**base, "紀錄類型": "應徵", "起始日": third_apply.isoformat(), "結束日": None,
                     "職缺／職稱": person["job_title"], "面試日期": third_interview.isoformat(),
                     "結果": "錄取" if is_hired else "未錄取"})
        if is_hired:
            on_board = third_interview + timedelta(days=14)
            rows.append({**base, "紀錄類型": "任職", "起始日": on_board.isoformat(), "結束日": None,
                         "職缺／職稱": person["job_title"], "面試日期": None, "結果": None})
    return rows


def _import(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    """走正式匯入流程（parse_rows → validate → store），格式有錯會拋出 RuntimeError。回傳新增＋更新的列數。"""
    content = _workbook(rows)
    parsed, file_errors = parse_rows(content)
    if file_errors:
        raise RuntimeError(f"歷史紀錄假資料的檔案格式錯誤：{file_errors[0]}")
    result = validate(conn, parsed)
    if result["summary"]["errors"]:
        first = next(item for item in result["rows"] if item["error"])
        raise RuntimeError(f"歷史紀錄假資料有錯誤列：{first['error']}")
    counts = store(conn, result["rows"], None)
    return counts["新增"] + counts["更新"]


def add_history_samples(conn: sqlite3.Connection, count: int = 300, seed: int = 42) -> int:
    """產生 count 列歷史紀錄，經匯入流程寫入，回傳寫入列數。格式錯誤會拋出 RuntimeError。"""
    rows = build_rows(conn, count, seed)
    return _import(conn, rows)


def add_interview_samples(conn: sqlite3.Connection, seed: int = 42) -> int:
    """從履歷抽出的 80 人，每人 3 列應徵（＋錄取者的任職），經匯入流程寫入。沒有可用的履歷時不寫入。"""
    rows = build_interview_rows(conn, seed)
    return _import(conn, rows) if rows else 0

