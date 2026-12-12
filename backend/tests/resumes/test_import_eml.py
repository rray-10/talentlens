# 匯入信件 API（US-17）：權限、批次上限、單一管線（store）、去重、追問掛回、寫入紀錄
from __future__ import annotations

import io
import sqlite3
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db

from ..importer.test_store import make_eml as platform_eml
from .conftest import ADMIN, MANAGER_A, RECRUITER_A, as_user


def generic_eml(message_id: str, subject: str = "應徵 Java 後端工程師", sender: str = "Applicant@Example.com") -> bytes:
    """不是任何平台格式的信：單純測試去重與「不支援的格式」。"""
    msg = EmailMessage()
    msg["Message-ID"] = f"<{message_id}>"
    msg["From"] = f"王小華 <{sender}>"
    msg["To"] = "hr@company.test"
    msg["Subject"] = subject
    msg["Date"] = format_datetime(datetime(2026, 12, 3, 4, 11, tzinfo=timezone.utc))
    msg.set_content("您好，附上我的履歷，謝謝。")
    return msg.as_bytes()


@pytest.fixture
def raw_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # 原始信件寫入暫存目錄，不寫進專案的 data/
    monkeypatch.setattr(db, "ROOT", tmp_path)
    return tmp_path


def upload(client: TestClient, files: list[tuple[str, bytes]], user: int = RECRUITER_A):
    multipart = [("files", (name, io.BytesIO(data), "message/rfc822")) for name, data in files]
    return client.post("/api/imports/eml", files=multipart, headers=as_user(user))


def test_manager_gets_403(client: TestClient, raw_root: Path) -> None:
    resp = upload(client, [("a.eml", platform_eml("<m-1>"))], user=MANAGER_A)
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


def test_too_many_files_rejects_whole_batch(client: TestClient, raw_root: Path) -> None:
    files = [(f"{i}.eml", platform_eml(f"<m-{i}>")) for i in range(51)]
    resp = upload(client, files)
    assert resp.status_code == 400
    assert resp.json()["code"] == "TOO_MANY_FILES"


def test_import_counts_and_creates_resume_from_platform_mail(
    client: TestClient, conn: sqlite3.Connection, raw_root: Path
) -> None:
    files = [
        ("ok.eml", platform_eml("<m-ok>")),
        ("generic.eml", generic_eml("m-generic")),
        ("notes.txt", b"not an eml"),
        ("broken.eml", b"no headers at all"),
    ]
    body = upload(client, files).json()
    assert body["total"] == 4
    assert body["added"] == 1
    assert body["skipped"] == 1  # 不支援的格式：不寫入，結果列出主旨
    assert body["unreadable"] == 2

    row = conn.execute("SELECT email, received_at, imported_by, parse_failed FROM resumes").fetchone()
    assert row["email"] == "ming.wang@example.com"
    assert row["received_at"] == "2026-10-01 09:30:00"
    assert row["imported_by"] == RECRUITER_A

    processed = conn.execute("SELECT kind, imported_by FROM processed_messages").fetchone()
    assert (processed["kind"], processed["imported_by"]) == ("應徵", RECRUITER_A)

    stored = conn.execute("SELECT raw_path FROM emails").fetchone()["raw_path"]
    assert (raw_root / "data" / stored).is_file()

    log = conn.execute("SELECT action, user_id FROM access_logs WHERE action = 'import_emails'").fetchone()
    assert log is not None and log["user_id"] == RECRUITER_A


def test_reimport_same_file_is_skipped(client: TestClient, conn: sqlite3.Connection, raw_root: Path) -> None:
    files = [("same.eml", platform_eml("<m-dup>"))]
    upload(client, files)
    body = upload(client, files).json()
    assert body["duplicate"] == 1
    assert body["added"] == 0
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1


def test_followup_attaches_to_existing_resume(
    client: TestClient, conn: sqlite3.Connection, raw_root: Path
) -> None:
    upload(client, [("first.eml", platform_eml("<m-first>"))])
    body = upload(
        client, [("re.eml", generic_eml("m-re", subject="Re: 應徵 Java 後端工程師", sender="ming.wang@example.com"))]
    ).json()
    assert body["followup"] == 1
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1
    kinds = [r["kind"] for r in conn.execute("SELECT kind FROM emails ORDER BY id")]
    assert kinds == ["應徵", "追問"]


def test_followup_without_original_is_recorded_not_created(
    client: TestClient, conn: sqlite3.Connection, raw_root: Path
) -> None:
    body = upload(client, [("re.eml", generic_eml("m-re2", subject="Re: 詢問", sender="nobody@example.com"))]).json()
    assert body["added"] == 0
    assert body["skipped"] == 1
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 0


def test_admin_can_import(client: TestClient, conn: sqlite3.Connection, raw_root: Path) -> None:
    body = upload(client, [("admin.eml", platform_eml("<m-admin>"))], user=ADMIN).json()
    assert body["added"] == 1


def test_legacy_bracketed_message_id_is_treated_as_duplicate(
    client: TestClient, conn: sqlite3.Connection, raw_root: Path
) -> None:
    # 既有資料（先前批次載入）的 message_id 帶尖括號；同一封信匯入時必須判定為已存在
    conn.execute(
        "INSERT INTO resumes (received_at, email, parse_failed) VALUES ('2026-10-05 09:25:00', 'a@example.com', 1)"
    )
    conn.execute(
        "INSERT INTO processed_messages (message_id, kind, resume_id, via) VALUES ('<m-legacy>', '應徵', 1, '自動收信')"
    )
    conn.commit()

    body = upload(client, [("legacy.eml", platform_eml("<m-legacy>"))]).json()
    assert body["duplicate"] == 1
    assert body["added"] == 0
    assert "對應履歷 #1" in body["results"][0]["detail"]
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1
