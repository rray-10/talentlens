# 歷史紀錄 Excel 匯入：欄位與規則檢查、預覽不寫入、確認後取代整份資料、只有管理員可以匯入
from __future__ import annotations

import io
import sqlite3

from fastapi.testclient import TestClient
from openpyxl import Workbook

from .conftest import ADMIN, RECRUITER_A, as_user

HEADERS = ["Email", "手機", "姓名", "紀錄類型", "起始日", "結束日", "職缺／職稱", "面試日期", "結果", "黑名單", "備註"]
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(rows: list[list[object]], headers: list[str] = HEADERS) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "歷史紀錄"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _post(client: TestClient, content: bytes, dry_run: bool = True, user: int = ADMIN):
    return client.post(
        f"/api/admin/candidate-history/import?dry_run={'true' if dry_run else 'false'}",
        files={"file": ("history.xlsx", content, MIME)},
        headers=as_user(user),
    )


GOOD = [
    ["a@example.com", "0912000001", "甲", "應徵", "2025-03-10", None, "行銷企劃", "2025-03-20", "未錄取", "否", None],
    ["b@example.com", None, "乙", "任職", "2022-01-03", "2024-06-30", "後端工程師", None, None, "否", "內部"],
    [None, "0912000003", "丙", None, None, None, None, None, None, "是", "內部原因"],
]


def test_preview_reports_counts_and_writes_nothing(client: TestClient, conn: sqlite3.Connection) -> None:
    res = _post(client, _xlsx(GOOD), dry_run=True)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["imported"] is False
    assert body["summary"]["errors"] == 0
    assert body["summary"]["added"] == 3
    assert body["summary"]["blacklisted_keys"] == 1
    assert [r["action"] for r in body["rows"]] == ["新增", "新增", "新增"]
    assert conn.execute("SELECT count(*) FROM candidate_history").fetchone()[0] == 0


def test_import_merges_and_keeps_existing_rows(client: TestClient, conn: sqlite3.Connection) -> None:
    conn.execute(
        "INSERT INTO candidate_history (email, kind, start_on, job_title) VALUES ('old@example.com', '應徵', '2020-01-01', '舊資料')"
    )
    conn.commit()
    res = _post(client, _xlsx(GOOD), dry_run=False)
    assert res.status_code == 200, res.text
    assert res.json()["added"] == 3
    rows = conn.execute("SELECT email, phone, kind, blacklisted, imported_by FROM candidate_history ORDER BY id").fetchall()
    assert len(rows) == 4  # 既有資料保留，不覆蓋
    assert conn.execute("SELECT count(*) FROM candidate_history WHERE email = 'old@example.com'").fetchone()[0] == 1
    assert all(r["imported_by"] == ADMIN for r in rows[1:])


def test_reimport_same_file_changes_nothing(client: TestClient, conn: sqlite3.Connection) -> None:
    _post(client, _xlsx(GOOD), dry_run=False)
    body = _post(client, _xlsx(GOOD), dry_run=True).json()
    assert [r["action"] for r in body["rows"]] == ["不變", "不變", "不變"]
    assert body["summary"]["added"] == 0


def test_update_changes_fields_but_empty_cells_do_not_clear(client: TestClient, conn: sqlite3.Connection) -> None:
    _post(client, _xlsx([["a@example.com", None, "甲", "應徵", "2025-03-10", None, "行銷企劃", "2025-03-20", None, "否", None]]), dry_run=False)
    # 檔案補上結果、面試日期留空：結果更新，面試日期保留
    updated = [["a@example.com", None, "甲", "應徵", "2025-03-10", None, "行銷企劃", None, "未錄取", "否", "補上結果"]]
    body = _post(client, _xlsx(updated), dry_run=True).json()
    assert body["rows"][0]["action"] == "更新"
    assert "結果" in body["rows"][0]["changes"] and "備註" in body["rows"][0]["changes"]
    _post(client, _xlsx(updated), dry_run=False)
    row = conn.execute("SELECT interview_on, outcome, note FROM candidate_history").fetchone()
    assert (row["interview_on"], row["outcome"], row["note"]) == ("2025-03-20", "未錄取", "補上結果")


