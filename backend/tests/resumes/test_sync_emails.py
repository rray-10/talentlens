# 同步信件（P03「同步信件」與每日排程）：權限、設定、去重、單次上限、鎖、存取紀錄、Outlook（Graph 以假 HTTP 測試）
from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.features.importer import sync
from backend.features.importer.service import FileResult
from backend.features.importer.mailbox import GraphMailbox, LocalFolderMailbox, MailboxError, MailItem

from ..importer.test_store import make_eml as platform_eml
from .conftest import ADMIN, MANAGER_A, RECRUITER_A, as_user
from .test_import_eml import generic_eml

URL = "/api/imports/sync"


@pytest.fixture
def mailbox_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """本機資料夾信箱；db.ROOT 指到暫存資料夾，原始信件與鎖檔都不會寫進專案。"""
    from backend import db

    monkeypatch.setattr(db, "ROOT", tmp_path)
    folder = tmp_path / "mailbox"
    folder.mkdir()
    monkeypatch.setenv("TL_MAILBOX", "local")
    monkeypatch.setenv("TL_MAILBOX_DIR", str(folder))
    for name in ("GEMINI_API_KEY", "LLM_PROVIDER", "CLAMAV_ENABLED", "TL_DEV_PARSE_LOG"):
        monkeypatch.delenv(name, raising=False)
    return folder


def put(folder: Path, name: str, raw: bytes, days_ago: float = 0) -> Path:
    path = folder / name
    path.write_bytes(raw)
    stamp = time.time() - days_ago * 86400
    os.utime(path, (stamp, stamp))
    return path


def test_manager_gets_403(client: TestClient, mailbox_dir: Path) -> None:
    resp = client.post(URL, headers=as_user(MANAGER_A))
    assert resp.status_code == 403


