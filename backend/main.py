# FastAPI 入口：只負責建立 app、統一錯誤格式、註冊各功能的路由（每人只新增自己的那一行）
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.db import init_db
from backend.features.resumes.router import router as resumes_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="TalentLens API", lifespan=lifespan)


# 錯誤回應一律為 {"code": ..., "message": ...}，與前端 api/client.ts 的 ApiError 對應
@app.exception_handler(HTTPException)
async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail and "message" in detail:
        body = {"code": detail["code"], "message": detail["message"]}
    else:
        body = {"code": f"HTTP_{exc.status_code}", "message": str(detail)}
    return JSONResponse(status_code=exc.status_code, content=body, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = "、".join(str(err["loc"][-1]) for err in exc.errors())
    return JSONResponse(
        status_code=400,
        content={"code": "VALIDATION_ERROR", "message": f"參數不正確：{fields}"},
    )


app.include_router(resumes_router, prefix="/api")  # 阿崴：履歷列表與詳情
