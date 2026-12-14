"""職缺表 Excel 匯入（P07）：與職缺條件共用上傳端點，依標題列判斷；新增職缺與條件、已有的略過。（合成資料）"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from .conftest import ADMIN, RECRUITER_A, as_user
from .test_job_conditions import upload, xlsx

HEADERS = ["職缺", "類型", "用人量", "部門", "招募負責人", "用人主管", "必要條件", "加分條件", "開缺日", "狀態"]

GOOD = [
    ["資料工程師", "正職", 2, "研發部", "林佳慧", "黃建宏", "學歷：大學以上\n技能關鍵字：Python", "工作年資：3 年以上",
     datetime(2026, 12, 20), "開放"],
    ["研發實習生", "實習", "", "研發部", "王小明", "吳美玲", "", "", "2027/1/5", ""],
    ["測試工程師", "", "", "研發部", "林佳慧", "黃建宏", "技能關鍵字:Selenium", "", "", "關閉"],
]


def jobs_xlsx(rows: list[list[object]], headers: list[str] | None = None) -> bytes:
    return xlsx(rows, headers or HEADERS)


def test_only_admin_can_import(client) -> None:
    assert upload(client, jobs_xlsx(GOOD), user=RECRUITER_A).status_code == 403


def test_job_sheet_is_detected_and_previewed_without_writing(client, conn: sqlite3.Connection) -> None:
    res = upload(client, jobs_xlsx(GOOD), dry_run=True)
    assert res.status_code == 200
    body = res.json()
    assert body["kind"] == "jobs" and body["imported"] is False
    assert body["summary"] == {"valid": 3, "updated": 0, "errors": 0, "skipped": 0}
    assert [r["title"] for r in body["rows"]] == ["資料工程師", "研發實習生", "測試工程師"]
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 2


def test_condition_sheet_still_works(client) -> None:
    body = upload(client, xlsx([["Java 後端工程師", "必要", "學歷", "大學以上"]])).json()
    assert body["kind"] == "conditions" and body["summary"]["valid"] == 1


def test_import_creates_jobs_and_conditions(client, conn: sqlite3.Connection) -> None:
    res = upload(client, jobs_xlsx(GOOD), dry_run=False)
    assert res.status_code == 200 and res.json()["created"] == 3
    rows = {
        r["title"]: r
        for r in conn.execute(
            "SELECT j.id, j.title, j.employment_type, j.headcount, j.opened_at, j.is_open, d.name AS dept,"
            " ur.name AS rec, um.name AS mgr FROM jobs j JOIN departments d ON d.id = j.department_id"
            " JOIN users ur ON ur.id = j.recruiter_id JOIN users um ON um.id = j.hiring_manager_id"
        )
    }
    data = rows["資料工程師"]
    assert (data["employment_type"], data["headcount"], data["opened_at"], data["is_open"]) == ("正職", 2, "2026-12-20", 1)
    assert (data["dept"], data["rec"], data["mgr"]) == ("研發部", "林佳慧", "黃建宏")
    assert rows["研發實習生"]["opened_at"] == "2027-01-05" and rows["研發實習生"]["headcount"] is None
    assert rows["測試工程師"]["is_open"] == 0 and rows["測試工程師"]["employment_type"] is None

    conditions = conn.execute(
        "SELECT type, kind, operator, value, raw_text FROM job_conditions WHERE job_id = ? AND is_active = 1 ORDER BY id",
        (data["id"],),
    ).fetchall()
    assert [tuple(c) for c in conditions] == [
        ("必要", "學歷", ">=", "大學", "大學以上"),
        ("必要", "技能關鍵字", "包含", "Python", "Python"),
        ("加分", "工作年資", ">=", "3", "3 年以上"),
    ]
    listed = {j["title"]: j for j in client.get("/api/admin/jobs", headers=as_user(ADMIN)).json()["items"]}
    assert (listed["資料工程師"]["required_count"], listed["資料工程師"]["preferred_count"]) == (2, 1)
    assert (listed["測試工程師"]["required_count"], listed["研發實習生"]["required_count"]) == (1, 0)

    logs = conn.execute("SELECT COUNT(*) FROM access_logs WHERE action = 'job_create' AND user_id = ?", (ADMIN,)).fetchone()[0]
    assert logs == 3


def _seed_java_conditions(client) -> None:
    rows = [
        ["Java 後端工程師", "必要", "學歷", "大學以上"],
        ["Java 後端工程師", "必要", "技能關鍵字", "Java"],
        ["Java 後端工程師", "加分", "工作年資", "3 年以上"],
    ]
    assert upload(client, xlsx(rows), dry_run=False).status_code == 200


def _active(conn: sqlite3.Connection, title: str) -> list[tuple[str, str]]:
    return [tuple(r) for r in conn.execute(
        "SELECT c.type, c.raw_text FROM job_conditions c JOIN jobs j ON j.id = c.job_id"
        " WHERE j.title = ? AND c.is_active = 1 ORDER BY c.type, c.id", (title,))]


def test_existing_job_updates_only_filled_condition_columns(client, conn: sqlite3.Connection) -> None:
    _seed_java_conditions(client)
    before = conn.execute("SELECT * FROM jobs WHERE title = 'Java 後端工程師'").fetchone()
    # 基本資料欄寫了不同的值（含系統沒有的部門），已有職缺不檢查也不更新；加分條件欄空白 → 不動
    rows = GOOD[:1] + [["Java 後端工程師", "兼職", 9, "設計部", "王小明", "吳美玲", "學歷：碩士以上", "", "", "關閉"]]
    preview = upload(client, jobs_xlsx(rows), dry_run=True).json()
    assert preview["summary"] == {"valid": 1, "updated": 1, "errors": 0, "skipped": 0}
    assert preview["rows"][1]["result"] == "已有職缺，更新條件" and preview["rows"][1]["error"] is None

    body = upload(client, jobs_xlsx(rows), dry_run=False).json()
    assert (body["created"], body["updated"]) == (1, 1)
    assert tuple(conn.execute("SELECT * FROM jobs WHERE title = 'Java 後端工程師'").fetchone()) == tuple(before)
    assert _active(conn, "Java 後端工程師") == [("加分", "3 年以上"), ("必要", "碩士以上")]
    # 舊的必要條件保留為停用
    inactive = conn.execute(
        "SELECT COUNT(*) FROM job_conditions WHERE job_id = ? AND is_active = 0", (before["id"],)).fetchone()[0]
    assert inactive == 2
    assert conn.execute(
        "SELECT COUNT(*) FROM access_logs WHERE action = 'job_update' AND target_id = ?", (before["id"],)
    ).fetchone()[0] == 1


def test_existing_job_with_both_condition_columns_blank_is_skipped(client, conn: sqlite3.Connection) -> None:
    _seed_java_conditions(client)
    rows = GOOD[:1] + [["Java 後端工程師", "正職", 1, "研發部", "林佳慧", "黃建宏", "", "", "", ""]]
    preview = upload(client, jobs_xlsx(rows), dry_run=True).json()
    assert preview["summary"] == {"valid": 1, "updated": 0, "errors": 0, "skipped": 1}
    assert preview["rows"][1]["result"] == "已有職缺，條件空白，略過"
    upload(client, jobs_xlsx(rows), dry_run=False)
    assert _active(conn, "Java 後端工程師") == [("加分", "3 年以上"), ("必要", "大學以上"), ("必要", "Java")]


def test_existing_job_condition_errors_block_the_file(client) -> None:
    rows = [["Java 後端工程師", "", "", "", "", "", "工作年資：很多年", "", "", ""]]
    preview = upload(client, jobs_xlsx(rows), dry_run=True).json()
    assert preview["rows"][0]["error"] == "必要條件：工作年資請填數字，例如「3 年以上」"
    assert upload(client, jobs_xlsx(rows), dry_run=False).json()["code"] == "VALIDATION_ERROR"


def test_existing_job_update_re_evaluates_its_resumes(client, monkeypatch) -> None:
    from backend.features.resumes import matching

    called: list[int] = []
    monkeypatch.setattr(matching, "evaluate_job", lambda conn, job_id: called.append(job_id) or 0)
    rows = [["Java 後端工程師", "", "", "", "", "", "學歷：大學以上", "", "", ""]]
    upload(client, jobs_xlsx(rows), dry_run=False)
    assert called == [1]


def test_all_rows_existing_cannot_be_imported(client) -> None:
    rows = [["Java 後端工程師", "正職", 1, "研發部", "林佳慧", "黃建宏", "", "", "", ""]]
    res = upload(client, jobs_xlsx(rows), dry_run=False)
    assert res.status_code == 400 and res.json()["code"] == "EMPTY"


def test_any_error_blocks_the_whole_file(client, conn: sqlite3.Connection) -> None:
    def row(title: str, **over: object) -> list[object]:
        base = {"類型": "正職", "用人量": 1, "部門": "研發部", "招募負責人": "林佳慧", "用人主管": "黃建宏",
                "必要條件": "", "加分條件": "", "開缺日": "", "狀態": ""}
        base.update(over)
        return [title] + [base[h] for h in HEADERS[1:]]

    bad = GOOD + [
        row("資料工程師"),                          # 檔案內重複
        row("甲", 類型="約聘"),
        row("乙", 用人量=0),
        row("丙", 部門="設計部"),
        row("丁", 招募負責人="黃建宏"),
        row("戊", 用人主管="林佳慧"),
        row("己", 開缺日="下個月"),
        row("庚", 狀態="暫停"),
        row("辛", 必要條件="大學以上"),
        row("壬", 加分條件="興趣：打球"),
        row("癸", 必要條件="工作年資：很多年"),
    ]
    preview = upload(client, jobs_xlsx(bad), dry_run=True).json()
    errors = {r["row"]: r["error"] for r in preview["rows"] if r["error"]}
    assert errors == {
        5: "檔案中重複的職缺「資料工程師」",
        6: "類型只能是「正職」「兼職」「實習」或空白",
        7: "用人量請填 1 以上的整數",
        8: "找不到啟用中的部門「設計部」",
        9: "找不到啟用中的招募負責人「黃建宏」",
        10: "找不到啟用中的用人主管「林佳慧」",
        11: "開缺日格式請用 2026-12-01",
        12: "狀態只能是「開放」「關閉」或空白",
        13: "必要條件「大學以上」請寫成「種類：內容」，例如「學歷：大學以上」",
        14: "加分條件的種類不正確：興趣（可用：學歷、技能關鍵字、語言、證照、工作年資、可配合排班、自由文字）",
        15: "必要條件：工作年資請填數字，例如「3 年以上」",
    }
    res = upload(client, jobs_xlsx(bad), dry_run=False)
    assert res.status_code == 400 and res.json()["code"] == "VALIDATION_ERROR"
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM job_conditions").fetchone()[0] == 0


def test_job_sheet_missing_title_column_is_rejected(client) -> None:
    res = upload(client, jobs_xlsx([["研發部", "林佳慧", "黃建宏"]], headers=["部門", "招募負責人", "用人主管"]))
    assert res.status_code == 400
    assert res.json() == {"code": "INVALID_FILE", "message": "缺少欄位：職缺"}
