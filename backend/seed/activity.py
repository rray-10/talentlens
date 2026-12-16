# 種子資料的操作紀錄：轉介（含聯繫結果、轉介成立）與人工修改。全部走正式的服務函式，規則與畫面操作相同。
# 由 backend.seed load 呼叫，所有人產生的內容相同（隨機種子固定）。
from __future__ import annotations

import random
import sqlite3
from typing import Any

from backend.features.resumes import edit, referral
from backend.features.resumes.flow import FlowError

EDIT_RESIDENCE = ["台北市", "新北市", "桃園市", "台中市", "高雄市", "新竹市"]
EDIT_STATUS = ["仍在職", "待業中"]


def add_activity(conn: sqlite3.Connection, recruiter_id: int, seed: int = 42) -> dict[str, int]:
    rng = random.Random(seed + 23)
    counts = {"轉介": 0, "聯繫": 0, "轉介成立": 0, "人工修改": 0}

    open_rows = conn.execute(
        "SELECT id, match_result, parse_failed FROM resumes WHERE closed_at IS NULL AND origin = '應徵' ORDER BY id"
    ).fetchall()
    for row in open_rows:
        # 目前資料庫的觸發器只允許「不符合」的履歷建立轉介（見報告：與 A12 不一致，待決定是否新增 migration）
        if row["match_result"] != "不符合" or rng.random() >= 0.3:
            continue
        candidates = referral.eligible_target_jobs(conn, row["id"])
        if not candidates:
            continue
        target = rng.choice(candidates)
        ref_id, _ = referral.create_referral(conn, row["id"], int(target["id"]), recruiter_id)
        counts["轉介"] += 1
        # 聯繫結果：一部分未回覆（沒有聯繫紀錄）、一部分婉拒、一部分同意；同意者部分轉介成立
        roll = rng.random()
        if roll < 0.35:
            continue
        result = "求職者婉拒" if roll < 0.6 else "求職者同意"
        referral.add_contact(conn, row["id"], ref_id, rng.choice(referral.CONTACT_CHANNELS), result,
                             "範例：電話聯繫，求職者表示有興趣" if result == "求職者同意" else None, recruiter_id)
        counts["聯繫"] += 1
        if result == "求職者同意" and rng.random() < 0.5:
            try:
                referral.convert(conn, row["id"], ref_id, recruiter_id)
                counts["轉介成立"] += 1
            except FlowError:
                pass  # 目標職缺已關閉或不再符合時跳過，不影響其他資料

    # 人工修改：約 5% 的未結案履歷，修改居住地或就業狀態（修改後會記錄在欄位修改紀錄，不被重新匯入覆蓋）
    for row in open_rows:
        if row["parse_failed"] or rng.random() >= 0.05:
            continue
        changes: dict[str, Any] = {"residence": rng.choice(EDIT_RESIDENCE)}
        if rng.random() < 0.5:
            changes["employment_status"] = rng.choice(EDIT_STATUS)
        try:
            edit.save(conn, row["id"], changes, recruiter_id)
            counts["人工修改"] += 1
        except FlowError:
            pass
    conn.commit()
    return counts
