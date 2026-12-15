-- 0020：履歷人工編輯（設定 access_logs 新動作 resume_edit，並新增人工修改與匯入衝突的紀錄表）
--
-- resume_manual_fields：人工修改過的欄位。重新匯入時不覆蓋這些欄位（會記錄在 resume_import_conflicts）。
-- resume_import_conflicts：重新匯入時被保留、未覆蓋的值；人資可以選「執意覆蓋」套用。
-- 一次儲存只寫入一筆存取紀錄（resume_edit），不記錄欄位內容。

CREATE TABLE resume_manual_fields (
    resume_id  INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    field      TEXT NOT NULL,
    edited_by  INTEGER REFERENCES users(id),
    edited_at  TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    PRIMARY KEY (resume_id, field)
);

CREATE TABLE resume_import_conflicts (
    resume_id      INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    field          TEXT NOT NULL,
    imported_value TEXT,                 -- JSON：匯入檔中的值
    created_at     TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    PRIMARY KEY (resume_id, field)
);

-- ------------------------------------------------------------
-- access_logs：新增 history_import（既有列保留；update、delete 的保護觸發器一併重建）
-- ------------------------------------------------------------
DROP TRIGGER IF EXISTS access_logs_no_update;
DROP TRIGGER IF EXISTS access_logs_no_delete;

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
                    'import_emails',
                    'stage_change','batch_stage','batch_close','match_review','close',
                    'referral_create','referral_contact','export_excel',
                    'history_import',
                    'resume_edit')),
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
