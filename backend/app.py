# 應用程式工廠（平台層，只有欣芮修改）。測試時可指定獨立的資料庫路徑。
import os
from pathlib import Path

from fastapi import FastAPI

from backend.core.access_log import purge_expired_access_logs
from backend.core.logging_setup import install_access_log_filter
from backend.core.session import purge_expired_sessions
from backend.core.errors import install_error_handlers
from backend.db import DB_PATH, get_conn, init_db
from backend.features.accounts.lookup import router as lookup_router
from backend.features.jobs.assign import router as assign_router
from backend.features.resumes.router import router as resumes_router
from backend.features.jobs.router import router as jobs_router
from backend.features.accounts.router import router as accounts_router
from backend.features.auth.router import router as auth_router
from backend.features.demo.config import demo_data_enabled, get_mode
from backend.features.demo.router import router as demo_router
from backend.features.importer.router import router as importer_router


def create_app(db_path: Path = DB_PATH, cookie_secure: bool = True) -> FastAPI:
    install_access_log_filter()
    init_db(db_path)
    # 啟動時清除超過兩年的存取紀錄與過期的 session
    conn = get_conn(db_path)
    try:
        purge_expired_access_logs(conn)
        purge_expired_sessions(conn)
    finally:
        conn.close()
    get_mode()  # TL_MODE 設定錯誤時在啟動就停止
    if demo_data_enabled():  # 示範類模式：自動寫入種子資料（load 可重複執行，也會把示範帳號密碼還原）
        from backend.seed.run import load as load_seed

        load_seed(db_path)
    app = FastAPI(title="履歷信件篩選管理系統 API", version="0.1.0")
    app.state.db_path = db_path
    app.state.cookie_secure = cookie_secure
    install_error_handlers(app)
    app.include_router(auth_router, prefix="/api")
    app.include_router(accounts_router, prefix="/api")
    app.include_router(lookup_router, prefix="/api")
    app.include_router(jobs_router, prefix="/api")
    app.include_router(assign_router, prefix="/api")
    app.include_router(resumes_router, prefix="/api")  # 阿崴：履歷列表與詳情
    app.include_router(demo_router, prefix="/api")  # 示範模式狀態與每日重置（非示範模式不生效）
    app.include_router(importer_router, prefix="/api")  # Aiden：匯入信件（US-17）
    from backend.features.jobs.conditions import router as job_conditions_router  # 職缺條件匯入（P07）

    app.include_router(job_conditions_router, prefix="/api")
    from backend.features.resumes.history_import import router as candidate_history_router  # 歷史紀錄匯入（設定）
    app.include_router(candidate_history_router, prefix="/api")
    if os.environ.get("TL_DEV_PARSE_LOG") == "1":  # 開發用解析紀錄檢視頁；上線前移除（README「開發用：解析紀錄」）
        from backend.features.importer.dev_parse_log import router as dev_parse_log_router

        app.include_router(dev_parse_log_router, prefix="/api")
    return app
