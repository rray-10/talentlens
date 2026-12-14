"""同時多個請求時，get_db 建立的連線會在不同執行緒被使用（FastAPI 把同步依賴各自丟進執行緒池）。
SQLite 連線預設不允許跨執行緒，會拋 ProgrammingError → 500。這個測試以並行請求重現。"""
import asyncio

import httpx

from backend.tests.conftest import login


def test_concurrent_requests_do_not_fail(app, client, make_user):
    make_user("admin@example.com", role="admin")
    assert login(client, "admin@example.com").status_code == 200
    cookies = dict(client.cookies)

    async def burst() -> list[int]:
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=cookies) as ac:
            responses = await asyncio.gather(*(ac.get("/api/auth/me") for _ in range(60)))
        return [r.status_code for r in responses]

    codes = asyncio.run(burst())
    assert codes.count(200) == len(codes), f"有 {len(codes) - codes.count(200)} 個請求失敗：{set(codes)}"
