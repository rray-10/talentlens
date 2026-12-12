-- 0007：處理紀錄新增「不支援的格式」（尚未有解析器的信件也要留紀錄，補上解析器後可以重跑）
-- CHECK 約束無法用 ALTER 修改，因此重建 processed_messages：保留所有既有紀錄，原有欄位與限制不變。
CREATE TABLE processed_messages_new (
    message_id   TEXT PRIMARY KEY,
    kind         TEXT NOT NULL CHECK (kind IN ('應徵','追問','非應徵信','處理失敗','不支援的格式')),
    resume_id    INTEGER REFERENCES resumes(id) ON DELETE SET NULL,
    via          TEXT NOT NULL CHECK (via IN ('自動收信','匯入')),
    imported_by  INTEGER REFERENCES users(id),
    retry_count  INTEGER NOT NULL DEFAULT 0 CHECK (retry_count BETWEEN 0 AND 3),
    last_error   TEXT,
    processed_at TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    CHECK ((via = '匯入') = (imported_by IS NOT NULL))
);

INSERT INTO processed_messages_new
    (message_id, kind, resume_id, via, imported_by, retry_count, last_error, processed_at)
SELECT message_id, kind, resume_id, via, imported_by, retry_count, last_error, processed_at
FROM processed_messages;

DROP TABLE processed_messages;
ALTER TABLE processed_messages_new RENAME TO processed_messages;