def test_duplicate_record_in_file_blocks_import(client: TestClient, conn: sqlite3.Connection) -> None:
    dup = [
        ["a@example.com", None, "甲", "應徵", "2025-03-10", None, "行銷企劃", None, None, "否", None],
        ["a@example.com", None, "甲", "應徵", "2025-03-10", None, "行銷企劃", None, "未錄取", "否", None],
    ]
    body = _post(client, _xlsx(dup), dry_run=True).json()
    assert body["summary"]["errors"] == 1
    assert "重複" in body["rows"][1]["error"]
    assert _post(client, _xlsx(dup), dry_run=False).status_code == 400


def test_blacklist_is_added_but_never_removed_by_import(client: TestClient, conn: sqlite3.Connection) -> None:
    _post(client, _xlsx([["b@example.com", None, "乙", "應徵", "2025-03-10", None, "行銷企劃", None, None, "否", None]]), dry_run=False)
    # 另一份檔案把同一人標為黑名單：既有列也命中
    _post(client, _xlsx([["b@example.com", None, "乙", None, None, None, None, None, None, "是", "內部"]]), dry_run=False)
    assert conn.execute("SELECT blacklisted FROM candidate_history WHERE email = 'b@example.com' AND kind = '應徵'").fetchone()[0] == 1
    # 之後檔案標「否」：不會解除，並提醒
    same_record = [["b@example.com", None, "乙", "應徵", "2025-03-10", None, "行銷企劃", None, None, "否", None]]
    body = _post(client, _xlsx(same_record), dry_run=True).json()
    assert body["rows"][0]["warning"] is not None
    _post(client, _xlsx(same_record), dry_run=False)
    assert conn.execute("SELECT blacklisted FROM candidate_history WHERE email = 'b@example.com' AND kind = '應徵'").fetchone()[0] == 1


def test_errors_block_the_whole_import(client: TestClient, conn: sqlite3.Connection) -> None:
    bad = [
        ["a@example.com", None, "甲", "應徵", "2025-03-10", None, "行銷企劃", "2025-03-01", None, "否", None],  # 面試早於應徵
        [None, None, "無聯絡", "應徵", "2025-03-10", None, "行銷企劃", None, None, "否", None],  # 沒有 Email 與手機
    ]
    body = _post(client, _xlsx(bad), dry_run=True).json()
    assert body["summary"]["errors"] == 2
    res = _post(client, _xlsx(bad), dry_run=False)
    assert res.status_code == 400 and res.json()["code"] == "VALIDATION_ERROR"
    assert conn.execute("SELECT count(*) FROM candidate_history").fetchone()[0] == 0


def test_rules_for_kinds_and_blacklist(client: TestClient) -> None:
    cases = {
        "面試早於應徵": ["a@example.com", None, "甲", "應徵", "2025-03-10", None, "行銷企劃", "2025-03-01", None, "否", None],
        "任職缺起始日": ["a@example.com", None, "甲", "任職", None, None, "工程師", None, None, "否", None],
        "應徵不能有結束日": ["a@example.com", None, "甲", "應徵", "2025-03-10", "2025-04-01", "行銷", None, None, "否", None],
        "未知的紀錄類型": ["a@example.com", None, "甲", "面試", "2025-03-10", None, "行銷", None, None, "否", None],
        "黑名單只能是是或否": ["a@example.com", None, "甲", None, None, None, None, None, None, "也許", None],
        "沒有類型又不是黑名單": ["a@example.com", None, "甲", None, None, None, None, None, None, "否", None],
        "日期格式錯": ["a@example.com", None, "甲", "應徵", "2025/03/10", None, "行銷", None, None, "否", None],
        "手機格式錯": ["a@example.com", "12345", "甲", "應徵", "2025-03-10", None, "行銷", None, None, "否", None],
    }
    for label, row in cases.items():
        body = _post(client, _xlsx([row]), dry_run=True).json()
        assert body["summary"]["errors"] == 1, label


def test_missing_column_rejected(client: TestClient) -> None:
    res = _post(client, _xlsx(GOOD, headers=HEADERS[:-1]), dry_run=True)
    assert res.status_code == 400 and res.json()["code"] == "INVALID_FILE"


def test_only_admin_can_import(client: TestClient) -> None:
    res = _post(client, _xlsx(GOOD), dry_run=True, user=RECRUITER_A)
    assert res.status_code == 403


def test_import_writes_access_log_without_content(client: TestClient, conn: sqlite3.Connection) -> None:
    _post(client, _xlsx(GOOD), dry_run=False)
    row = conn.execute("SELECT action, target_type FROM access_logs WHERE action = 'history_import'").fetchone()
    assert row is not None and row["target_type"] == "candidate_history"
