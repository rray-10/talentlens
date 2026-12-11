# 自動收信：權限、收件資料夾處理與清理、去重、同時只跑一次、存取紀錄、每日排程時間
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, time, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import db
from backend.app import create_app
from backend.core import clock
from backend.features.importer import fetch, fetch_router
from backend.tests.importer.test_store import make_eml as bank_a_eml

from backend.tests.conftest import FakeClock

from .conftest import ADMIN, MANAGER_A, RECRUITER_A, as_user
from .test_import_eml import make_eml as plain_eml


@pytest.fixture(autouse=True)
def reset_reparse_day(monkeypatch: pytest.MonkeyPatch) -> None:
    # 「今天已重新解析」記在模組變數，每個測試重新開始
    monkeypatch.setattr(fetch, "_last_reparse", None)
    monkeypatch.setattr(fetch, "_status", fetch.FetchStatus())


@pytest.fixture
def inbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # 原始檔與收件資料夾都在暫存目錄；不呼叫外部 AI
    monkeypatch.setattr(db, "ROOT", tmp_path)
    monkeypatch.setattr(fetch, "default_client", lambda: None)
    folder = tmp_path / "inbox"
    monkeypatch.setenv("TL_MAIL_INBOX", str(folder))
    folder.mkdir()
    return folder


@pytest.fixture
def fetch_client(conn: sqlite3.Connection) -> TestClient:
    # 與 main.py 相同：在 create_app 之後註冊抓信路由（不進入 lifespan，排程不啟動）
    app: FastAPI = create_app(db_path=db.DB_PATH, cookie_secure=False)
    app.include_router(fetch_router.router, prefix="/api")
    return TestClient(app)


def post_fetch(client: TestClient, user: int = RECRUITER_A):
    return client.post("/api/imports/fetch", headers=as_user(user))


def get_status(client: TestClient, user: int = RECRUITER_A) -> dict:
    resp = client.get("/api/imports/fetch/status", headers=as_user(user))
    assert resp.status_code == 200
    return resp.json()


def run_fetch(client: TestClient, user: int = RECRUITER_A) -> dict:
    """按下「立即抓信」並等背景抓信完成，回傳結果摘要。"""
    resp = post_fetch(client, user)
    assert resp.status_code == 202
    assert fetch.wait_idle(timeout=10)
    current = get_status(client, user)
    assert current["running"] is False
    assert current["failed"] is False
    return current["result"]


def test_requires_login(fetch_client: TestClient, inbox: Path) -> None:
    assert fetch_client.post("/api/imports/fetch").status_code == 401


def test_manager_gets_403(fetch_client: TestClient, inbox: Path) -> None:
    resp = post_fetch(fetch_client, user=MANAGER_A)
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


def test_fetch_imports_and_cleans_inbox(
    fetch_client: TestClient, conn: sqlite3.Connection, inbox: Path
) -> None:
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    (inbox / "plain.eml").write_bytes(plain_eml("auto-2"))  # 尚無解析器 → 留著
    (inbox / "re.eml").write_bytes(
        plain_eml("auto-3", subject="Re: 應徵 Java 後端工程師", sender="nobody@x.test")
    )  # 追問但找不到原履歷 → 留著，下次再找
    (inbox / "bad.eml").write_bytes(b"garbage")  # 讀不出來 → 留著
    (inbox / "notes.txt").write_bytes(b"not an eml")  # 非 .eml 不處理

    body = run_fetch(fetch_client)
    assert body["total"] == 4
    assert body["added"] == 1
    assert body["kept"] == 3
    assert body["outcomes"]["無法讀取"] == 1

    # 沒處理完的信逐封列出：檔名、結果、原因、主旨（讀不出來的沒有主旨）
    problems = {p["file_name"]: p for p in body["problems"]}
    assert set(problems) == {"bad.eml", "plain.eml", "re.eml"}
    assert problems["plain.eml"]["outcome"] == "不支援的格式"
    assert problems["plain.eml"]["subject"] == "應徵 Java 後端工程師"
    assert "無法辨識信件格式" in problems["plain.eml"]["reason"]
    assert problems["re.eml"]["outcome"] == "追問（找不到原應徵信）"
    assert "自動掛回" in problems["re.eml"]["reason"]
    assert problems["bad.eml"]["outcome"] == "無法讀取"
    assert problems["bad.eml"]["subject"] is None

    assert sorted(p.name for p in inbox.iterdir()) == ["bad.eml", "notes.txt", "plain.eml", "re.eml"]
    row = conn.execute(
        "SELECT via, imported_by, resume_id FROM processed_messages WHERE message_id = '<auto-1>'"
    ).fetchone()
    assert row["via"] == "自動收信"
    assert row["imported_by"] is None
    assert row["resume_id"] is not None
    # 原檔已另存，收件資料夾不留副本
    assert list((db.ROOT / "data" / "emails" / "raw").rglob("*.eml"))


