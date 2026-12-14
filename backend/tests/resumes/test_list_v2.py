"""改版後的履歷列表與首頁卡片：預設只列未結案、近三個月；結案、配對結果、流程階段的篩選。（合成資料）"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .conftest import ADMIN, JOB_A, RECRUITER_A, as_user

TAIPEI = timezone(timedelta(hours=8))


def _days_ago(days: int) -> str:
    return (datetime.now(TAIPEI) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def test_default_list_hides_closed_and_old_resumes(client, add_resume, conn):
    open_recent = add_resume(received_at=_days_ago(5), match_result="待確認")
    closed_recent = add_resume(
        received_at=_days_ago(6), match_result="不符合", closed_at=_days_ago(1),
        close_reason="不符資格", closed_by=ADMIN, pre_close_match_result="不符合",
    )
    add_resume(received_at=_days_ago(200), match_result="待確認")  # 超過三個月
    conn.commit()

    body = client.get("/api/resumes", headers=as_user(ADMIN)).json()
    assert [i["id"] for i in body["items"]] == [open_recent]

    # 指定收信日期範圍時，以範圍為準（不套用三個月的預設）；包含已結案
    everything = client.get("/api/resumes?closed=all&received_from=2000-01-01", headers=as_user(ADMIN)).json()
    assert everything["total"] == 3


def test_closed_endpoint_lists_only_closed(client, add_resume, conn):
    add_resume(received_at=_days_ago(5), match_result="待確認")
    closed_id = add_resume(
        received_at=_days_ago(6), match_result="不符合", closed_at=_days_ago(1),
        close_reason="非應徵信", closed_by=ADMIN, pre_close_match_result="不符合",
    )
    conn.commit()
    body = client.get("/api/resumes/archived", headers=as_user(ADMIN)).json()
    assert [i["id"] for i in body["items"]] == [closed_id]
    assert body["items"][0]["close_reason"] == "非應徵信"


def test_match_and_stage_filters(client, add_resume, conn):
    waiting = add_resume(received_at=_days_ago(3), match_result="符合", stage="待聯繫")
    add_resume(received_at=_days_ago(3), match_result="待確認")
    conn.commit()
    body = client.get("/api/resumes?match_result=符合&stage=待聯繫", headers=as_user(ADMIN)).json()
    assert [i["id"] for i in body["items"]] == [waiting]


def test_recruiter_sees_only_own_job(client, add_resume, conn):
    own = add_resume(received_at=_days_ago(2), job_id=JOB_A)
    conn.commit()
    body = client.get("/api/resumes", headers=as_user(RECRUITER_A)).json()
    assert [i["id"] for i in body["items"]] == [own]


def test_dashboard_cards_count_only_open_resumes(conn, add_resume):
    # 與 main.py 相同的路由註冊（首頁卡片的路由由 main.py 加入）
    from fastapi.testclient import TestClient

    from backend import db
    from backend.app import create_app
    from backend.features.dashboard.router import router as dashboard_router

    app = create_app(db_path=db.DB_PATH, cookie_secure=False)
    app.include_router(dashboard_router, prefix="/api")
    client = TestClient(app)

    add_resume(received_at=_days_ago(1), match_result="待確認")
    add_resume(received_at=_days_ago(1), match_result="待確認", closed_at=_days_ago(0),
               close_reason="其他", closed_by=ADMIN, pre_close_match_result="待確認")
    add_resume(received_at=_days_ago(1), match_result="符合", stage="待聯繫")
    conn.commit()
    cards = client.get("/api/dashboard/cards", headers=as_user(ADMIN)).json()
    assert cards["matched_contact"] == 1  # 只有未結案的符合且待聯繫
    assert cards["today_new"] == 0  # 三筆都是昨天收到
