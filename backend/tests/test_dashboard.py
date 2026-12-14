"""首頁統計測試：記憶體內 SQLite，依 schema.sql 建表後套用所有 migration（與正式環境相同），不碰 data/app.db。

假資料對應改版後的規則（見 features/dashboard/service.py）：
- 收到的履歷：origin = 應徵，且結案原因不是「非應徵信」。
- 即時卡片：只計未結案的履歷。
- 符合：配對結果為「符合」；流程以 status_history 的「流程變更」紀錄判斷是否到達面試、錄取。

今天固定為 2026-12-07（星期一），上週區間為 2026-11-30 至 2026-12-06。
執行（於專案根目錄）：.venv/bin/python -m pytest backend/tests/test_dashboard.py
"""

import sqlite3
import unittest
from datetime import date
from pathlib import Path

from backend.db import _apply_migrations
from backend.features.dashboard.service import (
    Period,
    StatsError,
    cards,
    funnel,
    report,
    trend_range,
    weekly_trend,
)
from backend.features.dashboard.pdf import render_report_pdf

SCHEMA = (Path(__file__).resolve().parent.parent / "schema.sql").read_text(encoding="utf-8")
TODAY = date(2026, 12, 7)
LAST_WEEK = Period(date(2026, 11, 30), date(2026, 12, 6))


def flow(conn, rid, old, new, when, by):
    """流程階段變更紀錄（服務用來計算面試與錄取）。"""
    conn.execute(
        """INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, changed_at)
           VALUES (?, '流程變更', '手動', ?, ?, ?, ?)""",
        (rid, by, old, new, when),
    )


