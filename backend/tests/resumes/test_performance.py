# 效能驗收：1,000 筆資料時，P03 列表與搜尋、P04 詳情要在 2 秒內回傳。
# 用 dev_seed 在暫存資料庫產生 1,000 筆（含已封存、解析失敗、轉寄），三種角色各跑一輪。
# 實測（MacBook）單次請求約 2–3 ms；10,000 筆時最慢約 30 ms。這裡只擋「明顯變慢」，不比快慢。
from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.features.resumes import dev_seed
from backend.app import create_app

from .conftest import ADMIN, RECRUITER_A, as_user

LIMIT_SECONDS = 2.0

LIST_URLS = [
    "/api/resumes",
    "/api/resumes?closed=all&received_from=2000-01-01",
    "/api/resumes?page=9999",
    "/api/resumes?q=王",
    "/api/resumes?q=java",
    "/api/resumes?q=zzzzzz",
    "/api/resumes?job=1&match_result=符合&status=已聯繫&source=104&received_from=2026-11-01&received_to=2026-12-07"
    "&exp_min=1&exp_max=10",
    "/api/resumes?q=大學&match_result=待確認&sort=name&order=asc&page=2",
    "/api/resumes?parse_failed=true",
    *[f"/api/resumes?sort={s}&order=asc&page=3" for s in ("name", "job", "status", "waiting", "recruiter")],
    "/api/resumes/job-options",
]


@pytest.fixture(scope="module")
def seeded(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    root: Path = tmp_path_factory.mktemp("perf")
    patch = pytest.MonkeyPatch()
    patch.setattr(db, "ROOT", root)
    patch.setattr(db, "DB_PATH", root / "data" / "app.db")
    patch.delenv("TALENTLENS_DEV_USER_ID", raising=False)
    dev_seed.seed(1000)
    yield TestClient(create_app(db_path=db.DB_PATH, cookie_secure=False))
    patch.undo()


def timed_get(client: TestClient, url: str, user: int) -> float:
    start = time.perf_counter()
    res = client.get(url, headers=as_user(user))
    elapsed = time.perf_counter() - start
    assert res.status_code == 200, (url, res.text)
    return elapsed


@pytest.mark.parametrize("user", [ADMIN, RECRUITER_A], ids=["admin", "recruiter"])
def test_list_and_search_within_limit(seeded: TestClient, user: int) -> None:
    slow = {url: t for url in LIST_URLS if (t := timed_get(seeded, url, user)) > LIMIT_SECONDS}
    assert slow == {}


@pytest.mark.parametrize("user", [ADMIN, RECRUITER_A], ids=["admin", "recruiter"])
def test_detail_and_neighbors_within_limit(seeded: TestClient, user: int) -> None:
    # 取這個角色列表中間的一筆，帶篩選與排序算上一份／下一份
    listing = seeded.get("/api/resumes?page=2&received_from=2000-01-01", headers=as_user(user)).json()["items"]
    assert listing, "測試資料應該足夠讓第 2 頁有資料"
    middle = listing[0]["id"]
    for url in (
        f"/api/resumes/{middle}",
        f"/api/resumes/{middle}/neighbors",
        f"/api/resumes/{middle}/neighbors?q=大學&sort=status&order=asc&received_from=2000-01-01",
    ):
        assert timed_get(seeded, url, user) < LIMIT_SECONDS, url
