# FastAPI 入口：只負責建立應用程式並註冊路由（啟動：uvicorn backend.main:app --reload）
import os

from backend.app import create_app

# 正式環境預設 Secure Cookie；本機若用 http 測試，設定 TL_COOKIE_SECURE=0
app = create_app(cookie_secure=os.getenv("TL_COOKIE_SECURE", "1") != "0")
