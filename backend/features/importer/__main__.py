# 批次匯入資料夾內的 .eml：.venv/bin/python -m backend.features.importer data/emails
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from backend import db

from .store import import_folder, reparse_failed


def main() -> None:
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "data/emails")
    db.init_db()
    conn = db.get_conn()
    try:
        results = import_folder(conn, folder)
        fixed = reparse_failed(conn)  # 之前 AI 失敗的再試一次
    finally:
        conn.close()
    print(f"共 {len(results)} 封：", dict(Counter(r.outcome for r in results)))
    if fixed:
        print(f"  🔁 補解析成功 {len(fixed)} 筆（之前 AI 失敗）：履歷 #{fixed}")
    for r in results:
        if r.outcome == "處理失敗":
            print("  失敗", r.message_id, r.error)
        if r.outcome.startswith(("非應徵信", "追問", "不支援的格式")):
            print(f"  📩 {r.outcome}：{r.note}")  # 訪談：不建候選人，但要跟 HR 說一聲
        for warning in r.warnings:
            print("  ⚠", f"履歷 #{r.resume_id}", warning)


if __name__ == "__main__":
    main()
