"""P03 匯出 Excel：權限、資料範圍、篩選與排序、不含個資、公式注入、存取紀錄、筆數上限。（合成資料）"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from openpyxl import load_workbook

from backend.features.resumes import export

from .conftest import ADMIN, JOB_A, JOB_B, MANAGER_A, RECRUITER_A, as_user

TAIPEI = timezone(timedelta(hours=8))
URL = "/api/resumes/export.xlsx"


def _days_ago(days: int) -> str:
    return (datetime.now(TAIPEI) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def _rows(response) -> list[list[object]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == export.XLSX_MEDIA_TYPE
    ws = load_workbook(BytesIO(response.content)).active
    return [list(row) for row in ws.iter_rows(values_only=True)]


def _column(rows: list[list[object]], header: str) -> list[object]:
    index = rows[0].index(header)
    return [row[index] for row in rows[1:]]


def test_exports_all_matching_rows_not_just_one_page(client, add_resume):
    for i in range(25):
        add_resume(received_at=_days_ago(1), name=f"人{i:02d}")
    rows = _rows(client.get(URL, headers=as_user(ADMIN)))
    assert rows[0] == export.HEADERS
    assert len(rows) == 26


def test_follows_filters_and_sort(client, add_resume):
    add_resume(received_at=_days_ago(1), name="Bob", match_result="符合")
    add_resume(received_at=_days_ago(2), name="Amy", match_result="符合")
    add_resume(received_at=_days_ago(3), name="Cat", match_result="待確認")
    asc = _rows(client.get(f"{URL}?match_result=符合&sort=name&order=asc", headers=as_user(ADMIN)))
    assert _column(asc, "姓名") == ["Amy", "Bob"]
    desc = _rows(client.get(f"{URL}?match_result=符合&sort=name&order=desc", headers=as_user(ADMIN)))
    assert _column(desc, "姓名") == ["Bob", "Amy"]


def test_recruiter_exports_only_own_jobs(client, add_resume):
    add_resume(received_at=_days_ago(1), job_id=JOB_A, name="自己的")
    add_resume(received_at=_days_ago(1), job_id=JOB_B, name="別人的")
    rows = _rows(client.get(URL, headers=as_user(RECRUITER_A)))
    assert _column(rows, "姓名") == ["自己的"]


def test_manager_forbidden(client, add_resume, forward):
    rid = add_resume(received_at=_days_ago(1))
    forward(rid, MANAGER_A)
    response = client.get(URL, headers=as_user(MANAGER_A))
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_requires_login(client):
    assert client.get(URL).status_code == 401


def test_no_contact_or_sensitive_fields(client, add_resume):
    add_resume(received_at=_days_ago(1), email="secret@example.com", phone="0912345678")
    response = client.get(URL, headers=as_user(ADMIN))
    rows = _rows(response)
    flat = " ".join(str(v) for row in rows for v in row if v is not None)
    assert "secret@example.com" not in flat
    assert "0912345678" not in flat
    for banned in ("Email", "電話", "性別", "年齡", "生日", "出生", "婚姻", "兵役", "國籍", "身高", "體重"):
        assert all(banned not in header for header in rows[0])


def test_formula_like_text_is_stored_as_text(client, add_resume):
    add_resume(received_at=_days_ago(1), name='=HYPERLINK("http://evil","x")', school="+SUM(A1)")
    response = client.get(URL, headers=as_user(ADMIN))
    ws = load_workbook(BytesIO(response.content)).active
    name_cell = ws.cell(row=2, column=export.HEADERS.index("姓名") + 1)
    school_cell = ws.cell(row=2, column=export.HEADERS.index("學校") + 1)
    assert name_cell.data_type == "s"
    assert name_cell.value == '=HYPERLINK("http://evil","x")'
    assert school_cell.data_type == "s"


def test_writes_access_log_without_content(client, add_resume, conn):
    add_resume(received_at=_days_ago(1), name="王大明")
    client.get(f"{URL}?q=王大明", headers=as_user(ADMIN))
    logs = conn.execute(
        "SELECT * FROM access_logs WHERE action = 'export_excel'"
    ).fetchall()
    assert len(logs) == 1
    assert logs[0]["user_id"] == ADMIN
    assert "王大明" not in " ".join(str(v) for v in tuple(logs[0]))


def test_too_many_rows_rejected(client, add_resume, monkeypatch: pytest.MonkeyPatch, conn):
    monkeypatch.setattr(export, "MAX_EXPORT_ROWS", 2)
    for _ in range(3):
        add_resume(received_at=_days_ago(1))
    response = client.get(URL, headers=as_user(ADMIN))
    assert response.status_code == 400
    assert response.json()["code"] == "EXPORT_TOO_LARGE"
    assert conn.execute("SELECT count(*) FROM access_logs WHERE action = 'export_excel'").fetchone()[0] == 0


def test_invalid_filter_rejected(client):
    response = client.get(f"{URL}?status=亂填", headers=as_user(ADMIN))
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_STATUS"
