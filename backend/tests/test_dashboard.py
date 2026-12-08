"""首頁統計測試：記憶體內 SQLite、依 schema.sql 建表，不碰 data/app.db。

今天固定為 2026-12-07（星期一），上週區間為 2026-11-30 至 2026-12-06。
執行（於專案根目錄）：python3 -m unittest backend.tests.test_dashboard
"""

import sqlite3
import unittest
from datetime import date
from pathlib import Path

from backend.features.dashboard.service import (
    Period,
    StatsError,
    cards,
    funnel,
    report,
    weekly_trend,
)

SCHEMA = (Path(__file__).resolve().parent.parent / "schema.sql").read_text(encoding="utf-8")
TODAY = date(2026, 12, 7)
LAST_WEEK = Period(date(2026, 11, 30), date(2026, 12, 6))


def move(conn, rid, status, when, by):
    """合法的狀態變更，並把歷程時間設成指定時間（觸發器預設用現在時間）。"""
    conn.execute("UPDATE resumes SET status = ?, updated_by = ? WHERE id = ?", (status, by, rid))
    conn.execute(
        "UPDATE status_history SET changed_at = ? WHERE id = (SELECT MAX(id) FROM status_history WHERE resume_id = ?)",
        (when, rid),
    )


def archive(conn, rid, reason, when, by):
    conn.execute(
        "UPDATE resumes SET archived_at = ?, archive_reason = ?, archived_by = ? WHERE id = ?",
        (when, reason, by, rid),
    )
    conn.execute(
        "UPDATE status_history SET changed_at = ? WHERE id = (SELECT MAX(id) FROM status_history WHERE resume_id = ?)",
        (when, rid),
    )


def forward(conn, rid, recipient, result, sent_at, error=None):
    conn.execute(
        """INSERT INTO forwards (batch_id, resume_id, sender_id, recipient_id, subject, body,
              include_attachment, result, error_message, sent_at)
           VALUES ('b', ?, 2, ?, '主旨', '', 1, ?, ?, ?)""",
        (rid, recipient, result, error, sent_at),
    )


