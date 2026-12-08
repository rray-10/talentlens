# P03 履歷列表 API（US-05、US-06）
from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from .conftest import (
    ADMIN,
    JOB_A,
    JOB_B,
    MANAGER_A,
    MANAGER_B,
    RECRUITER_A,
    RECRUITER_B,
    ResumeFactory,
    as_user,
)


def ids(client: TestClient, user: int = ADMIN, **params: object) -> list[int]:
    res = client.get("/api/resumes", params=params, headers=as_user(user))
    assert res.status_code == 200, res.text
    return [item["id"] for item in res.json()["items"]]


# ---------- 登入與資料範圍 ----------


def test_requires_login(client: TestClient) -> None:
    res = client.get("/api/resumes")
    assert res.status_code == 401
    assert res.json() == {"code": "UNAUTHORIZED", "message": "請先登入"}


def test_inactive_user_is_rejected(client: TestClient, conn: sqlite3.Connection) -> None:
    # 用一位沒有負責任何職缺的新主管測試（停用負責職缺的主管會被資料庫擋下，這是正確行為）
    conn.execute(
        "INSERT INTO users (id, name, email, password_hash, role, department_id) "
        "VALUES (9, '停用測試', 'inactive@t.test', 'x', 'manager', (SELECT id FROM departments WHERE name = '研發部'))"
    )
    conn.commit()
    headers = as_user(9)  # 先登入，停用時 Session 會被撤銷
    assert client.get("/api/resumes", headers=headers).status_code == 200
    conn.execute("UPDATE users SET is_active = 0 WHERE id = 9")
    conn.commit()
    assert client.get("/api/resumes", headers=headers).status_code == 401


