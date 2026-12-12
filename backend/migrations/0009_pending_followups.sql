-- 0009：追問先到、原應徵信還沒進來時，先保存追問，之後新增該寄件人的履歷時自動掛上（不必重新匯入追問）
CREATE TABLE pending_followups (
    message_id    TEXT PRIMARY KEY,
    sender_email  TEXT NOT NULL,
    raw_path      TEXT NOT NULL,
    received_at   TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','+8 hours'))
);
CREATE INDEX idx_pending_followups_sender ON pending_followups (sender_email);