def test_same_mail_again_is_skipped_and_removed(fetch_client: TestClient, inbox: Path) -> None:
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    assert run_fetch(fetch_client)["added"] == 1

    (inbox / "a-copy.eml").write_bytes(bank_a_eml("<auto-1>"))
    body = run_fetch(fetch_client)
    assert body["added"] == 0
    assert body["skipped"] == 1
    assert body["duplicate_submission"] == 0
    assert not (inbox / "a-copy.eml").exists()


def test_duplicate_submission_is_counted_separately(
    fetch_client: TestClient, conn: sqlite3.Connection, inbox: Path
) -> None:
    # 同一人投同一職缺兩次（不同信件）：兩封都建檔，第二筆標為重複，不能算成「略過」
    (inbox / "first.eml").write_bytes(bank_a_eml("<sub-1>"))
    (inbox / "second.eml").write_bytes(bank_a_eml("<sub-2>", date="Fri, 02 Oct 2026 10:00:00 +0800"))
    body = run_fetch(fetch_client)
    assert body["added"] == 1
    assert body["duplicate_submission"] == 1
    assert body["skipped"] == 0
    assert conn.execute("SELECT COUNT(*) FROM resumes WHERE duplicate_of IS NOT NULL").fetchone()[0] == 1


def test_mail_that_exhausted_retries_moves_to_failed(
    fetch_client: TestClient, conn: sqlite3.Connection, inbox: Path
) -> None:
    # 之前已失敗 3 次：store 會回「已處理過」，但沒有履歷，不能當成完成而刪掉
    conn.execute(
        "INSERT INTO processed_messages (message_id, kind, via, retry_count, last_error)"
        " VALUES ('<auto-1>', '處理失敗', '自動收信', 3, 'disk full')"
    )
    conn.commit()
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    (inbox / "failed").mkdir()
    (inbox / "failed" / "a.eml").write_bytes(b"earlier")  # 同名不覆蓋

    body = run_fetch(fetch_client)
    assert body["gave_up"] == 1
    assert body["skipped"] == 0
    assert body["outcomes"] == {"重試已達上限": 1}
    assert not (inbox / "a.eml").exists()
    assert (inbox / "failed" / "a.eml").read_bytes() == b"earlier"
    assert (inbox / "failed" / "a-1.eml").exists()
    [problem] = body["problems"]
    assert problem["file_name"] == "failed/a-1.eml"
    assert problem["outcome"] == "重試已達上限"
    assert problem["subject"]  # 讀得到主旨，方便 HR 找信

    # 下次抓信不會再掃到 failed/ 裡的信
    assert run_fetch(fetch_client)["total"] == 0


