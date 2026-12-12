# 清空履歷與匯入資料（開發測試用）。會刪除資料，必須加 --yes 才會執行。
#
#   .venv/bin/python -m backend.features.importer.reset                 # 只顯示會刪除的數量，不刪
#   .venv/bin/python -m backend.features.importer.reset --yes            # 清空
#   .venv/bin/python -m backend.features.importer.reset --yes --backup ~/Desktop/tl-backup
#
# 會刪除：履歷與子表、信件、附件、匯入去重紀錄、待掛回追問、開發解析紀錄，以及 data/emails/ 內的原始 .eml 與附件。
# 保留：帳號、登入 Session、部門、團隊、職缺、職缺別名、存取紀錄。
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

from backend import db

# 要清空的資料表（子表在前，避免外部鍵順序問題）。不在這裡的表一律保留。
RESUME_TABLES = [
    "attachments",
    "email_raw_fields",
    "emails",
    "processed_messages",
    "pending_followups",
    "status_history",
    "resume_field_edits",
    "forwards",
    "notes",
    "resume_languages",
    "resume_skills",
    "work_experiences",
    "dev_parse_runs",
    "resumes",
]
RAW_FOLDER = db.ROOT / "data" / "emails"  # 原始 .eml 與附件（emails/attachments）


def _existing_tables(conn: sqlite3.Connection) -> list[str]:
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    return [table for table in RESUME_TABLES if table in names]


def _raw_files() -> list[Path]:
    if not RAW_FOLDER.is_dir():
        return []
    return [path for path in RAW_FOLDER.rglob("*") if path.is_file() and path.name != ".gitkeep"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="清空履歷與匯入資料（保留帳號、職缺與存取紀錄）")
    parser.add_argument("--yes", action="store_true", help="確定要刪除（不加此參數只顯示數量）")
    parser.add_argument("--backup", type=Path, help="刪除前先備份資料庫與原始信件到此資料夾（請放在專案以外）")
    args = parser.parse_args(argv)

    conn = db.get_conn()
    try:
        tables = _existing_tables(conn)
        counts = {table: conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] for table in tables}
        raw = _raw_files()
        print("將刪除的資料：")
        for table, count in counts.items():
            print(f"  {table}: {count}")
        print(f"  data/emails 原始檔案與附件: {len(raw)}")

        if not args.yes:
            print("\n未刪除。確定要刪除請加上 --yes")
            return 1

        if args.backup:
            backup = args.backup.expanduser()
            backup.mkdir(parents=True, exist_ok=True)
            target = sqlite3.connect(backup / "app.db")
            try:
                conn.backup(target)
            finally:
                target.close()
            if RAW_FOLDER.is_dir():
                shutil.copytree(RAW_FOLDER, backup / "emails", dirs_exist_ok=True)
            print(f"已備份到 {backup}")

        with conn:
            for table in tables:
                conn.execute(f'DELETE FROM "{table}"')
        conn.execute("VACUUM")
    finally:
        conn.close()

    for path in raw:
        path.unlink()
    print("完成。帳號、職缺、部門與存取紀錄保留。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
