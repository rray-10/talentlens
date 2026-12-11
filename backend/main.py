# FastAPI 入口：只負責建立應用程式並註冊路由（啟動：uvicorn backend.main:app --reload）
import os

from backend.app import create_app

# 正式環境預設 Secure Cookie；本機若用 http 測試，設定 TL_COOKIE_SECURE=0
app = create_app(cookie_secure=os.getenv("TL_COOKIE_SECURE", "1") != "0")

# 首頁統計與週報（US-14、US-15）、轉寄（US-10）：各負責人在這裡加入自己的路由
from backend.features.dashboard.router import router as dashboard_router  # noqa: E402
from backend.features.forwarding.router import router as forwarding_router  # noqa: E402

app.include_router(dashboard_router, prefix="/api")
app.include_router(forwarding_router, prefix="/api")

# 自動收信（每日排程與「立即抓信」）：阿崴
from backend.features.importer.fetch_router import router as fetch_router  # noqa: E402

app.include_router(fetch_router, prefix="/api")
