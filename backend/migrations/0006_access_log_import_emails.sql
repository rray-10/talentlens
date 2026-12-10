-- 0006：存取紀錄新增「匯入信件」動作（US-17，ARCHITECTURE.md 第 17.3 節）
-- CHECK 約束無法用 ALTER 修改，因此重建 access_logs：保留所有既有紀錄，並重建索引與觸發器。
DROP TRIGGER access_logs_no_update;
DROP TRIGGER access_logs_no_delete;

CREATE TABLE access_logs_new (
    id          INTEGER PRIMARY KEY,
    occurred_at TEXT NOT NULL,
    action      TEXT NOT NULL CHECK (action IN (
                    'login_success','login_failed','login_locked',
                    'logout','idle_logout',
                    'view_resume','download_attachment','export_pdf',
                    'archive','restore','permanent_delete','assign_job',
                    'account_create','account_update','account_disable',
                    'password_reset','unlock',
                    'job_create','job_update','job_open','job_close',
                    'team_create','team_update','team_enable','team_disable',
                    'import_emails')),
    user_id     INTEGER REFERENCES users(id),
    target_type TEXT,
    target_id   INTEGER,
    ip          TEXT
);

INSERT INTO access_logs_new (id, occurred_at, action, user_id, target_type, target_id, ip)
SELECT id, occurred_at, action, user_id, target_type, target_id, ip FROM access_logs;

DROP TABLE access_logs;
ALTER TABLE access_logs_new RENAME TO access_logs;

CREATE INDEX idx_access_logs_ip   ON access_logs (ip, action, occurred_at);
CREATE INDEX idx_access_logs_user ON access_logs (user_id, occurred_at);

CREATE TRIGGER access_logs_no_update BEFORE UPDATE ON access_logs
BEGIN SELECT RAISE(ABORT, '存取紀錄不可修改'); END;

CREATE TRIGGER access_logs_no_delete BEFORE DELETE ON access_logs
WHEN OLD.occurred_at >= datetime('now', '+8 hours', '-2 years')
BEGIN SELECT RAISE(ABORT, '存取紀錄保存兩年內不可刪除'); END;
