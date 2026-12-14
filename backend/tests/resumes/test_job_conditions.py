"""職缺條件 Excel 匯入（P07）：預覽、整批不匯入、重新匯入停用舊條件、匯入後重新判定。（合成資料）"""
from __future__ import annotations

import io
import sqlite3

from openpyxl import Workbook

from .conftest import ADMIN, JOB_A, RECRUITER_A, ResumeFactory, as_user


def xlsx(rows: list[list[object]], headers: list[str] | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers or ["職缺", "類型", "條件種類", "條件內容"])
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def upload(client, content: bytes, dry_run: bool = True, user: int = ADMIN):
    return client.post(
        f"/api/admin/job-conditions/import?dry_run={'true' if dry_run else 'false'}",
        files={"file": ("conditions.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=as_user(user),
    )


GOOD = [
    ["Java 後端工程師", "必要", "學歷", "大學以上"],
    ["Java 後端工程師", "必要", "技能關鍵字", "Java"],
    ["Java 後端工程師", "加分", "工作年資", "3 年以上"],
]


def test_dry_run_previews_without_writing(client, conn: sqlite3.Connection) -> None:
    res = upload(client, xlsx(GOOD), dry_run=True)
    assert res.status_code == 200
    body = res.json()
    assert body["imported"] is False and body["summary"]["valid"] == 3 and body["summary"]["errors"] == 0
    assert body["summary"]["by_job"] == {"Java 後端工程師": {"必要": 2, "加分": 1}}
    assert conn.execute("SELECT COUNT(*) FROM job_conditions").fetchone()[0] == 0


def test_any_error_blocks_the_whole_file(client, conn: sqlite3.Connection) -> None:
    bad = GOOD + [["不存在的職缺", "必要", "學歷", "大學"], ["Java 後端工程師", "必要", "工作年資", "很多年"]]
    preview = upload(client, xlsx(bad), dry_run=True).json()
    errors = {row["row"]: row["error"] for row in preview["rows"] if row["error"]}
    assert set(errors) == {5, 6}
    assert "找不到職缺" in errors[5] and "數字" in errors[6]
    res = upload(client, xlsx(bad), dry_run=False)
    assert res.status_code == 400 and res.json()["code"] == "VALIDATION_ERROR"
    assert conn.execute("SELECT COUNT(*) FROM job_conditions").fetchone()[0] == 0


def test_missing_header_is_rejected(client) -> None:
    res = upload(client, xlsx(GOOD, headers=["職缺", "類型", "條件內容"]), dry_run=True)
    assert res.status_code == 400 and res.json()["code"] == "INVALID_FILE"


def test_import_then_reimport_deactivates_old_and_reevaluates(
    client, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A, degree="學士", skills=("Java",), match_result="待確認")
    conn.commit()
    res = upload(client, xlsx(GOOD), dry_run=False)
    assert res.status_code == 200 and res.json()["imported"] is True
    assert res.json()["re_evaluated"] == 1
    assert conn.execute("SELECT match_result FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == "符合"

    # 第二次匯入：只剩一個條件，舊的停用但保留
    upload(client, xlsx([["Java 後端工程師", "必要", "學歷", "碩士"]]), dry_run=False)
    active = conn.execute("SELECT COUNT(*) FROM job_conditions WHERE job_id = ? AND is_active = 1", (JOB_A,)).fetchone()[0]
    inactive = conn.execute("SELECT COUNT(*) FROM job_conditions WHERE job_id = ? AND is_active = 0", (JOB_A,)).fetchone()[0]
    assert (active, inactive) == (1, 3)


def test_only_admin_can_import(client) -> None:
    res = upload(client, xlsx(GOOD), dry_run=True, user=RECRUITER_A)
    assert res.status_code == 403
