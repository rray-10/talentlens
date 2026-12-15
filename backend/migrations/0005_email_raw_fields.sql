-- 0005：保存匯入解析取得的原始欄位，隨原始信件一併刪除。
CREATE TABLE email_raw_fields (
    id           INTEGER PRIMARY KEY,
    email_id     INTEGER NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    section      TEXT NOT NULL,
    field        TEXT NOT NULL,
    value        TEXT,
    is_sensitive INTEGER NOT NULL DEFAULT 0 CHECK (is_sensitive IN (0,1)),
    UNIQUE (email_id, section, field)
);
