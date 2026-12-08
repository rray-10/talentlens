"""轉寄服務測試：使用記憶體內的 SQLite，依 schema.sql 建表，不碰 data/app.db。

執行（於專案根目錄）：python3 -m unittest backend.tests.test_forwarding
"""

import sqlite3
import unittest
from pathlib import Path

from backend.features.forwarding.mailer import SimulatedMailer
from backend.features.forwarding.service import (
    ForwardError,
    forward_resume,
    retry_recipient,
)

SCHEMA = (Path(__file__).resolve().parent.parent / "schema.sql").read_text(encoding="utf-8")
PW = "x"


def make_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT INTO users (id, name, email, password_hash, role, department_id, is_active) VALUES (?,?,?,?,?,?,?)",
        [
            (1, "管理員", "admin@t.test", PW, "admin", None, 1),
            (2, "招募A", "hra@t.test", PW, "recruiter", None, 1),
            (3, "招募B", "hrb@t.test", PW, "recruiter", None, 1),
            (4, "主管甲", "m1@t.test", PW, "manager", 1, 1),
            (5, "主管乙", "m2@t.test", PW, "manager", 1, 1),
            (6, "離職主管", "m3@t.test", PW, "manager", 1, 0),
        ],
    )
    conn.executemany(
        "INSERT INTO jobs (id, title, department_id, recruiter_id, hiring_manager_id) VALUES (?,?,?,?,?)",
        [(1, "後端工程師", 1, 2, 4), (2, "設計師", 2, 3, 5)],
    )
    conn.execute(
        "INSERT INTO resumes (id, job_id, received_at, name, email) VALUES (10, 1, '2026-12-01 10:00:00', '應徵者', 'c@t.test')"
    )
    conn.execute(
        "INSERT INTO resumes (id, job_id, received_at, name, email) VALUES (11, 2, '2026-12-01 11:00:00', '設計應徵者', 'd@t.test')"
    )
    conn.execute(
        "INSERT INTO resumes (id, job_id, received_at, name, email) VALUES (12, NULL, '2026-12-01 12:00:00', '未分類', 'u@t.test')"
    )
    conn.commit()
    return conn


class ForwardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = make_db()

    def tearDown(self) -> None:
        self.conn.close()

    def status_of(self, resume_id: int) -> str:
        return self.conn.execute("SELECT status FROM resumes WHERE id = ?", (resume_id,)).fetchone()[0]

    def test_recruiter_forwards_to_two_managers_and_status_changes(self):
        mailer = SimulatedMailer()
        out = forward_resume(
            self.conn, resume_id=10, sender_id=2, recipient_ids=[4, 5],
            subject="[履歷推薦] 後端工程師－應徵者", body="您好", include_attachment=True, mailer=mailer,
        )
        self.assertEqual(len(out.results), 2)
        self.assertTrue(all(r.ok for r in out.results))
        self.assertTrue(out.status_changed)
        self.assertEqual(self.status_of(10), "已轉寄主管")
        self.assertEqual(len(mailer.sent), 2)
        rows = self.conn.execute("SELECT result, batch_id FROM forwards WHERE resume_id = 10").fetchall()
        self.assertEqual([r["result"] for r in rows], ["成功", "成功"])
        self.assertEqual(len({r["batch_id"] for r in rows}), 1)  # 同一次送出共用 batch_id

    def test_partial_failure_keeps_success_and_records_error(self):
        mailer = SimulatedMailer(fail_for=["m2@t.test"])
        out = forward_resume(
            self.conn, resume_id=10, sender_id=1, recipient_ids=[4, 5],
            subject="主旨", body="", include_attachment=False, mailer=mailer,
        )
        by_id = {r.recipient_id: r for r in out.results}
        self.assertTrue(by_id[4].ok)
        self.assertFalse(by_id[5].ok)
        self.assertEqual(by_id[5].error, "模擬：信箱無法送達")
        self.assertEqual(self.status_of(10), "已轉寄主管")  # 有一位成功就改狀態
        failed = self.conn.execute(
            "SELECT error_message FROM forwards WHERE recipient_id = 5"
        ).fetchone()
        self.assertEqual(failed[0], "模擬：信箱無法送達")

    def test_all_failed_keeps_status(self):
        mailer = SimulatedMailer(fail_for=["m1@t.test"])
        out = forward_resume(
            self.conn, resume_id=10, sender_id=2, recipient_ids=[4],
            subject="主旨", body="", include_attachment=False, mailer=mailer,
        )
        self.assertFalse(out.status_changed)
        self.assertEqual(self.status_of(10), "待篩選")

    def test_retry_creates_new_row_and_marks_forwarded(self):
        failing = SimulatedMailer(fail_for=["m1@t.test"])
        forward_resume(
            self.conn, resume_id=10, sender_id=2, recipient_ids=[4],
            subject="主旨", body="內文", include_attachment=False, mailer=failing,
        )
        ok_mailer = SimulatedMailer()
        result = retry_recipient(
            self.conn, resume_id=10, sender_id=2, recipient_id=4, mailer=ok_mailer,
        )
        self.assertTrue(result.ok)
        self.assertEqual(self.status_of(10), "已轉寄主管")
        results = [r[0] for r in self.conn.execute(
            "SELECT result FROM forwards WHERE recipient_id = 4 ORDER BY id"
        ).fetchall()]
        self.assertEqual(results, ["失敗", "成功"])  # 舊紀錄保留，不覆蓋

    def test_retry_without_failure_is_rejected(self):
        with self.assertRaises(ForwardError):
            retry_recipient(self.conn, resume_id=10, sender_id=2, recipient_id=4, mailer=SimulatedMailer())

    def test_recruiter_cannot_forward_other_jobs_resume(self):
        with self.assertRaises(ForwardError):
            forward_resume(
                self.conn, resume_id=11, sender_id=2, recipient_ids=[4],
                subject="主旨", body="", include_attachment=False, mailer=SimulatedMailer(),
            )

    def test_recruiter_cannot_forward_unclassified(self):
        with self.assertRaises(ForwardError):
            forward_resume(
                self.conn, resume_id=12, sender_id=2, recipient_ids=[4],
                subject="主旨", body="", include_attachment=False, mailer=SimulatedMailer(),
            )

    def test_admin_can_forward_unclassified(self):
        out = forward_resume(
            self.conn, resume_id=12, sender_id=1, recipient_ids=[4],
            subject="主旨", body="", include_attachment=False, mailer=SimulatedMailer(),
        )
        self.assertTrue(out.results[0].ok)

    def test_manager_cannot_forward(self):
        with self.assertRaises(ForwardError):
            forward_resume(
                self.conn, resume_id=10, sender_id=4, recipient_ids=[5],
                subject="主旨", body="", include_attachment=False, mailer=SimulatedMailer(),
            )

    def test_archived_resume_cannot_be_forwarded(self):
        self.conn.execute(
            "UPDATE resumes SET archived_at='2026-12-02 09:00:00', archive_reason='其他', archived_by=1 WHERE id=10"
        )
        with self.assertRaises(ForwardError):
            forward_resume(
                self.conn, resume_id=10, sender_id=2, recipient_ids=[4],
                subject="主旨", body="", include_attachment=False, mailer=SimulatedMailer(),
            )

    def test_recipient_must_be_active_manager(self):
        for bad in ([2], [6], [999]):  # 招募專員、停用主管、不存在
            with self.subTest(recipient=bad):
                with self.assertRaises(ForwardError):
                    forward_resume(
                        self.conn, resume_id=10, sender_id=2, recipient_ids=bad,
                        subject="主旨", body="", include_attachment=False, mailer=SimulatedMailer(),
                    )
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM forwards").fetchone()[0], 0)

    def test_empty_recipients_and_blank_subject_rejected(self):
        with self.assertRaises(ForwardError):
            forward_resume(
                self.conn, resume_id=10, sender_id=2, recipient_ids=[],
                subject="主旨", body="", include_attachment=False, mailer=SimulatedMailer(),
            )
        with self.assertRaises(ForwardError):
            forward_resume(
                self.conn, resume_id=10, sender_id=2, recipient_ids=[4],
                subject="   ", body="", include_attachment=False, mailer=SimulatedMailer(),
            )

    def test_status_not_changed_when_not_waiting(self):
        # 資料庫只允許 待篩選→已轉寄主管→面試中，照合法路徑設定
        self.conn.execute("UPDATE resumes SET status='已轉寄主管' WHERE id=10")
        self.conn.execute("UPDATE resumes SET status='面試中' WHERE id=10")
        out = forward_resume(
            self.conn, resume_id=10, sender_id=2, recipient_ids=[4],
            subject="主旨", body="", include_attachment=False, mailer=SimulatedMailer(),
        )
        self.assertTrue(out.results[0].ok)
        self.assertFalse(out.status_changed)
        self.assertEqual(self.status_of(10), "面試中")


if __name__ == "__main__":
    unittest.main()
