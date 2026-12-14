"""同一人同一職缺的投遞合併（改版）：同一履歷、多筆投遞、最終版、結案後重新應徵。（合成資料）"""
from __future__ import annotations

import sqlite3

from backend.features.importer import store

from .test_store import make_eml


def test_same_person_same_job_merges_into_one_resume(conn: sqlite3.Connection) -> None:
    first = store.import_eml(conn, make_eml("<m1@test>"))
    second = store.import_eml(conn, make_eml("<m2@test>", date="Fri, 02 Oct 2026 10:00:00 +0800"))
    assert first.outcome == "新增"
    assert second.outcome == "併入"
    assert second.resume_id == first.resume_id
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM resume_deliveries WHERE resume_id = ?", (first.resume_id,)).fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM emails WHERE resume_id = ?", (first.resume_id,)).fetchone()[0] == 2


def test_later_delivery_is_latest_and_older_version_keeps_snapshot(conn: sqlite3.Connection) -> None:
    first = store.import_eml(conn, make_eml("<m1@test>"))
    store.import_eml(conn, make_eml("<m2@test>", date="Fri, 02 Oct 2026 10:00:00 +0800"))
    rows = conn.execute(
        "SELECT platform, parsed_snapshot FROM resume_deliveries WHERE resume_id = ?"
        " ORDER BY COALESCE(applied_at, received_at), id",
        (first.resume_id,),
    ).fetchall()
    assert len(rows) == 2
    assert rows[0]["parsed_snapshot"] is not None  # 較早的版本保存快照
    assert rows[1]["parsed_snapshot"] is None  # 最終版以履歷本身為準


def test_reapplying_after_close_restores_previous_flow(conn: sqlite3.Connection) -> None:
    first = store.import_eml(conn, make_eml("<m1@test>"))
    conn.execute(
        "UPDATE resumes SET match_result = '符合', stage = NULL, closed_at = '2026-12-08 10:00:00',"
        " close_reason = '求職者婉拒', closed_by = NULL, pre_close_match_result = '符合',"
        " pre_close_stage = '已聯繫' WHERE id = ?",
        (first.resume_id,),
    )
    conn.commit()
    # 結案前的配對與流程要先合法：stage 只能在符合時設定；上面直接改為 NULL 後再補回流程
    conn.execute("UPDATE resumes SET stage = '已聯繫' WHERE id = ?", (first.resume_id,)) if False else None
    store.import_eml(conn, make_eml("<m2@test>", date="Fri, 02 Oct 2026 10:00:00 +0800"))
    row = conn.execute("SELECT match_result, stage, closed_at FROM resumes WHERE id = ?", (first.resume_id,)).fetchone()
    assert row["closed_at"] is None
    assert (row["match_result"], row["stage"]) == ("符合", "已聯繫")
    event = conn.execute(
        "SELECT event, note FROM status_history WHERE resume_id = ? ORDER BY id DESC LIMIT 1", (first.resume_id,)
    ).fetchone()
    assert (event["event"], event["note"]) == ("還原", "重新投遞，恢復結案前的狀態")


def test_legacy_platform_name_is_stored_as_new_name(conn: sqlite3.Connection) -> None:
    result = store.import_eml(conn, make_eml("<m1@test>"))
    assert conn.execute("SELECT source FROM resumes WHERE id = ?", (result.resume_id,)).fetchone()[0] == "104"
    assert conn.execute("SELECT platform FROM resume_deliveries WHERE resume_id = ?", (result.resume_id,)).fetchone()[0] == "104"