def test_not_configured_returns_400(client: TestClient, mailbox_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TL_MAILBOX")
    resp = client.post(URL, headers=as_user(RECRUITER_A))
    assert resp.status_code == 400
    assert resp.json()["code"] == "MAILBOX_NOT_CONFIGURED"


def test_missing_folder_returns_502(client: TestClient, mailbox_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_MAILBOX_DIR", str(mailbox_dir / "nope"))
    resp = client.post(URL, headers=as_user(RECRUITER_A))
    assert resp.status_code == 502
    assert resp.json()["code"] == "MAILBOX_UNAVAILABLE"


def test_sync_imports_new_mail_as_auto_and_dedupes(
    client: TestClient, conn: sqlite3.Connection, mailbox_dir: Path
) -> None:
    put(mailbox_dir, "a.eml", platform_eml("<s-1>"))
    put(mailbox_dir, "other.eml", generic_eml("s-2"))
    put(mailbox_dir, "old.eml", platform_eml("<s-old>"), days_ago=10)  # 超過回溯天數，不處理

    body = client.post(URL, headers=as_user(RECRUITER_A)).json()
    assert (body["total"], body["added"], body["skipped"], body["has_more"]) == (2, 1, 1, False)

    processed = conn.execute("SELECT via, imported_by FROM processed_messages WHERE message_id IN ('s-1', '<s-1>')").fetchone()
    assert (processed["via"], processed["imported_by"]) == ("自動收信", None)

    # 再按一次：應徵信已處理過，不重複建立；不支援的格式依設計每次重跑，仍為略過
    again = client.post(URL, headers=as_user(ADMIN)).json()
    assert (again["added"], again["duplicate"], again["skipped"]) == (0, 1, 1)
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1

    logs = conn.execute(
        "SELECT user_id FROM access_logs WHERE action = 'import_emails' AND target_type = 'mailbox_sync' ORDER BY id"
    ).fetchall()
    assert [r["user_id"] for r in logs] == [RECRUITER_A, ADMIN]


def test_limit_reports_has_more_and_next_run_continues(
    conn: sqlite3.Connection, mailbox_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for i in range(3):
        put(mailbox_dir, f"{i}.eml", b"x", days_ago=0.1 - i * 0.01)  # 0、1、2 由舊到新
    seen: set[str] = set()

    def fake_import(conn, name, raw, *, imported_by, client):
        outcome = "已存在略過" if name in seen else "新增"
        seen.add(name)
        return FileResult(name, outcome)

    monkeypatch.setattr(sync, "import_one", fake_import)
    mailbox = LocalFolderMailbox(mailbox_dir)

    first = sync.sync_mailbox(conn, mailbox, limit=2)
    assert [r.file_name for r in first.results] == ["0.eml", "1.eml"] and first.has_more

    second = sync.sync_mailbox(conn, mailbox, limit=2)
    assert [r.outcome for r in second.results] == ["已存在略過", "已存在略過", "新增"]
    assert not second.has_more


def test_unsupported_format_does_not_use_up_limit(conn: sqlite3.Connection, mailbox_dir: Path) -> None:
    # 不支援的格式每次都會重跑；不能因此卡住後面的新信
    put(mailbox_dir, "u1.eml", generic_eml("u-1"), days_ago=0.3)
    put(mailbox_dir, "u2.eml", generic_eml("u-2"), days_ago=0.2)
    put(mailbox_dir, "new.eml", platform_eml("<u-new>"), days_ago=0.1)
    mailbox = LocalFolderMailbox(mailbox_dir)
    sync.sync_mailbox(conn, mailbox, limit=1, client=None)
    sync.sync_mailbox(conn, mailbox, limit=1, client=None)
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1


def test_concurrent_sync_returns_409(client: TestClient, mailbox_dir: Path) -> None:
    with sync.sync_lock():
        resp = client.post(URL, headers=as_user(RECRUITER_A))
    assert resp.status_code == 409
    assert resp.json()["code"] == "SYNC_IN_PROGRESS"
    # 鎖釋放後可以再同步
    assert client.post(URL, headers=as_user(RECRUITER_A)).status_code == 200


def test_cli_runs_without_user(conn: sqlite3.Connection, mailbox_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    put(mailbox_dir, "a.eml", platform_eml("<cli-1>"))
    assert sync.main([]) == 0
    assert "同步完成" in capsys.readouterr().out
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1
    log = conn.execute("SELECT user_id FROM access_logs WHERE target_type = 'mailbox_sync'").fetchone()
    assert log is not None and log["user_id"] is None


def test_cli_fails_when_not_configured(mailbox_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TL_MAILBOX")
    assert sync.main([]) == 1


# ---- Outlook（Microsoft Graph）：以假的 HTTP 回應測試請求格式與錯誤處理 ----


def _graph(handler) -> GraphMailbox:
    return GraphMailbox("tenant", "client", "secret", "hr@company.test", http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_graph_lists_pages_and_fetches_mime() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "login.microsoftonline.com":
            return httpx.Response(200, json={"access_token": "tok"})
        assert request.headers["Authorization"] == "Bearer tok"
        if request.url.path.endswith("/$value"):
            return httpx.Response(200, content=b"raw-mime")
        if "page2" in str(request.url):
            return httpx.Response(200, json={"value": [{"id": "m2", "subject": "B", "receivedDateTime": "2026-12-14T02:00:00Z"}]})
        return httpx.Response(
            200,
            json={
                "value": [{"id": "m1", "subject": "A", "receivedDateTime": "2026-12-14T01:00:00Z"}],
                "@odata.nextLink": "https://graph.microsoft.com/v1.0/next?page2",
            },
        )

    box = _graph(handler)
    items = box.list_messages(datetime(2026, 12, 11, tzinfo=timezone.utc))
    assert [i.id for i in items] == ["m1", "m2"]
    assert "receivedDateTime ge 2026-12-11T00:00:00Z" in seen[1].url.params["$filter"]
    assert box.fetch_raw(items[0]) == b"raw-mime"
    # token 只取一次
    assert sum(1 for r in seen if r.url.host == "login.microsoftonline.com") == 1


def test_graph_auth_failure_raises_mailbox_error() -> None:
    box = _graph(lambda request: httpx.Response(401, json={"error": "invalid_client"}))
    with pytest.raises(MailboxError, match="授權失敗"):
        box.list_messages(datetime.now(timezone.utc) - timedelta(days=1))


def test_fetch_failure_is_recorded_not_fatal(conn: sqlite3.Connection, mailbox_dir: Path) -> None:
    class FlakyMailbox:
        def list_messages(self, since: datetime) -> list[MailItem]:
            now = datetime.now(timezone.utc)
            return [MailItem("x", "壞掉的信", now), MailItem("y", "好的信", now)]

        def fetch_raw(self, item: MailItem) -> bytes:
            if item.id == "x":
                raise MailboxError("無法讀取 x")
            return platform_eml("<flaky-ok>")

    summary = sync.sync_mailbox(conn, FlakyMailbox(), client=None)
    assert [r.outcome for r in summary.results] == ["無法讀取", "新增"]
