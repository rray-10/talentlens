-- 0010：履歷流程與結案的歷程、存取紀錄重建（ARCHITECTURE.md 第 9、17.3 節，改版後）
--
-- 1. 先移除「履歷」相關觸發器：它們寫入 status_history，且 SQLite 在改名或刪除資料表時會重新檢查觸發器，
--    若引用的表不存在會造成改名失敗。0011 會以新的欄位重新建立。
-- 2. status_history：事件改為流程語意，新增 source（手動／批次／系統）。舊的「封存」事件轉為「結案」，
--    舊的 old_status／new_status 改名為 old_value／new_value（內容仍是舊狀態字串，保留作為歷史紀錄）。
-- 3. access_logs：CHECK 只能重建資料表。舊動作全部保留（既有紀錄不可修改），新增履歷流程相關動作與匯出 Excel。
--    匯出 Excel 的實作由 wei 負責，這裡只先登記動作，避免之後再改 schema。

-- ------------------------------------------------------------
-- 1. 移除會寫入 status_history 的履歷觸發器（0011 重新建立）
-- ------------------------------------------------------------
DROP TRIGGER IF EXISTS resume_created;
DROP TRIGGER IF EXISTS resume_job_assigned;
DROP TRIGGER IF EXISTS resume_status_changed;
DROP TRIGGER IF EXISTS resume_status_guard;
DROP TRIGGER IF EXISTS resume_archived_status_lock;
DROP TRIGGER IF EXISTS resume_archived;
DROP TRIGGER IF EXISTS resume_restored;

-- ------------------------------------------------------------
-- 2. status_history
-- ------------------------------------------------------------
CREATE TABLE status_history_new (
    id          INTEGER PRIMARY KEY,
    resume_id   INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    event       TEXT NOT NULL CHECK (event IN (
                    '建立','流程變更','配對判定','人工審核','結案','還原','指派','聯繫求職者','轉介')),
    source      TEXT NOT NULL CHECK (source IN ('手動','批次','系統')),
    operator_id INTEGER REFERENCES users(id),               -- NULL = 系統
    old_value   TEXT,
    new_value   TEXT,
    note        TEXT,
    changed_at  TEXT NOT NULL DEFAULT (datetime('now','+8 hours'))
);

-- 舊事件對應：狀態變更 → 流程變更；封存 → 結案；建立、還原、指派不變
INSERT INTO status_history_new (id, resume_id, event, source, operator_id, old_value, new_value, note, changed_at)
SELECT id, resume_id,
       CASE event WHEN '狀態變更' THEN '流程變更' WHEN '封存' THEN '結案' ELSE event END,
       CASE WHEN operator_id IS NULL THEN '系統' ELSE '手動' END,
       operator_id, old_status, new_status, note, changed_at
FROM status_history;

DROP TABLE status_history;
ALTER TABLE status_history_new RENAME TO status_history;
CREATE INDEX idx_history_resume ON status_history (resume_id, changed_at);

-- ------------------------------------------------------------
-- 3. access_logs
-- ------------------------------------------------------------
DROP TRIGGER IF EXISTS access_logs_no_update;
DROP TRIGGER IF EXISTS access_logs_no_delete;

CREATE TABLE access_logs_new (
    id          INTEGER PRIMARY KEY,
    occurred_at TEXT NOT NULL,                              -- 由程式以台北時間寫入
    action      TEXT NOT NULL CHECK (action IN (
                    -- 既有動作（保留；permanent_delete、archive 只存在於舊紀錄）
                    'login_success','login_failed','login_locked',
                    'logout','idle_logout',
                    'view_resume','download_attachment','export_pdf',
                    'archive','restore','permanent_delete','assign_job',
                    'account_create','account_update','account_disable',
                    'password_reset','unlock',
                    'job_create','job_update','job_open','job_close',
                    'team_create','team_update','team_enable','team_disable',
                    'import_emails',
                    -- 履歷流程（改版新增）
                    'stage_change','batch_stage','batch_close','match_review','close',
                    'referral_create','referral_contact','export_excel')),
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
