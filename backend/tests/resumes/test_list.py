# P03 履歷列表 API（改版後）：資料範圍、欄位、排序、篩選、分頁、預設範圍與結案
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from .conftest import ADMIN, JOB_A, JOB_B, MANAGER_A, RECRUITER_A, RECRUITER_B, ResumeFactory, as_user

TAIPEI = timezone(timedelta(hours=8))
# 測試用的固定下界，避免列表的預設三個月範圍影響既有案例
WIDE = {"received_from": "2000-01-01"}


def ids(client: TestClient, user: int = ADMIN, **params: object) -> list[int]:
    query = {**WIDE, **params}
    res = client.get("/api/resumes", params=query, headers=as_user(user))
    assert res.status_code == 200, res.text
    return [item["id"] for item in res.json()["items"]]


def _days_ago(days: int) -> str:
    return (datetime.now(TAIPEI) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


# ---------- 登入與資料範圍 ----------


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/resumes").status_code == 401


def test_inactive_user_is_rejected(client: TestClient, conn: sqlite3.Connection) -> None:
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
    unclassified = add_resume(job_id=None)
    assert set(ids(client, ADMIN)) == {a, b, unclassified}


def test_recruiter_sees_only_own_jobs_and_no_unclassified(client: TestClient, add_resume: ResumeFactory) -> None:
    mine = add_resume(job_id=JOB_A)
    add_resume(job_id=JOB_B)
    add_resume(job_id=None)  # 待指派：招募專員的列表不含（待指派佇列另有 API）
    assert ids(client, RECRUITER_A) == [mine]
    assert set(ids(client, RECRUITER_B)).isdisjoint({mine})


def test_changing_job_owner_takes_effect_immediately(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(job_id=JOB_A)
    assert ids(client, RECRUITER_B) == []
    conn.execute("UPDATE jobs SET recruiter_id = ? WHERE id = ?", (RECRUITER_B, JOB_A))
    conn.commit()
    assert ids(client, RECRUITER_B) == [rid]


# ---------- 結案與預設範圍 ----------


def test_default_list_hides_closed_and_old_resumes(client: TestClient, add_resume: ResumeFactory) -> None:
    recent = add_resume(received_at=_days_ago(5))
    add_resume(received_at=_days_ago(6), match_result="不符合", closed_at=_days_ago(1),
               close_reason="不符資格", closed_by=ADMIN, pre_close_match_result="不符合")
    add_resume(received_at=_days_ago(200))
    body = client.get("/api/resumes", headers=as_user(ADMIN)).json()
    assert [i["id"] for i in body["items"]] == [recent]


def test_closed_mode_all_and_only(client: TestClient, add_resume: ResumeFactory) -> None:
    open_id = add_resume(received_at=_days_ago(5))
    closed_id = add_resume(received_at=_days_ago(6), match_result="不符合", closed_at=_days_ago(1),
                           close_reason="非應徵信", closed_by=ADMIN, pre_close_match_result="不符合")
    assert set(ids(client, closed="all")) == {open_id, closed_id}
    assert ids(client, closed="only") == [closed_id]


def test_explicit_date_range_overrides_default_window(client: TestClient, add_resume: ResumeFactory) -> None:
    old = add_resume(received_at=_days_ago(200))
    body = client.get("/api/resumes", params={"received_from": "2000-01-01"}, headers=as_user(ADMIN)).json()
    assert old in [i["id"] for i in body["items"]]


# ---------- 欄位 ----------


def test_item_fields(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(
        received_at="2026-12-03 09:12:00",
        name="陳怡君",
        school="國立臺灣科技大學",
        major="資訊工程系",
        degree="學士",
        experience_range="3~4年",
        experience_min_years=3,
        needs_manual_fill=1,
        match_result="符合",
        stage="已聯繫",
    )
    body = client.get("/api/resumes", params=WIDE, headers=as_user(ADMIN)).json()
    assert body["total"] == 1 and body["page"] == 1 and body["page_size"] == 20
    item = body["items"][0]
    assert item == {
        "id": rid,
        "condition_summary": "",
        "referrable": False,
        "job_closed": False,
        "applied_at": "2026-12-03T09:12:00+08:00",
        "received_at": "2026-12-03T09:12:00+08:00",
        "name": "陳怡君",
        "job_id": JOB_A,
        "job_title": "Java 後端工程師",
        "source": "104",
        "school": "國立臺灣科技大學",
        "major": "資訊工程系",
        "degree": "學士",
        "experience_range": "3~4年",
        "origin": "應徵",
        "match_result": "符合",
        "stage": "已聯繫",
        "closed_at": None,
        "close_reason": None,
        "recruiter": "林佳慧",
        "parse_failed": False,
        "needs_manual_fill": True,
        "missing_fields": [],
        "is_read": False,
    }


def test_unclassified_has_no_recruiter(client: TestClient, add_resume: ResumeFactory) -> None:
    add_resume(job_id=None)
    item = client.get("/api/resumes", params=WIDE, headers=as_user(ADMIN)).json()["items"][0]
    assert item["job_title"] == "待指派" and item["recruiter"] is None


# ---------- 分頁與排序 ----------


def test_pagination_20_per_page(client: TestClient, add_resume: ResumeFactory) -> None:
    for _ in range(21):
        add_resume()
    first = client.get("/api/resumes", params=WIDE, headers=as_user(ADMIN)).json()
    second = client.get("/api/resumes", params={**WIDE, "page": 2}, headers=as_user(ADMIN)).json()
    assert (first["total"], len(first["items"]), len(second["items"])) == (21, 20, 1)


def test_page_out_of_range_moves_to_last_page(client: TestClient, add_resume: ResumeFactory) -> None:
    for _ in range(21):
        add_resume()
    body = client.get("/api/resumes", params={**WIDE, "page": 99}, headers=as_user(ADMIN)).json()
    assert body["page"] == 2 and len(body["items"]) == 1


def test_empty_result_is_page_1(client: TestClient) -> None:
    body = client.get("/api/resumes", headers=as_user(ADMIN)).json()
    assert body == {"items": [], "total": 0, "page": 1, "page_size": 20}


def test_default_sort_newest_first(client: TestClient, add_resume: ResumeFactory) -> None:
    old = add_resume(received_at="2026-12-01 08:00:00")
    new = add_resume(received_at="2026-12-05 08:00:00")
    assert ids(client) == [new, old]


def test_sort_puts_unparsed_last(client: TestClient, add_resume: ResumeFactory) -> None:
    unparsed = add_resume(source=None)
    alpha = add_resume(source="104")
    beta = add_resume(source="111")
    assert ids(client, sort="source", order="asc") == [alpha, beta, unparsed]


def test_sort_result_follows_flow_order(client: TestClient, add_resume: ResumeFactory) -> None:
    waiting = add_resume(match_result="待確認")
    rejected = add_resume(match_result="不符合")
    contacted = add_resume(match_result="符合", stage="待聯繫")
    interview = add_resume(match_result="符合", stage="已安排面試")
    assert ids(client, sort="status", order="asc") == [waiting, rejected, contacted, interview]


# ---------- 搜尋與篩選 ----------


def test_keyword_matches_name_email_skill_school(
    client: TestClient, add_resume: ResumeFactory
) -> None:
    by_name = add_resume(name="王雅婷")
    by_email = add_resume(email="zz-unique@example.com")
    by_skill = add_resume(skills=("Kubernetes",))
    by_school = add_resume(school="國立成功大學")
    add_resume(name="無關")
    assert set(ids(client, q="王雅")) == {by_name}
    assert set(ids(client, q="zz-unique")) == {by_email}
    assert set(ids(client, q="Kubernetes")) == {by_skill}
    assert set(ids(client, q="成功大學")) == {by_school}


def test_keyword_wildcards_are_literal(client: TestClient, add_resume: ResumeFactory) -> None:
    add_resume(name="一般姓名")
    assert ids(client, q="%") == []
    assert ids(client, q="_") == []


def test_filter_job_and_unclassified(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(job_id=JOB_A)
    u = add_resume(job_id=None)
    assert ids(client, job=JOB_A) == [a]
    assert ids(client, job="unclassified") == [u]


def test_filter_source_and_match_and_status(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(source="內推", match_result="符合", stage="已安排面試")
    add_resume(source="內推", match_result="待確認")
    add_resume(source="111", match_result="符合", stage="已安排面試")
    assert ids(client, source="內推", match_result="符合", status=["已安排面試"]) == [a]


def test_status_open_stages_exclude_closed_and_closed_covers_all_reasons(
    client: TestClient, add_resume: ResumeFactory
) -> None:
    # 手動結案時 stage 會保留（pre_close_stage），流程狀態要以 closed_at 判斷
    open_contacted = add_resume(match_result="符合", stage="已聯繫")
    closed_manual = add_resume(
        match_result="符合", stage="待聯繫", closed_at="2026-12-05 10:00:00",
        close_reason="未回覆", pre_close_match_result="符合", pre_close_stage="待聯繫",
    )
    closed_hired = add_resume(match_result="符合", stage="錄取", closed_at="2026-12-06 10:00:00",
                              close_reason="已錄取", pre_close_match_result="符合", pre_close_stage="已安排面試")
    assert ids(client, status=["待聯繫"], closed="all") == []
    assert ids(client, status=["已聯繫"], closed="all") == [open_contacted]
    assert set(ids(client, status=["結案"])) == {closed_manual, closed_hired}


def test_match_result_referrable_filter(client: TestClient, add_resume: ResumeFactory) -> None:
    add_resume(match_result="不符合")
    assert ids(client, match_result=["可轉介"]) == []


def test_filter_received_date_includes_whole_end_day(client: TestClient, add_resume: ResumeFactory) -> None:
    late = add_resume(received_at="2026-12-07 23:30:00")
    assert ids(client, received_from="2026-12-07", received_to="2026-12-07") == [late]


def test_filter_experience_excludes_unparsed(client: TestClient, add_resume: ResumeFactory) -> None:
    three = add_resume(experience_min_years=3)
    add_resume(experience_min_years=None)
    assert ids(client, exp_min=2, exp_max=5) == [three]


def test_filter_parse_failed(client: TestClient, add_resume: ResumeFactory) -> None:
    failed = add_resume(parse_failed=1, completeness=None)
    add_resume()
    assert ids(client, parse_failed="true") == [failed]


def test_invalid_params(client: TestClient) -> None:
    cases = [
        ({"match_result": "通過"}, "INVALID_MATCH_RESULT"),
        ({"status": "錄取中"}, "INVALID_STATUS"),
        ({"match_result": ["通過"]}, "INVALID_MATCH_RESULT"),
        ({"closed": "maybe"}, "INVALID_CLOSED"),
        ({"source": "A 人力銀行"}, "INVALID_SOURCE"),
        ({"sort": "education"}, "INVALID_SORT"),
        ({"received_from": "2026-12-08", "received_to": "2026-12-01"}, "INVALID_DATE_RANGE"),
    ]
    for params, code in cases:
        res = client.get("/api/resumes", params=params, headers=as_user(ADMIN))
        assert res.status_code == 400 and res.json()["code"] == code, params


def test_referrable_needs_another_open_job_that_fits(client: TestClient, add_resume: ResumeFactory) -> None:
    # 沒有其他開放職缺可以符合 → 不可轉介（可轉介需要另一個職缺的必要條件全部符合）
    add_resume(match_result="不符合")
    assert ids(client, match_result=["可轉介"]) == []


def test_parse_failed_item_lists_missing_required_fields(client: TestClient, add_resume: ResumeFactory) -> None:
    # 解析失敗的列列出缺的必要欄位（與詳情頁相同）；未解析失敗的列不計算
    failed = add_resume(parse_failed=1, name=None, email="f@example.com", phone="0912345678", school=None,
                        major=None, degree=None)
    ok = add_resume(name="正常", email="ok@example.com", phone="0912345679", school="某大學", major="資工",
                    degree="學士", parse_failed=0)
    items = {item["id"]: item for item in client.get("/api/resumes", params=WIDE, headers=as_user(ADMIN)).json()["items"]}
    assert items[failed]["missing_fields"] == ["姓名", "最高學歷"]  # 必要：姓名、最高學歷、應徵職缺；Email 或手機擇一
    assert items[ok]["missing_fields"] == []


def test_match_sort_groups_then_counts_tags() -> None:
    # 配對結果排序：先分組（待確認 → 不符合 → 符合），組內依標籤數量（配對結果＋職缺已關閉＋可轉介）
    from backend.features.resumes.repo import match_sorted

    def item(i: int, result: str, referrable: bool = False, closed: bool = False) -> dict[str, object]:
        return {"id": i, "match_result": result, "referrable": referrable, "job_closed": closed}

    items = [
        item(1, "符合"),
        item(2, "不符合", referrable=True),
        item(3, "符合", referrable=True),
        item(4, "待確認"),
        item(5, "符合", referrable=True, closed=True),
        item(6, "符合", closed=True),
    ]
    desc = [x["id"] for x in match_sorted(items, "desc")]
    # 符合組：三個標籤（5）→ 兩個標籤且可轉介（3）→ 兩個標籤只有職缺已關閉（6）→ 一個標籤（1）
    assert desc == [4, 2, 5, 3, 6, 1]
    asc = [x["id"] for x in match_sorted(items, "asc")]
    assert asc == [4, 2, 1, 3, 6, 5]
