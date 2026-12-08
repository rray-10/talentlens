"""FastAPI 入口：只負責建立 app 並註冊路由。

啟動：uvicorn backend.main:app --reload
每位負責人只在下方新增自己的那一行 include_router。
"""

from fastapi import FastAPI

from backend.features.dashboard.router import router as dashboard_router
from backend.features.forwarding.router import router as forwarding_router

app = FastAPI(title="TalentLens API")

app.include_router(forwarding_router)  # 轉寄（US-10）
app.include_router(dashboard_router)  # 首頁統計與週報（US-14、US-15）
