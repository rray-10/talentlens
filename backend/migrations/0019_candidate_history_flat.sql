-- 0019：歷史紀錄改為單一資料表（一列一筆紀錄），並新增存取動作 history_import
--
-- 來源：人資系統目前沒有 API，由 Excel 匯入（設定 → 歷史紀錄）；每次匯入會取代整份歷史紀錄。
-- 比對：Email 或手機任一相符即同一人。
-- 0018 的 candidate_history 只有種子範例資料，這裡直接換成新的表結構（舊檔不改）。
--
-- 一列的意義：
--   紀錄類型 = 應徵：一次應徵（起始日＝應徵日、職缺、可選的面試日期、結果）
--   紀錄類型 = 任職：一段任職（起始日、結束日、職稱）
--   紀錄類型 = NULL：只有黑名單資訊（blacklisted = 1）
-- blacklisted 是人的屬性，同一人的每一列都應一致；只要任一列為 1，整個人即命中。

DROP TABLE IF EXISTS candidate_history;

CREATE TABLE candidate_history (
    id           INTEGER PRIMARY KEY,
    email        TEXT CHECK (email IS NULL OR email = lower(email)),
    phone        TEXT CHECK (phone IS NULL OR (phone NOT GLOB '*[^0-9]*' AND length(phone) BETWEEN 9 AND 10)),
    name         TEXT,
    kind         TEXT CHECK (kind IS NULL OR kind IN ('應徵','任職')),
    start_on     TEXT,                    -- 應徵日或任職起日（YYYY-MM-DD）
    end_on       TEXT,                    -- 任職迄日（應徵留空）
    job_title    TEXT,                    -- 應徵的職缺名稱或任職的職稱
    interview_on TEXT,                    -- 面試日期（應徵才可能有）
    outcome      TEXT CHECK (outcome IS NULL OR outcome IN ('未通過篩選','未錄取','錄取')),
    blacklisted  INTEGER NOT NULL DEFAULT 0 CHECK (blacklisted IN (0,1)),
    note         TEXT,                    -- 內部備註，不回傳
    imported_by  INTEGER REFERENCES users(id),   -- NULL = 種子資料
    imported_at  TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    CHECK (email IS NOT NULL OR phone IS NOT NULL),
    CHECK (kind IS NOT NULL OR blacklisted = 1),
    CHECK (kind IS NULL OR start_on IS NOT NULL),
    CHECK (kind IS NULL OR job_title IS NOT NULL),
    CHECK (kind IS NULL OR kind = '應徵' OR (interview_on IS NULL AND outcome IS NULL)),   -- 任職沒有面試與結果
    CHECK (kind IS NULL OR kind = '任職' OR end_on IS NULL),                              -- 應徵沒有結束日
    CHECK (end_on IS NULL OR start_on IS NULL OR end_on >= start_on),
    CHECK (interview_on IS NULL OR kind = '應徵'),
    CHECK (interview_on IS NULL OR start_on IS NULL OR interview_on >= start_on)
);

CREATE INDEX idx_candidate_history_email ON candidate_history (email);
CREATE INDEX idx_candidate_history_phone ON candidate_history (phone);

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
                    'history_import')),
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
