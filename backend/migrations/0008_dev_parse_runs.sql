-- 開發用：解析紀錄（每封信用哪個解析器、AI 供應者與模型、耗時、結果）。
-- 只有設定 TL_DEV_PARSE_LOG=1 時才寫入，也只有那時才有檢視頁。上線前移除，步驟見 README「開發用：解析紀錄」。
-- 不存 Message-ID 原文（只存雜湊）、不存信件內容。移除時新增 0009_drop_dev_parse_runs.sql，不要改這個檔。
CREATE TABLE dev_parse_runs (
    id            INTEGER PRIMARY KEY,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    message_key   TEXT NOT NULL,
    resume_id     INTEGER REFERENCES resumes(id) ON DELETE SET NULL,
    parser        TEXT,
    ai_provider   TEXT,
    ai_model      TEXT,
    duration_ms   INTEGER NOT NULL,
    outcome       TEXT NOT NULL,
    fields_filled INTEGER,
    error         TEXT
);
CREATE INDEX idx_dev_parse_runs_created ON dev_parse_runs (created_at);
