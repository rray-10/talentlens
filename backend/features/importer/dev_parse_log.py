# 開發用：解析紀錄的查詢 API。只在 TL_DEV_PARSE_LOG=1 時註冊（見 backend/app.py）。
# 上線前移除：步驟見 README「開發用：解析紀錄」。
import sqlite3

from fastapi import APIRouter, Depends, Query

from backend.core.deps import CurrentUser, get_db, require_role

router = APIRouter(prefix="/dev", tags=["開發用"])


@router.get("/parse-runs")
def list_parse_runs(
    limit: int = Query(200, ge=1, le=1000),
    _user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict[str, object]:
    rows = conn.execute(
        "SELECT id, created_at, resume_id, parser, ai_provider, ai_model, duration_ms, outcome,"
        " fields_filled, error FROM dev_parse_runs ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return {"items": [dict(row) for row in rows]}
