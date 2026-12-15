# P03 篩選列「應徵職缺」選項（依角色）
from __future__ import annotations

from fastapi.testclient import TestClient

from .conftest import ADMIN, JOB_A, JOB_B, MANAGER_A, MANAGER_B, RECRUITER_A, ResumeFactory, as_user


def options(client: TestClient, user: int) -> list[dict[str, object]]:
    res = client.get("/api/resumes/job-options", headers=as_user(user))
    assert res.status_code == 200, res.text
    return res.json()["items"]


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/resumes/job-options").status_code == 401


def test_admin_gets_all_jobs_and_unclassified(client: TestClient) -> None:
    assert options(client, ADMIN) == [
        {"id": JOB_A, "title": "Java 後端工程師"},
        {"id": JOB_B, "title": "UI／UX 設計師"},
        {"id": None, "title": "待指派"},
    ]


def test_recruiter_gets_own_jobs_only(client: TestClient) -> None:
    assert options(client, RECRUITER_A) == [{"id": JOB_A, "title": "Java 後端工程師"}]


def test_manager_gets_only_jobs_where_they_are_hiring_manager(client: TestClient, add_resume: ResumeFactory) -> None:
    # 用人主管只看自己是用人主管的職缺（JOB_A 的主管是 MANAGER_A）；未分類不列為選項
    add_resume(job_id=JOB_A)
    add_resume(job_id=JOB_B)
    add_resume(job_id=None)
    assert options(client, MANAGER_A) == [{"id": JOB_A, "title": "Java 後端工程師"}]
    assert options(client, MANAGER_B) == [{"id": JOB_B, "title": "UI／UX 設計師"}]