def make_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    _apply_migrations(conn)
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
    # id, job, origin, referred_from, match, stage, closed_at, close_reason, pre_match, pre_stage, parse_failed, received_at
    resumes = [
        (1, 1, "應徵", None, "符合", "錄取", "2026-12-06 15:00:00", "已錄取", "符合", "錄取", 0, "2026-12-01 10:00:00"),
        (2, 1, "應徵", None, "符合", "待聯繫", None, None, None, None, 0, "2026-12-02 10:00:00"),
        (3, 1, "應徵", None, "待確認", None, None, None, None, None, 0, "2026-12-03 10:00:00"),
        (4, 1, "轉介", 1, "待確認", None, None, None, None, None, 0, "2026-12-04 10:00:00"),  # 由履歷 1 轉介新增，不計收件
        (5, 2, "應徵", None, "待確認", None, "2026-12-05 08:00:00", "非應徵信", "待確認", None, 0, "2026-12-05 10:00:00"),
        (6, None, "應徵", None, "待確認", None, None, None, None, None, 1, "2026-12-03 11:00:00"),  # 未分類＋解析失敗
        (7, 2, "應徵", None, "待確認", None, None, None, None, None, 0, "2026-12-06 23:30:00"),  # 上週最後一封
        (8, 1, "應徵", None, "待確認", None, None, None, None, None, 0, "2026-12-07 09:00:00"),  # 今天新進
        (9, 1, "應徵", None, "待確認", None, None, None, None, None, 0, "2026-11-20 09:00:00"),  # 很久以前，仍待確認
    ]
    for row in resumes:
        rid, job, origin, referred, match, stage, closed_at, reason, pre_m, pre_s, failed, received = row
        conn.execute(
            """INSERT INTO resumes (id, job_id, origin, referred_from_id, match_result, stage, closed_at, close_reason,
                   pre_close_match_result, pre_close_stage, parse_failed, received_at, name, email)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid, job, origin, referred, match, stage, closed_at, reason, pre_m, pre_s, failed, received,
             f"應徵者{rid}", f"c{rid}@t.test"),
        )
    # 建立時間對齊收信時間（觸發器預設為寫入當下）
    conn.execute(
        "UPDATE status_history SET changed_at = (SELECT received_at FROM resumes WHERE id = status_history.resume_id) WHERE event = '建立'"
    )
    # 履歷 1：面試 → 錄取（12-04 面試、12-06 錄取）
    flow(conn, 1, "待聯繫", "已安排面試", "2026-12-04 10:00:00", 2)
    flow(conn, 1, "已安排面試", "錄取", "2026-12-06 14:00:00", 2)
    # 履歷 2：待聯繫，尚未面試
    flow(conn, 2, None, "待聯繫", "2026-12-02 11:00:00", 2)
    conn.commit()
    return conn


class DashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = make_db()

    def tearDown(self) -> None:
        self.conn.close()

    # ---- 四張即時卡片（只計未結案；不受週報區間影響）----
    def test_cards_admin(self):
        c = cards(self.conn, 1, TODAY)
        # 未結案：2,3,4,6,7,8,9
        self.assertEqual(c["today_new"], 1)  # 8
        self.assertEqual(c["matched_contact"], 1)  # 2（符合且待聯繫）
        self.assertEqual(c["pending_referral"], 0)  # 測試資料沒有轉介
        self.assertEqual(c["parse_failed"], 1)  # 6

    def test_cards_recruiter_sees_only_own_jobs(self):
        c = cards(self.conn, 2, TODAY)  # 招募A 負責職缺1
        self.assertEqual(c["today_new"], 1)  # 8
        self.assertEqual(c["matched_contact"], 1)  # 2
        self.assertEqual(c["parse_failed"], 0)  # 6 是未分類

    def test_cards_do_not_change_with_report_period(self):
        a = cards(self.conn, 1, TODAY)
        b = cards(self.conn, 1, date(2026, 11, 1))
        self.assertEqual(a["matched_contact"], b["matched_contact"])

    # ---- 近四週趨勢（應徵且非非應徵信；不含轉介）----
    def test_weekly_trend_admin(self):
        weeks = weekly_trend(self.conn, 1, TODAY)
        self.assertEqual([w["count"] for w in weeks], [1, 0, 5, 1])
        self.assertEqual([w["current"] for w in weeks], [False, False, False, True])
        self.assertEqual(weeks[2]["start"], "2026-11-30")
        self.assertEqual(weeks[2]["end"], "2026-12-06")

    def test_weekly_trend_job_filter_only_for_selected(self):
        weeks = weekly_trend(self.conn, 1, TODAY, job_ids=[2])
        self.assertEqual([w["count"] for w in weeks], [0, 0, 1, 0])  # 只有履歷7；5 為非應徵信不計

    def test_weekly_trend_recruiter_scope(self):
        weeks = weekly_trend(self.conn, 2, TODAY)
        self.assertEqual([w["count"] for w in weeks], [1, 0, 3, 1])  # 不含未分類的 6

    # ---- 週報 ----
    def test_trend_range_future_buckets_are_empty_not_zero(self):
        """趨勢：尚未到達的期間為 None（留空），已到達的期間才計數。"""
        rows = trend_range(self.conn, 1, TODAY, date(2026, 11, 23), date(2026, 12, 20), "week")
        self.assertEqual([r["start"] for r in rows], ["2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14"])
        self.assertIsNotNone(rows[0]["count"])
        self.assertIsNone(rows[3]["count"])  # 12/14 之後還沒到，今天是 12/07 所在週
        self.assertTrue(rows[2]["current"])

    def test_pdf_renders_with_and_without_compare(self):
        """PDF 與畫面同一份 report()；對比關閉與開啟都要能產出。"""
        off = report(self.conn, 1, LAST_WEEK)
        pdf = render_report_pdf(off, exporter="測試", job_label="全部職缺", per_job=False)
        self.assertTrue(pdf.startswith(b"%PDF"))
        on = report(self.conn, 1, LAST_WEEK, compare_mode="lastYear")
        pdf = render_report_pdf(on, exporter="測試", job_label="全部職缺", per_job=True)
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_report_summary_admin(self):
        r = report(self.conn, 1, LAST_WEEK)
        s = r["summary"]
        self.assertEqual(s["received"], 5)  # 1,2,3,6,7
        self.assertEqual(s["parse_failed"], 1)  # 6
        self.assertEqual(s["matched"], 2)  # 1,2
        self.assertEqual(s["closed"], 1)  # 1；5 是非應徵信，不計
        reasons = {row["key"]: row for row in r["close_reasons"]}
        self.assertEqual(len(r["close_reasons"]), 8)  # 固定八項，沒有資料的為 0
        self.assertEqual(reasons["已錄取"]["count"], 1)
        self.assertEqual(reasons["已錄取"]["label"], "錄取")
        self.assertEqual(r["close_reasons"][0]["key"], "已錄取")  # 依筆數由高到低

    def test_report_status_counts_use_current_status(self):
        r = report(self.conn, 1, LAST_WEEK)
        counts = {row["label"]: row["count"] for row in r["status_counts"]}
        self.assertEqual(
            counts,
            {"待確認": 3, "不符合": 0, "待聯繫": 1, "已聯繫": 0, "已安排面試": 0, "錄取": 1, "未錄取": 0},
        )

    def test_previous_period_custom_is_same_length(self):
        r = report(self.conn, 1, LAST_WEEK, compare_mode="custom", compare_start=date(2026, 11, 23))
        self.assertEqual(r["previous_period"], {"start": "2026-11-23", "end": "2026-11-29"})
        self.assertEqual(r["previous_summary"]["received"], 0)

    def test_compare_off_has_no_previous(self):
        r = report(self.conn, 1, LAST_WEEK)
        self.assertIsNone(r["previous_period"])
        self.assertIsNone(r["previous_summary"])
        self.assertIsNone(r["previous_funnel"])

    def test_compare_last_year_shifts_twelve_months(self):
        r = report(self.conn, 1, LAST_WEEK, compare_mode="lastYear")
        self.assertEqual(r["previous_period"], {"start": "2025-11-30", "end": "2025-12-06"})

    def test_source_breakdown_totals_match_funnel(self):
        r = report(self.conn, 1, LAST_WEEK)
        src = r["sources"]
        self.assertEqual(src["total"]["received"], r["funnel"]["total"]["received"])
        self.assertEqual(sum(row["received"] for row in src["by_source"]), 5)

    def test_report_recruiter_scope(self):
        r = report(self.conn, 2, LAST_WEEK)
        self.assertEqual(r["summary"]["received"], 3)  # 1,2,3
        self.assertEqual(r["funnel"]["total"]["received"], 3)

    # ---- 漏斗 ----
    def test_funnel_total_and_rates(self):
        f = funnel(self.conn, 1, LAST_WEEK)["total"]
        self.assertEqual((f["received"], f["matched"], f["interview"], f["hired"]), (5, 2, 1, 1))
        self.assertAlmostEqual(f["rates"]["matched"], 0.4)
        self.assertAlmostEqual(f["rates"]["interview"], 0.5)
        self.assertAlmostEqual(f["rates"]["hired"], 1.0)

    def test_funnel_closed_still_counts(self):
        # 履歷1 已結案，但仍計入面試與錄取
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
        # 合併後：符合 2 ÷ 收到 5 = 0.4，不是各職缺比率的平均
        self.assertAlmostEqual(funnel(self.conn, 1, LAST_WEEK)["total"]["rates"]["matched"], 2 / 5)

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