def test_failed_mail_is_kept(fetch_client: TestClient, inbox: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    monkeypatch.setattr(
        fetch.store, "import_eml", lambda conn, raw, by, client: fetch.store.ImportResult("x", "處理失敗")
    )
    body = run_fetch(fetch_client)
    assert body["kept"] == 1
    assert (inbox / "a.eml").exists()
    assert body["problems"][0]["reason"] == "寫入資料時發生錯誤，下次抓信會自動重試"


def test_successful_fetch_has_no_problems(fetch_client: TestClient, inbox: Path) -> None:
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    assert run_fetch(fetch_client)["problems"] == []


def test_problem_details_not_in_access_log(
    fetch_client: TestClient, conn: sqlite3.Connection, inbox: Path
) -> None:
    (inbox / "plain.eml").write_bytes(plain_eml("auto-2"))
    run_fetch(fetch_client)
    rows = conn.execute("SELECT * FROM access_logs").fetchall()
    assert all("plain" not in str(tuple(r)) and "應徵" not in str(tuple(r)) for r in rows)


def test_concurrent_fetch_returns_409(fetch_client: TestClient, inbox: Path) -> None:
    assert fetch._lock.acquire(blocking=False)
    try:
        resp = post_fetch(fetch_client)
    finally:
        fetch._lock.release()
    assert resp.status_code == 409
    assert resp.json()["code"] == "FETCH_RUNNING"


def test_manual_fetch_writes_access_log(
    fetch_client: TestClient, conn: sqlite3.Connection, inbox: Path
) -> None:
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    run_fetch(fetch_client, user=ADMIN)
    row = conn.execute(
        "SELECT action, user_id, target_type, target_id FROM access_logs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert dict(row) == {"action": "import_emails", "user_id": ADMIN, "target_type": "mailbox", "target_id": None}


def test_scheduled_run_imports_and_logs_without_user(conn: sqlite3.Connection, inbox: Path) -> None:
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    fetch_router.run_scheduled(db.DB_PATH)
    assert not (inbox / "a.eml").exists()
    row = conn.execute(
        "SELECT action, user_id, target_type FROM access_logs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert dict(row) == {"action": "import_emails", "user_id": None, "target_type": "mailbox_auto"}


def test_scheduled_run_skips_while_manual_fetch_running(conn: sqlite3.Connection, inbox: Path) -> None:
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    assert fetch._lock.acquire(blocking=False)
    try:
        fetch_router.run_scheduled(db.DB_PATH)  # 不拋錯、不處理
    finally:
        fetch._lock.release()
    assert (inbox / "a.eml").exists()


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (datetime(2026, 12, 11, 7, 0, tzinfo=clock.TAIPEI), datetime(2026, 12, 11, 8, 0, tzinfo=clock.TAIPEI)),
        (datetime(2026, 12, 11, 8, 0, tzinfo=clock.TAIPEI), datetime(2026, 12, 12, 8, 0, tzinfo=clock.TAIPEI)),
        (datetime(2026, 12, 11, 9, 0, tzinfo=clock.TAIPEI), datetime(2026, 12, 12, 8, 0, tzinfo=clock.TAIPEI)),
    ],
)
def test_next_run_after(moment: datetime, expected: datetime) -> None:
    assert fetch_router.next_run_after(time(8, 0), moment) == expected


class FakeTimer:
    """模擬計時器：每次等待都比要求的早 early 秒醒來（真實計時器的誤差），到 end 後停止。"""

    def __init__(self, start: datetime, end: datetime, early: float) -> None:
        self.current = start
        self.end = end
        self.early = early

    def now(self) -> datetime:
        return self.current

    def wait(self, timeout: float) -> bool:
        step = max(timeout - self.early, 0.001)
        self.current += timedelta(seconds=step)
        return self.current >= self.end


@pytest.mark.parametrize("early", [0.0, 0.004, 0.5])
def test_scheduler_runs_once_per_day_even_if_timer_wakes_early(early: float) -> None:
    timer = FakeTimer(
        start=datetime(2026, 12, 11, 7, 0, tzinfo=clock.TAIPEI),
        end=datetime(2026, 12, 13, 12, 0, tzinfo=clock.TAIPEI),
        early=early,
    )
    runs: list[datetime] = []
    fetch_router._scheduler_loop(Path("unused.db"), time(8, 0), timer, now=timer.now, run=lambda _: runs.append(timer.now()))
    assert [r.date().day for r in runs] == [11, 12, 13]  # 三天各一次
    assert all(r.hour == 8 and r.minute == 0 for r in runs)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, time(8, 0)), ("07:30", time(7, 30)), ("off", None), ("", None), ("8點", None)],
)
def test_run_at_from_env(monkeypatch: pytest.MonkeyPatch, value: str | None, expected: time | None) -> None:
    if value is None:
        monkeypatch.delenv("TL_AUTO_FETCH_AT", raising=False)
    else:
        monkeypatch.setenv("TL_AUTO_FETCH_AT", value)
    assert fetch_router.run_at_from_env() == expected


def _auto_fetch_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "auto-fetch"]


