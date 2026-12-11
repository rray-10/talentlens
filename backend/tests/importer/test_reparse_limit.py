# 重新解析的次數上限：store.reparse_failed 的 exclude／on_failed、已封存不處理，
# 以及自動收信累計失敗次數、滿 3 次不再送 AI、成功後清除次數。
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from backend import db
from backend.core import clock
from backend.features.importer import fetch, store

from .test_freeform import AI_REPLY, FakeClient, self_mail
from .test_store import conn  # noqa: F401  （fixture）


def failed_resume(conn: sqlite3.Connection) -> int:  # noqa: F811
    result = store.import_eml(conn, self_mail(), client=FakeClient(error=True))
    assert result.resume_id is not None
    return result.resume_id


def test_exclude_skips_resume_without_calling_ai(conn: sqlite3.Connection) -> None:  # noqa: F811
    rid = failed_resume(conn)
    client = FakeClient(AI_REPLY)
    assert store.reparse_failed(conn, client, exclude={rid}) == []
    assert client.calls == []


def test_on_failed_reports_resume_id(conn: sqlite3.Connection) -> None:  # noqa: F811
    rid = failed_resume(conn)
    failed: list[int] = []
    assert store.reparse_failed(conn, FakeClient(error=True), on_failed=failed.append) == []
    assert failed == [rid]


def test_archived_resume_is_not_reparsed(conn: sqlite3.Connection) -> None:  # noqa: F811
    rid = failed_resume(conn)
    conn.execute("UPDATE resumes SET archived_at = '2026-12-01 10:00:00', archive_reason = '其他', archived_by = 1 WHERE id = ?", (rid,))
    conn.commit()
    client = FakeClient(AI_REPLY)
    assert store.reparse_failed(conn, client) == []
    assert client.calls == []


@pytest.fixture
def no_inbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "inbox"
    monkeypatch.setenv("TL_MAIL_INBOX", str(folder))
    monkeypatch.setattr(fetch, "_last_reparse", None)
    return folder


def run_one_day(conn: sqlite3.Connection, client: FakeClient, day: int, monkeypatch: pytest.MonkeyPatch) -> int:  # noqa: F811
    monkeypatch.setattr(clock, "now", lambda: clock.parse(f"2026-12-{day:02d} 08:00:00"))
    return fetch.fetch_mailbox(conn, client=client).reparsed


def attempts_file() -> dict[str, int]:
    return json.loads((db.ROOT / "data" / "emails" / "reparse_attempts.json").read_text(encoding="utf-8"))


def test_gives_up_after_three_failed_days(
    conn: sqlite3.Connection, no_inbox: Path, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    rid = failed_resume(conn)
    client = FakeClient(error=True)
    for day in (1, 2, 3, 4, 5):
        run_one_day(conn, client, day, monkeypatch)
    assert len(client.calls) == 3  # 第 4、5 天不再送 AI
    assert attempts_file() == {str(rid): 3}
    # 履歷本身不變：仍標示解析失敗，等 HR 手動補填
    assert conn.execute("SELECT parse_failed FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == 1


def test_success_clears_count(
    conn: sqlite3.Connection, no_inbox: Path, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    rid = failed_resume(conn)
    run_one_day(conn, FakeClient(error=True), 1, monkeypatch)
    assert attempts_file() == {str(rid): 1}
    assert run_one_day(conn, FakeClient(AI_REPLY), 2, monkeypatch) == 1
    assert attempts_file() == {}


def test_corrupt_attempts_file_resets_counts(
    conn: sqlite3.Connection, no_inbox: Path, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    rid = failed_resume(conn)
    path = db.ROOT / "data" / "emails" / "reparse_attempts.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    run_one_day(conn, FakeClient(error=True), 1, monkeypatch)
    assert attempts_file() == {str(rid): 1}