def make_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT INTO users (id, name, email, password_hash, role, department_id, is_active) VALUES (?,?,?,?,?,?,?)",
        [
            (1, "管理員", "admin@t.test", "x", "admin", None, 1),
            (2, "招募A", "hra@t.test", "x", "recruiter", None, 1),
            (3, "招募B", "hrb@t.test", "x", "recruiter", None, 1),
            (4, "主管甲", "m1@t.test", "x", "manager", 1, 1),
            (5, "主管乙", "m2@t.test", "x", "manager", 1, 1),
        ],
    )
    conn.executemany(
        "INSERT INTO jobs (id, title, department_id, recruiter_id, hiring_manager_id) VALUES (?,?,?,?,?)",
        [(1, "後端工程師", 1, 2, 4), (2, "設計師", 2, 3, 5)],
    )
    resumes = [
        # id, job, received_at, parse_failed, duplicate_of
        (1, 1, "2026-12-01 10:00:00", 0, None),  # 會走完整流程並封存為已錄取
        (2, 1, "2026-12-02 10:00:00", 0, None),  # 成功轉寄，尚未面試
        (3, 1, "2026-12-03 10:00:00", 0, None),  # 只有失敗紀錄，仍待篩選
        (4, 2, "2026-12-04 10:00:00", 0, 1),  # 重複投遞，不計
        (5, 2, "2026-12-05 10:00:00", 0, None),  # 非應徵信，封存後不計
        (6, None, "2026-12-03 11:00:00", 1, None),  # 未分類＋解析失敗
        (7, 2, "2026-12-06 23:30:00", 0, None),  # 上週最後一封
        (8, 1, "2026-12-07 09:00:00", 0, None),  # 今天新進
        (9, 1, "2026-11-20 09:00:00", 0, None),  # 很久以前，仍待篩選
    ]
    for rid, job, received, failed, dup in resumes:
        conn.execute(
            """INSERT INTO resumes (id, job_id, received_at, name, email, parse_failed, duplicate_of)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (rid, job, received, f"應徵者{rid}", f"c{rid}@t.test", failed, dup),
        )
    # 建立時間對齊收信時間
    conn.execute(
        "UPDATE status_history SET changed_at = (SELECT received_at FROM resumes WHERE id = status_history.resume_id) WHERE event = '建立'"
    )

    # 履歷 1：轉寄成功 → 面試中 → 已錄取 → 封存（已錄取）
    forward(conn, 1, 4, "成功", "2026-12-02 09:00:00")
    move(conn, 1, "已轉寄主管", "2026-12-02 09:00:00", 2)
    move(conn, 1, "面試中", "2026-12-04 10:00:00", 2)
    move(conn, 1, "已錄取", "2026-12-06 14:00:00", 2)
    archive(conn, 1, "已錄取", "2026-12-06 15:00:00", 2)
    # 履歷 2：轉寄成功，尚未面試
    forward(conn, 2, 4, "成功", "2026-12-03 09:00:00")
    move(conn, 2, "已轉寄主管", "2026-12-03 09:00:00", 2)
    # 履歷 3：只有失敗
    forward(conn, 3, 4, "失敗", "2026-12-03 16:00:00", error="模擬：信箱無法送達")
    # 履歷 5：非應徵信，系統自動封存
    archive(conn, 5, "非應徵信", "2026-12-05 08:00:00", 1)

    conn.commit()
    return conn


class DashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = make_db()

    def tearDown(self) -> None:
        self.conn.close()

    # ---- 四張即時卡片 ----
    def test_cards_admin(self):
        c = cards(self.conn, 1, TODAY)
        # 未封存且非重複：2,3,6,7,8,9
        self.assertEqual(c["pending"], 5)  # 3,6,7,8,9
        self.assertEqual(c["today_new"], 1)  # 8
        self.assertEqual(c["parse_failed"], 1)  # 6
        self.assertEqual(c["waiting_result"], 1)  # 2

    def test_cards_recruiter_sees_only_own_jobs(self):
        c = cards(self.conn, 2, TODAY)  # 招募A 負責職缺1
        self.assertEqual(c["pending"], 3)  # 3,8,9
        self.assertEqual(c["today_new"], 1)  # 8
        self.assertEqual(c["parse_failed"], 0)  # 6 是未分類
        self.assertEqual(c["waiting_result"], 1)  # 2

    def test_cards_do_not_change_with_report_period(self):
        # 卡片只看「今天」，與週報區間無關
        self.assertEqual(cards(self.conn, 1, TODAY), cards(self.conn, 1, TODAY))

    # ---- 近四週趨勢 ----
    def test_weekly_trend_admin(self):
        weeks = weekly_trend(self.conn, 1, TODAY)
        self.assertEqual([w["count"] for w in weeks], [1, 0, 5, 1])
        self.assertEqual([w["current"] for w in weeks], [False, False, False, True])
        self.assertEqual(weeks[2]["start"], "2026-11-30")
        self.assertEqual(weeks[2]["end"], "2026-12-06")

    def test_weekly_trend_job_filter_only_for_selected(self):
        weeks = weekly_trend(self.conn, 1, TODAY, job_ids=[2])
        self.assertEqual([w["count"] for w in weeks], [0, 0, 1, 0])  # 只有履歷7；4、5 不計

    def test_weekly_trend_recruiter_scope(self):
        weeks = weekly_trend(self.conn, 2, TODAY)
        self.assertEqual([w["count"] for w in weeks], [1, 0, 3, 1])  # 不含未分類的 6

    # ---- 週報 ----
    def test_report_summary_admin(self):
        r = report(self.conn, 1, LAST_WEEK)
        s = r["summary"]
        self.assertEqual(s["received"], 5)  # 1,2,3,6,7
        self.assertEqual(s["parse_failed"], 1)  # 6
        self.assertEqual(s["forwarded"], 2)  # 1,2；3 只有失敗
        self.assertEqual(s["archived"], 1)  # 1；5 非應徵信不計
        self.assertEqual(r["archive_reasons"], [{"label": "已錄取", "count": 1}])

    def test_report_status_counts_use_current_status(self):
        r = report(self.conn, 1, LAST_WEEK)
        counts = {row["label"]: row["count"] for row in r["status_counts"]}
        self.assertEqual(
            counts,
            {"待篩選": 3, "已轉寄主管": 1, "面試中": 0, "未錄取": 0, "已錄取": 1},
        )

    def test_previous_period_is_same_length_right_before(self):
        r = report(self.conn, 1, LAST_WEEK)
        self.assertEqual(r["previous_period"], {"start": "2026-11-23", "end": "2026-11-29"})
        self.assertEqual(r["previous_summary"]["received"], 0)

    def test_report_recruiter_scope(self):
        r = report(self.conn, 2, LAST_WEEK)
        self.assertEqual(r["summary"]["received"], 3)  # 1,2,3
        self.assertEqual(r["funnel"]["total"]["received"], 3)

    # ---- 漏斗 ----
    def test_funnel_total_and_rates(self):
        f = funnel(self.conn, 1, LAST_WEEK)["total"]
        self.assertEqual((f["received"], f["forwarded"], f["interview"], f["hired"]), (5, 2, 1, 1))
        self.assertAlmostEqual(f["rates"]["forwarded"], 0.4)
        self.assertAlmostEqual(f["rates"]["interview"], 0.5)
        self.assertAlmostEqual(f["rates"]["hired"], 1.0)

    def test_funnel_archived_still_counts(self):
        # 履歷1 已封存，但仍計入面試與入職
        f = funnel(self.conn, 1, LAST_WEEK)["total"]
        self.assertEqual(f["hired"], 1)

    def test_funnel_by_job_and_zero_denominator(self):
        rows = {row["title"]: row for row in funnel(self.conn, 1, LAST_WEEK)["by_job"]}
        self.assertEqual(rows["後端工程師"]["received"], 3)
        self.assertEqual(rows["設計師"]["received"], 1)
        self.assertIsNone(rows["設計師"]["rates"]["interview"])  # 分母為 0 → None（畫面顯示「—」）
        self.assertIsNone(rows["設計師"]["rates"]["hired"])
        self.assertEqual(rows["未分類"]["received"], 1)

    def test_funnel_merged_rate_is_not_average(self):
        # 合併後：轉寄 2 ÷ 收到 5 = 0.4，不是各職缺比率的平均
        self.assertAlmostEqual(funnel(self.conn, 1, LAST_WEEK)["total"]["rates"]["forwarded"], 2 / 5)

    # ---- 錯誤情況 ----
    def test_manager_cannot_view(self):
        with self.assertRaises(StatsError):
            report(self.conn, 4, LAST_WEEK)

    def test_period_validation(self):
        with self.assertRaises(StatsError):
            Period(date(2026, 12, 6), date(2026, 12, 1))  # 迄日早於起日
        with self.assertRaises(StatsError):
            Period(date(2025, 1, 1), date(2026, 12, 31))  # 超過一年


if __name__ == "__main__":
    unittest.main()
