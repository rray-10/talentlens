# 統一錯誤格式：{"code": "...", "message": "..."}，與前端 api/client.ts 對應
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"code": exc.code, "message": exc.message})

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # 參數錯誤一律 400，訊息列出出錯的欄位（與履歷 API 的約定一致）
        fields = "、".join(str(err["loc"][-1]) for err in exc.errors())
        return JSONResponse(
            status_code=400,
            content={"code": "VALIDATION_ERROR", "message": f"參數不正確：{fields}"},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail
        # 路由可以用 detail={"code": ..., "message": ...} 指定錯誤碼
        if isinstance(detail, dict) and "code" in detail and "message" in detail:
            content = {"code": detail["code"], "message": detail["message"]}
        else:
            content = {
                "code": f"HTTP_{exc.status_code}",
                "message": detail if isinstance(detail, str) else "請求失敗",
            }
        return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)