def test_admin_sees_all_including_unclassified(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(job_id=JOB_A)
    b = add_resume(job_id=JOB_B)
    u = add_resume(job_id=None)
    assert sorted(ids(client, ADMIN)) == sorted([a, b, u])


def test_recruiter_sees_only_own_jobs(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(job_id=JOB_A)
    b = add_resume(job_id=JOB_B)
    add_resume(job_id=None)
    assert ids(client, RECRUITER_A) == [a]
    assert ids(client, RECRUITER_B) == [b]


def test_changing_job_owner_takes_effect_immediately(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    a = add_resume(job_id=JOB_A)
    conn.execute("UPDATE jobs SET recruiter_id = ? WHERE id = ?", (RECRUITER_B, JOB_A))
    conn.commit()
    assert ids(client, RECRUITER_A) == []
    assert a in ids(client, RECRUITER_B)


def test_manager_sees_only_successful_forwards_to_self(
    client: TestClient, add_resume: ResumeFactory, forward
) -> None:
    mine = add_resume()
    failed = add_resume()
    others = add_resume()
    add_resume()
    forward(mine, MANAGER_A)
    forward(mine, MANAGER_A)  # 重複轉寄不重複出現
    forward(failed, MANAGER_A, "失敗")
    forward(others, MANAGER_B)
    assert ids(client, MANAGER_A) == [mine]
    assert ids(client, MANAGER_B) == [others]


def test_archived_resumes_are_hidden(client: TestClient, add_resume: ResumeFactory) -> None:
    visible = add_resume()
    add_resume(archived_at="2026-12-02 10:00:00", archive_reason="其他", archived_by=ADMIN)
    assert ids(client) == [visible]


# ---------- 欄位內容 ----------


def test_item_fields(client: TestClient, add_resume: ResumeFactory) -> None:
    dup_of = add_resume(received_at="2026-11-30 08:00:00")
    rid = add_resume(
        received_at="2026-12-03 09:12:00",
        name="陳怡君",
        school="國立臺灣科技大學",
        major="資訊工程系",
        degree="學士",
        experience_range="3~4年",
        experience_min_years=3,
        duplicate_of=dup_of,
        needs_manual_fill=1,
    )
    body = client.get("/api/resumes", headers=as_user(ADMIN)).json()
    assert body["total"] == 2 and body["page"] == 1 and body["page_size"] == 20
    item = next(i for i in body["items"] if i["id"] == rid)
    assert item == {
        "id": rid,
        "received_at": "2026-12-03T09:12:00+08:00",
        "name": "陳怡君",
        "job_id": JOB_A,
        "job_title": "Java 後端工程師",
        "source": "A 人力銀行",
        "school": "國立臺灣科技大學",
        "major": "資訊工程系",
        "degree": "學士",
        "experience_range": "3~4年",
        "status": "待篩選",
        "recruiter": "林佳慧",
        "parse_failed": False,
        "needs_manual_fill": True,
        "duplicate_of": dup_of,
        "is_read": False,
    }


def test_unclassified_has_no_recruiter(client: TestClient, add_resume: ResumeFactory) -> None:
    add_resume(job_id=None)
    item = client.get("/api/resumes", headers=as_user(ADMIN)).json()["items"][0]
    assert item["job_id"] is None
    assert item["job_title"] == "待指派"
    assert item["recruiter"] is None


# ---------- 分頁與排序 ----------


def test_pagination_20_per_page(client: TestClient, add_resume: ResumeFactory) -> None:
    for i in range(45):
        add_resume(received_at=f"2026-11-{1 + i // 24:02d} {i % 24:02d}:00:00")
    first = client.get("/api/resumes", headers=as_user(ADMIN)).json()
    third = client.get("/api/resumes", params={"page": 3}, headers=as_user(ADMIN)).json()
    assert (first["total"], len(first["items"])) == (45, 20)
    assert (third["page"], len(third["items"])) == (3, 5)


def test_page_out_of_range_moves_to_last_page(client: TestClient, add_resume: ResumeFactory) -> None:
    for _ in range(25):
        add_resume()
    body = client.get("/api/resumes", params={"page": 99}, headers=as_user(ADMIN)).json()
    assert body["page"] == 2 and len(body["items"]) == 5


def test_empty_result_is_page_1(client: TestClient) -> None:
    body = client.get("/api/resumes", params={"page": 5}, headers=as_user(ADMIN)).json()
    assert body == {"items": [], "total": 0, "page": 1, "page_size": 20}


def test_default_sort_newest_first(client: TestClient, add_resume: ResumeFactory) -> None:
    old = add_resume(received_at="2026-11-01 08:00:00")
    new = add_resume(received_at="2026-12-01 08:00:00")
    mid = add_resume(received_at="2026-11-15 08:00:00")
    assert ids(client) == [new, mid, old]
    assert ids(client, order="asc") == [old, mid, new]


def test_sort_puts_unparsed_last(client: TestClient, add_resume: ResumeFactory) -> None:
    unparsed = add_resume(experience_min_years=None)
    five = add_resume(experience_min_years=5)
    one = add_resume(experience_min_years=1)
    assert ids(client, sort="experience", order="desc") == [five, one, unparsed]
    assert ids(client, sort="experience", order="asc") == [one, five, unparsed]


def test_sort_status_follows_flow_order(client: TestClient, add_resume: ResumeFactory) -> None:
    hired = add_resume(status="已錄取")
    new = add_resume(status="待篩選")
    interview = add_resume(status="面試中")
    assert ids(client, sort="status", order="asc") == [new, interview, hired]


# ---------- 搜尋 ----------


def test_keyword_matches_name_email_skill_school(client: TestClient, add_resume: ResumeFactory) -> None:
    by_name = add_resume(name="張志豪")
    by_email = add_resume(email="chihhao.dev@example.com")
    by_skill = add_resume(skills=("Spring Boot", "MySQL"))
    by_school = add_resume(school="國立中央大學")
    add_resume(name="無關")
    assert ids(client, q="志豪") == [by_name]
    assert ids(client, q="CHIHHAO") == [by_email]  # 不分大小寫
    assert ids(client, q="spring") == [by_skill]
    assert ids(client, q="中央") == [by_school]


def test_keyword_is_trimmed_and_wildcards_are_literal(client: TestClient, add_resume: ResumeFactory) -> None:
    add_resume(name="王大明")
    assert len(ids(client, q="  大明  ")) == 1
    assert ids(client, q="%") == []
    assert ids(client, q="_") == []
    assert len(ids(client, q="   ")) == 1  # 只有空白等於沒有關鍵字


# ---------- 篩選 ----------


def test_filter_job_and_unclassified(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(job_id=JOB_A)
    b = add_resume(job_id=JOB_B)
    u = add_resume(job_id=None)
    assert ids(client, job=JOB_B) == [b]
    assert ids(client, job="unclassified") == [u]
    assert ids(client, RECRUITER_A, job="unclassified") == []
    assert ids(client, RECRUITER_A, job=JOB_B) == []  # 不能靠篩選看到別人的職缺
    assert a in ids(client)


def test_filter_source_and_status(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(source="內推", status="面試中")
    add_resume(source="內推", status="待篩選")
    add_resume(source="B 人力銀行", status="面試中")
    assert ids(client, source="內推", status="面試中") == [a]


def test_filter_received_date_includes_whole_end_day(client: TestClient, add_resume: ResumeFactory) -> None:
    before = add_resume(received_at="2026-11-30 23:59:59")
    start = add_resume(received_at="2026-12-01 00:00:00")
    end = add_resume(received_at="2026-12-03 23:59:00")
    after = add_resume(received_at="2026-12-04 00:00:00")
    assert sorted(ids(client, received_from="2026-12-01", received_to="2026-12-03")) == [start, end]
    assert sorted(ids(client, received_from="2026-12-01")) == [start, end, after]
    assert sorted(ids(client, received_to="2026-11-30")) == [before]


def test_filter_experience_excludes_unparsed(client: TestClient, add_resume: ResumeFactory) -> None:
    add_resume(experience_min_years=None)
    two = add_resume(experience_min_years=2)
    five = add_resume(experience_min_years=5)
    ten = add_resume(experience_min_years=10)
    assert sorted(ids(client, exp_min=2, exp_max=5)) == [two, five]
    assert sorted(ids(client, exp_min=5)) == [five, ten]
    assert sorted(ids(client, exp_max=0)) == []


def test_filter_parse_failed(client: TestClient, add_resume: ResumeFactory) -> None:
    failed = add_resume(parse_failed=1, name=None)
    add_resume()
    assert ids(client, parse_failed="true") == [failed]


# ---------- 參數錯誤（回 400 與統一錯誤格式） ----------


def test_invalid_params(client: TestClient) -> None:
    cases = [
        ({"received_from": "2026-12-05", "received_to": "2026-12-01"}, "INVALID_DATE_RANGE"),
        ({"received_from": "2026/12/05"}, "INVALID_DATE"),
        ({"exp_min": 5, "exp_max": 2}, "INVALID_EXPERIENCE_RANGE"),
        ({"exp_min": 51}, "VALIDATION_ERROR"),
        ({"status": "封存"}, "INVALID_STATUS"),
        ({"source": "E 平台"}, "INVALID_SOURCE"),
        ({"sort": "email"}, "INVALID_SORT"),
        ({"order": "up"}, "INVALID_SORT"),
        ({"job": "abc"}, "INVALID_JOB"),
        ({"page": 0}, "VALIDATION_ERROR"),
    ]
    for params, code in cases:
        res = client.get("/api/resumes", params=params, headers=as_user(ADMIN))
        assert res.status_code == 400, params
        body = res.json()
        assert body["code"] == code, params
        assert isinstance(body["message"], str) and body["message"]
