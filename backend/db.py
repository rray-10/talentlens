# SQLite 建表、migration 與連線（平台層，只有欣芮修改）
import os
import sqlite3
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "app.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def get_conn(path: Optional[Path] = None, *, check_same_thread: bool = True) -> sqlite3.Connection:
    # 路徑在呼叫時才決定，測試可以替換 DB_PATH
    conn = sqlite3.connect(DB_PATH if path is None else path, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")  # 每條連線都要開，SQLite 預設關閉
    return conn


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


# 基準結構版本（schema.sql 結尾設定）；之後的 migration 編號從 0004 開始
BASELINE_VERSION = 3


def _check_version(current: int) -> None:
    """資料庫版本必須在 [基準版本, 最新 migration] 之間，否則程式與資料庫結構不一致，直接停止。"""
    numbers = [int(f.name.split("_", 1)[0]) for f in MIGRATIONS_DIR.glob("*.sql")]
    latest = max([BASELINE_VERSION] + numbers)
    if current < BASELINE_VERSION or current > latest:
        raise RuntimeError(
            f"資料庫版本為 {current}，與程式預期的 {BASELINE_VERSION}–{latest} 不符。"
            "這通常是舊版本建立的 data/app.db，請刪除該檔案後重新執行種子指令（見 README）。"
        )


def _apply_migrations(conn: sqlite3.Connection) -> None:
    """依檔名編號順序執行尚未套用的 migration；每個檔案在同一個交易內完成並更新 user_version。"""
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    _check_version(current)
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        number = int(sql_file.name.split("_", 1)[0])
        if number <= current:
            continue
        script = (
            "BEGIN;\n"
            + sql_file.read_text(encoding="utf-8")
            + f"\nPRAGMA user_version = {number};\nCOMMIT;"
        )
        # 重建資料表時需要關閉外鍵檢查；PRAGMA 必須在交易之外設定
        conn.execute("PRAGMA foreign_keys = OFF")
        try:
            conn.executescript(script)
        except sqlite3.Error:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute("PRAGMA foreign_keys = ON")
        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError(f"migration {number} 造成外鍵不一致，已停止")
        current = number


def init_db(path: Optional[Path] = None) -> None:
    """第一次建立時依 schema.sql 建表，之後每次啟動都只套用新的 migration。
    新建立的資料庫檔案權限設為 600（只有擁有者可讀寫），因為內含所有個資。"""
    path = DB_PATH if path is None else path
    path.parent.mkdir(parents=True, exist_ok=True)
    created = not path.exists()
    conn = get_conn(path)
    try:
        if not _table_exists(conn, "users"):
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        _apply_migrations(conn)
        if created and os.name == "posix":
            os.chmod(path, 0o600)
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"OK: {DB_PATH}")
