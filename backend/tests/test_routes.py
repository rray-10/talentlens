"""HTTP 路由測試：使用與統計測試相同的假資料，複製成暫存檔，每個測試各自一份。

執行（於專案根目錄）：python3 -m unittest backend.tests.test_routes
"""

import shutil
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from backend.features.common.session import current_user_id
from backend.features.dashboard.router import get_today
from backend.features.forwarding.mailer import SimulatedMailer, get_mailer
from backend.app import create_app
from backend.features.dashboard.router import router as dashboard_router
from backend.features.forwarding.router import router as forwarding_router
from backend.tests.test_dashboard import make_db


class RouteTests(unittest.TestCase):
    def setUp(self) -> None:
        src = make_db()
        self.tmp = tempfile.mkdtemp()
        self.path = str(Path(self.tmp) / "routes.db")
        dst = sqlite3.connect(self.path)
        src.backup(dst)
        dst.close()
        src.close()

        self.mailer = SimulatedMailer()
        # 路由各自依 self.app.state.db_path 開連線（見 dashboard/forwarding router），測試改指向暫存檔
        # 每個測試各自建立應用程式，指向暫存檔；不 import backend.main（那會在載入時初始化正式資料庫）
        self.app = create_app(db_path=Path(self.path), cookie_secure=False)
        # 與 backend/main.py 相同的路由註冊（main.py 的註冊會在載入時初始化正式資料庫，所以測試不 import 它）
        self.app.include_router(dashboard_router, prefix="/api")
        self.app.include_router(forwarding_router, prefix="/api")
        self.app.dependency_overrides[get_mailer] = lambda: self.mailer
        self.app.dependency_overrides[get_today] = lambda: date(2026, 12, 7)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def as_user(self, user_id: int) -> None:
        self.app.dependency_overrides[current_user_id] = lambda: user_id

    def forward_body(self, recipients, subject="主旨", include_attachment=False) -> dict:
        return {
            "recipient_ids": recipients,
            "subject": subject,
            "body": "",
            "include_attachment": include_attachment,
        }

    # ---- 登入 ----
    def test_unauthenticated_is_401(self):
        self.app.dependency_overrides.pop(current_user_id, None)
        self.assertEqual(self.client.get("/api/dashboard/cards").status_code, 401)
        self.assertEqual(self.client.post("/api/resumes/3/forwards", json=self.forward_body([4])).status_code, 401)

    # ---- 首頁統計 ----
    def test_cards_admin(self):
        self.as_user(1)
        res = self.client.get("/api/dashboard/cards")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["matched_contact"], 1)  # 符合且待聯繫

    def test_trend_recruiter(self):
        self.as_user(2)
        res = self.client.get("/api/dashboard/trend")
        self.assertEqual([w["count"] for w in res.json()], [1, 0, 3, 1])

    def test_trend_with_job_filter(self):
        self.as_user(1)
        res = self.client.get("/api/dashboard/trend", params={"job_ids": [2]})
        self.assertEqual([w["count"] for w in res.json()], [0, 0, 1, 0])

    def test_report_manager_is_403(self):
        self.as_user(4)
        res = self.client.get("/api/dashboard/report", params={"start": "2026-11-30", "end": "2026-12-06"})
        self.assertEqual(res.status_code, 403)

    def test_report_invalid_range_is_422(self):
        self.as_user(1)
        res = self.client.get("/api/dashboard/report", params={"start": "2026-12-06", "end": "2026-12-01"})
        self.assertEqual(res.status_code, 422)

    def test_report_ok(self):
        self.as_user(1)
        res = self.client.get("/api/dashboard/report", params={"start": "2026-11-30", "end": "2026-12-06"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["summary"]["received"], 5)
        self.assertEqual(res.json()["funnel"]["total"]["hired"], 1)

    def test_report_pdf_ok(self):
        self.as_user(1)
        res = self.client.get("/api/dashboard/report.pdf", params={"start": "2026-11-30", "end": "2026-12-06"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers["content-type"], "application/pdf")
        self.assertTrue(res.content.startswith(b"%PDF"))
        self.assertIn("filename*=UTF-8''", res.headers["content-disposition"])

    def test_report_pdf_manager_is_403(self):
        self.as_user(4)
        res = self.client.get("/api/dashboard/report.pdf", params={"start": "2026-11-30", "end": "2026-12-06"})
        self.assertEqual(res.status_code, 403)

    def test_jobs_recruiter_sees_own_only(self):
        self.as_user(2)
        self.assertEqual(self.client.get("/api/dashboard/jobs").json(), [{"id": 1, "title": "後端工程師"}])

    # ---- 轉寄 ----
    def test_forward_success_changes_status(self):
        self.as_user(2)
        res = self.client.post("/api/resumes/3/forwards", json=self.forward_body([4]))
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["results"][0]["ok"])
        self.assertTrue(body["status_changed"])
        self.assertEqual(len(self.mailer.sent), 1)

    def test_forward_archived_is_409(self):
        self.as_user(2)
        res = self.client.post("/api/resumes/1/forwards", json=self.forward_body([4]))
        self.assertEqual(res.status_code, 409)

    def test_forward_other_recruiter_is_403(self):
        self.as_user(3)  # 招募B 不負責職缺1
        res = self.client.post("/api/resumes/3/forwards", json=self.forward_body([4]))
        self.assertEqual(res.status_code, 403)

    def test_forward_non_manager_recipient_is_422(self):
        self.as_user(2)
        res = self.client.post("/api/resumes/3/forwards", json=self.forward_body([2]))
        self.assertEqual(res.status_code, 422)

    def test_forward_empty_subject_is_400(self):
        self.as_user(2)
        res = self.client.post("/api/resumes/3/forwards", json=self.forward_body([4], subject=""))
        self.assertEqual(res.status_code, 400)

    def test_forward_missing_resume_is_404(self):
        self.as_user(1)
        res = self.client.post("/api/resumes/999/forwards", json=self.forward_body([4]))
        self.assertEqual(res.status_code, 404)

    def test_retry_failed_recipient(self):
        self.as_user(2)
        res = self.client.post("/api/resumes/3/forwards/4/retry")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["ok"])

    def test_retry_without_failure_is_404(self):
        self.as_user(2)
        res = self.client.post("/api/resumes/2/forwards/4/retry")
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