def test_lifespan_starts_and_stops_scheduler(
    fetch_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_AUTO_FETCH_AT", "08:00")
    with fetch_client:  # 進入 lifespan
        threads = _auto_fetch_threads()
        assert len(threads) == 1
    threads[0].join(timeout=2)
    assert not threads[0].is_alive()


def test_lifespan_off_starts_nothing(fetch_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_AUTO_FETCH_AT", "off")
    with fetch_client:
        assert _auto_fetch_threads() == []


def test_reparse_runs_at_most_once_per_day(
    fetch_client: TestClient, inbox: Path, monkeypatch: pytest.MonkeyPatch, fake_clock: FakeClock
) -> None:
    calls: list[object] = []

    def fake_reparse(conn: sqlite3.Connection, client: object, **_: object) -> list[int]:
        calls.append(client)
        return [7]

    monkeypatch.setattr(fetch.store, "reparse_failed", fake_reparse)

    assert run_fetch(fetch_client)["reparsed"] == 1  # 當天第一次：重新解析
    assert run_fetch(fetch_client)["reparsed"] == 0  # 同一天第二次：略過
    fetch_router.run_scheduled(db.DB_PATH)  # 排程也算同一天，略過
    assert len(calls) == 1

    fake_clock.advance(days=1)
    assert run_fetch(fetch_client)["reparsed"] == 1  # 隔天又會做一次
    assert len(calls) == 2


def test_reparse_failure_is_retried_same_day(
    fetch_client: TestClient, inbox: Path, monkeypatch: pytest.MonkeyPatch, fake_clock: FakeClock
) -> None:
    attempts = {"n": 0}

    def flaky_reparse(conn: sqlite3.Connection, client: object, **_: object) -> list[int]:
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("AI 暫時無法使用")
        return []

    monkeypatch.setattr(fetch.store, "reparse_failed", flaky_reparse)
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))

    first = run_fetch(fetch_client)  # 補解析失敗不讓整次抓信失敗
    assert first["added"] == 1
    assert first["reparsed"] == 0

    run_fetch(fetch_client)  # 同一天再抓：因為上次失敗，會再試
    assert attempts["n"] == 2


def test_status_before_any_fetch(fetch_client: TestClient, inbox: Path) -> None:
    assert get_status(fetch_client) == {
        "running": False, "trigger": None, "started_at": None, "finished_at": None, "failed": False, "result": None,
    }


def test_manager_cannot_read_status(fetch_client: TestClient, inbox: Path) -> None:
    resp = fetch_client.get("/api/imports/fetch/status", headers=as_user(MANAGER_A))
    assert resp.status_code == 403


def test_post_returns_immediately_while_fetch_runs(
    fetch_client: TestClient, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()
    real_run = fetch._run

    def slow_run(*args: object) -> fetch.FetchSummary:
        assert release.wait(timeout=10)
        return real_run(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(fetch, "_run", slow_run)
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))

    resp = post_fetch(fetch_client)
    assert resp.status_code == 202  # 不等抓信完成
    assert resp.json()["running"] is True
    assert resp.json()["trigger"] == "手動"
    assert get_status(fetch_client)["running"] is True
    assert post_fetch(fetch_client).status_code == 409  # 進行中再按

    release.set()
    assert fetch.wait_idle(timeout=10)
    current = get_status(fetch_client)
    assert current["running"] is False
    assert current["finished_at"] is not None
    assert current["result"]["added"] == 1


def test_status_shows_scheduled_run(fetch_client: TestClient, inbox: Path) -> None:
    (inbox / "a.eml").write_bytes(bank_a_eml("<auto-1>"))
    fetch_router.run_scheduled(db.DB_PATH)
    current = get_status(fetch_client)
    assert current["trigger"] == "排程"
    assert current["result"]["added"] == 1


def test_failed_background_fetch_is_reported_and_releases_lock(
    fetch_client: TestClient, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_run = fetch._run

    def broken_run(*args: object) -> fetch.FetchSummary:
        raise OSError("磁碟無法寫入")

    monkeypatch.setattr(fetch, "_run", broken_run)
    assert post_fetch(fetch_client).status_code == 202
    assert fetch.wait_idle(timeout=10)
    current = get_status(fetch_client)
    assert current["failed"] is True
    assert current["result"] is None
    assert "磁碟" not in str(current)  # 錯誤細節不回給前端

    monkeypatch.setattr(fetch, "_run", real_run)  # 鎖已釋放，可以再抓
    assert run_fetch(fetch_client)["total"] == 0
