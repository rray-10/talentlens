# 由同一個服務提供前端（正式與示範環境，平台層）：/ 與前端路由回傳 index.html，/api 開頭的路徑不在此處處理。
# 必須在所有 API 路由註冊之後才掛載（見 backend/main.py）。frontend/dist 不存在時不掛載，開發時仍用 Vite。
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from backend.core.errors import ApiError


def mount_frontend(app: FastAPI, dist: Path) -> bool:
    index = dist / "index.html"
    if not index.is_file():
        return False
    root = dist.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise ApiError(404, "NOT_FOUND", "找不到此路徑")
        candidate = (root / full_path).resolve()
        if full_path and candidate.is_file() and root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)

    return True
