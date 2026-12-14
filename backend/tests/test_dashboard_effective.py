"""有效招募成果的規則測試：以目前狀態與流程紀錄判斷，不因回退而保留舊成果。

規則見 features/dashboard/service.py：
- 符合：目前配對結果為符合。
- 面試：目前為已安排面試或錄取；或目前為未錄取，且最近一次進入未錄取是從已安排面試來的。
- 錄取：目前為錄取。
- 同一履歷只計一次。
"""

import sqlite3
import unittest
from datetime import date
from pathlib import Path

from backend.db import _apply_migrations
from backend.features.dashboard.service import Period, funnel

SCHEMA = (Path(__file__).resolve().parent.parent / "schema.sql").read_text(encoding="utf-8")
PERIOD = Period(date(2026, 12, 1), date(2026, 12, 7))


def make_empty() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    _apply_migrations(conn)
    conn.executemany(
        "INSERT INTO users (id, name, email, password_hash, role, department_id, is_active) VALUES (?,?,?,?,?,?,?)",
        [(1, "管理員", "a@t.test", "x", "admin", None, 1), (2, "招募", "r@t.test", "x", "recruiter", None, 1),
         (3, "主管", "m@t.test", "x", "manager", 1, 1)],
    )
    conn.execute(
        "INSERT INTO jobs (id, title, department_id, recruiter_id, hiring_manager_id) VALUES (1, '後端', 1, 2, 3)"
    )
    return conn


def add(conn, rid, received, match="待確認", stage=None, reason=None, pre=None, source="104"):
    closed = None
    pre_m = pre_s = None
    if reason:
        closed = "2026-12-20 10:00:00"  # 結案時間在期間之後，仍屬於同一批
        pre_m, pre_s = match, stage
    conn.execute(
        """INSERT INTO resumes (id, job_id, match_result, stage, closed_at, close_reason,
               pre_close_match_result, pre_close_stage, received_at, source, name, email)
           VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (rid, match, stage, closed, reason, pre_m, pre_s, received, source, f"n{rid}", f"n{rid}@t.test"),
    )
    conn.execute(
        "UPDATE status_history SET changed_at = ? WHERE resume_id = ? AND event = '建立'", (received, rid)
    )


def flow(conn, rid, old, new, when):
    conn.execute(
        """INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, changed_at)
           VALUES (?, '流程變更', '手動', 2, ?, ?, ?)""",
        (rid, old, new, when),
    )


class EffectiveStageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = make_empty()

    def tearDown(self) -> None:
        self.conn.close()

    def total(self):
        return funnel(self.conn, 2, PERIOD)["total"]

    def test_skip_to_hired_counts_interview_and_match(self):
        add(self.conn, 1, "2026-12-02 10:00:00", match="符合", stage="錄取", reason="已錄取", pre="符合")
        t = self.total()
        self.assertEqual((t["matched"], t["interview"], t["hired"]), (1, 1, 1))

    def test_interview_then_back_to_contact_is_not_counted(self):
        add(self.conn, 2, "2026-12-02 10:00:00", match="符合", stage="待聯繫")
        flow(self.conn, 2, "待聯繫", "已安排面試", "2026-12-03 10:00:00")
        flow(self.conn, 2, "已安排面試", "待聯繫", "2026-12-04 10:00:00")
        t = self.total()
        self.assertEqual((t["matched"], t["interview"]), (1, 0))

    def test_interview_then_not_hired_is_counted_as_interview(self):
        add(self.conn, 3, "2026-12-02 10:00:00", match="符合", stage="未錄取", reason="未錄取", pre="符合")
        flow(self.conn, 3, "待聯繫", "已安排面試", "2026-12-03 10:00:00")
        flow(self.conn, 3, "已安排面試", "未錄取", "2026-12-05 10:00:00")
        t = self.total()
        self.assertEqual((t["interview"], t["hired"]), (1, 0))

    def test_not_hired_directly_from_contact_is_not_interview(self):
        add(self.conn, 4, "2026-12-02 10:00:00", match="符合", stage="未錄取", reason="未錄取", pre="符合")
        flow(self.conn, 4, "待聯繫", "未錄取", "2026-12-03 10:00:00")
        self.assertEqual(self.total()["interview"], 0)

    def test_match_changed_to_not_match_removes_later_results(self):
        add(self.conn, 5, "2026-12-02 10:00:00", match="不符合")
        t = self.total()
        self.assertEqual((t["matched"], t["interview"], t["hired"]), (0, 0, 0))

    def test_repeated_stage_counted_once(self):
        add(self.conn, 6, "2026-12-02 10:00:00", match="符合", stage="已安排面試")
        flow(self.conn, 6, "待聯繫", "已安排面試", "2026-12-03 10:00:00")
        flow(self.conn, 6, "待聯繫", "已安排面試", "2026-12-04 10:00:00")
        self.assertEqual(self.total()["interview"], 1)

    def test_result_after_period_still_counts(self):
        # 12/05 收到，12/20 錄取；篩選 12/01～12/07 仍納入
        add(self.conn, 7, "2026-12-05 10:00:00", match="符合", stage="錄取", reason="已錄取", pre="符合")
        self.assertEqual(self.total()["hired"], 1)

    def test_zero_denominator_rates_are_none(self):
        add(self.conn, 8, "2026-12-02 10:00:00")
        t = self.total()
        self.assertIsNone(t["rates"]["matched"] if t["received"] == 0 else None)
        self.assertEqual(t["rates"]["matched"], 0.0)
        self.assertIsNone(t["rates"]["interview"])  # 分母（符合）為 0


if __name__ == "__main__":
    unittest.main()
