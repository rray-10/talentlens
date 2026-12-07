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
        {"id": None, "title": "未分類"},
    ]


def test_recruiter_gets_own_jobs_only(client: TestClient) -> None:
    assert options(client, RECRUITER_A) == [{"id": JOB_A, "title": "Java 後端工程師"}]


def test_manager_gets_jobs_of_resumes_forwarded_to_self(
    client: TestClient, add_resume: ResumeFactory, forward
) -> None:
    a = add_resume(job_id=JOB_A)
    b = add_resume(job_id=JOB_B)
    u = add_resume(job_id=None)
    forward(a, MANAGER_A)
    forward(u, MANAGER_A)  # 未分類不列為選項
    forward(b, MANAGER_A, "失敗")
    assert options(client, MANAGER_A) == [{"id": JOB_A, "title": "Java 後端工程師"}]
    assert options(client, MANAGER_B) == []
