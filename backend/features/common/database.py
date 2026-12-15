"""每個 HTTP 請求取得一條資料庫連線，請求結束後關閉。測試時用 dependency_overrides 換掉。"""

from collections.abc import Iterator
import sqlite3

from backend.db import get_conn


def get_db() -> Iterator[sqlite3.Connection]:
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()
