-- 履歷信件篩選管理系統（SQLite）基準結構 v3
-- 依據：需求規格書 v0.1、元件邏輯規格、分工表第二版、組員開發手冊、docs/ARCHITECTURE.md 第 22 節（資料表合約）
--
-- 用途：新環境以本檔建表（backend/db.py 的 init_db）。本檔即 v3 的完整內容，
--       之後的結構變更一律以 backend/migrations/ 新增編號檔案（從 0004 開始），不改本檔。
-- 時間：TEXT 'YYYY-MM-DD HH:MM:SS'，台北時間（UTC+8）。預設值用 datetime('now','+8 hours')。
-- 版本：本檔結尾設定 PRAGMA user_version = 3。

PRAGMA foreign_keys = ON;

-- ============================================================
-- 組織：部門（固定）→ 組別（可選）
-- ============================================================
CREATE TABLE departments (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL UNIQUE CHECK (length(trim(name)) BETWEEN 1 AND 50 AND name = trim(name)),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
);

-- 目前已知的部門；其餘待 PM 確認後以新 migration 補上（見 ARCHITECTURE.md 第 21 節）
INSERT INTO departments (name) VALUES ('研發部'), ('營運部'), ('人資部'), ('業務部'), ('行政部');

-- 組別屬於某個部門（例如 研發部 → 後端組、前端組、設計組）。公司沒有組別時，此表為空。
CREATE TABLE teams (
    id            INTEGER PRIMARY KEY,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    name          TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 50 AND name = trim(name)),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    UNIQUE (department_id, name)
);

-- ============================================================
-- 帳號與 Session（P01、P06）
-- ============================================================
CREATE TABLE users (
    id                 INTEGER PRIMARY KEY,
    name               TEXT NOT NULL,
    email              TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (email = lower(trim(email))),
    password_hash      TEXT NOT NULL,                       -- bcrypt
    role               TEXT NOT NULL CHECK (role IN ('admin','recruiter','manager')),
    department_id      INTEGER REFERENCES departments(id),  -- 僅用人主管，必填
    team_id            INTEGER REFERENCES teams(id),        -- 僅用人主管，可選；須屬於 department_id
    is_active          INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    last_login_at      TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    failed_login_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    locked_until       TEXT,
    CHECK (role = 'manager' OR (department_id IS NULL AND team_id IS NULL)),
    CHECK (role <> 'manager' OR department_id IS NOT NULL)
);

-- 用人主管的部門必須是啟用中的部門
CREATE TRIGGER users_department_active_ins BEFORE INSERT ON users
WHEN NEW.department_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM departments WHERE id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '部門不存在或已停用'); END;

CREATE TRIGGER users_department_active_upd BEFORE UPDATE OF department_id ON users
WHEN NEW.department_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM departments WHERE id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '部門不存在或已停用'); END;

-- 組別必須屬於該主管的部門，且啟用中
CREATE TRIGGER users_team_matches_ins BEFORE INSERT ON users
WHEN NEW.team_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM teams WHERE id = NEW.team_id AND department_id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '組別不屬於所選部門或已停用'); END;

CREATE TRIGGER users_team_matches_upd BEFORE UPDATE OF team_id, department_id ON users
WHEN NEW.team_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM teams WHERE id = NEW.team_id AND department_id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '組別不屬於所選部門或已停用'); END;

-- 帳號不提供刪除，只能停用（保留轉寄與狀態紀錄）
CREATE TRIGGER users_no_delete BEFORE DELETE ON users
BEGIN SELECT RAISE(ABORT, '帳號不可刪除，只能停用'); END;

-- 系統至少保留 1 位啟用中的系統管理員
CREATE TRIGGER users_keep_one_admin BEFORE UPDATE OF role, is_active ON users
WHEN OLD.role = 'admin' AND OLD.is_active = 1
 AND (NEW.role <> 'admin' OR NEW.is_active = 0)
 AND (SELECT count(*) FROM users WHERE role = 'admin' AND is_active = 1) <= 1
BEGIN SELECT RAISE(ABORT, '系統至少要保留 1 位啟用中的系統管理員'); END;

-- 仍負責職缺（招募）的招募專員不可停用或改角色
CREATE TRIGGER users_recruiter_has_jobs BEFORE UPDATE OF role, is_active ON users
WHEN OLD.role = 'recruiter'
 AND (NEW.role <> 'recruiter' OR NEW.is_active = 0)
 AND EXISTS (SELECT 1 FROM jobs WHERE recruiter_id = OLD.id)
BEGIN SELECT RAISE(ABORT, '此帳號仍負責職缺，請先到「職缺與負責人」更換負責人'); END;

-- 仍是職缺用人主管的主管不可停用或改角色
CREATE TRIGGER users_manager_has_jobs BEFORE UPDATE OF role, is_active ON users
WHEN OLD.role = 'manager'
 AND (NEW.role <> 'manager' OR NEW.is_active = 0)
 AND EXISTS (SELECT 1 FROM jobs WHERE hiring_manager_id = OLD.id)
BEGIN SELECT RAISE(ABORT, '此主管仍是職缺的用人主管，請先到「職缺與負責人」更換用人主管'); END;

-- 伺服器端 Session：閒置 30 分鐘以 last_seen_at 判斷；停用、重設密碼時全部撤銷
CREATE TABLE sessions (
    id            INTEGER PRIMARY KEY,
    token_hash    TEXT NOT NULL UNIQUE,                 -- 只存 token 的雜湊
    user_id       INTEGER NOT NULL REFERENCES users(id),
    created_at    TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    last_seen_at  TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    revoked_at    TEXT,
    revoke_reason TEXT CHECK (revoke_reason IN ('登出','閒置逾時','停用','重設密碼')),
    CHECK ((revoked_at IS NULL) = (revoke_reason IS NULL))
);
CREATE INDEX idx_sessions_user ON sessions (user_id, revoked_at);

CREATE TRIGGER users_deactivated_revoke AFTER UPDATE OF is_active ON users
WHEN OLD.is_active = 1 AND NEW.is_active = 0
BEGIN
    UPDATE sessions SET revoked_at = datetime('now','+8 hours'), revoke_reason = '停用'
    WHERE user_id = NEW.id AND revoked_at IS NULL;
END;

CREATE TRIGGER users_password_reset_revoke AFTER UPDATE OF password_hash ON users
WHEN OLD.password_hash <> NEW.password_hash
BEGIN
    UPDATE sessions SET revoked_at = datetime('now','+8 hours'), revoke_reason = '重設密碼'
    WHERE user_id = NEW.id AND revoked_at IS NULL;
END;

-- 存取紀錄：只能新增；保留兩年內不可刪除，超過兩年的由程式清除（core/access_log.py）
CREATE TABLE access_logs (
    id          INTEGER PRIMARY KEY,
    occurred_at TEXT NOT NULL,                              -- 由程式以台北時間寫入
    action      TEXT NOT NULL CHECK (action IN (
                    'login_success','login_failed','login_locked',
                    'logout','idle_logout',
                    'view_resume','download_attachment','export_pdf',
                    'archive','restore','permanent_delete','assign_job',
                    'account_create','account_update','account_disable',
                    'password_reset','unlock')),
    user_id     INTEGER REFERENCES users(id),               -- 登入失敗且帳號不存在時為 NULL
    target_type TEXT,                                       -- 例如 'resume'、'account'、'job'
    target_id   INTEGER,
    ip          TEXT                                        -- 來源 IP，供 IP 限制計算
);
CREATE INDEX idx_access_logs_ip   ON access_logs (ip, action, occurred_at);
CREATE INDEX idx_access_logs_user ON access_logs (user_id, occurred_at);

CREATE TRIGGER access_logs_no_update BEFORE UPDATE ON access_logs
BEGIN SELECT RAISE(ABORT, '存取紀錄不可修改'); END;

CREATE TRIGGER access_logs_no_delete BEFORE DELETE ON access_logs
WHEN OLD.occurred_at >= datetime('now', '+8 hours', '-2 years')
BEGIN SELECT RAISE(ABORT, '存取紀錄保存兩年內不可刪除'); END;

-- ============================================================
-- 職缺（P07）：部門（必填）、組別（可選）、招募負責人、用人主管
-- ============================================================
CREATE TABLE jobs (
    id                INTEGER PRIMARY KEY,
    title             TEXT NOT NULL UNIQUE CHECK (length(title) BETWEEN 1 AND 50),
    department_id     INTEGER NOT NULL REFERENCES departments(id),
    team_id           INTEGER REFERENCES teams(id),          -- 可選；須屬於 department_id
    recruiter_id      INTEGER NOT NULL REFERENCES users(id), -- 負責招募（招募專員）
    hiring_manager_id INTEGER NOT NULL REFERENCES users(id), -- 用人主管：轉寄的預設收件人
    is_open           INTEGER NOT NULL DEFAULT 1 CHECK (is_open IN (0,1)),
    created_at        TEXT NOT NULL DEFAULT (datetime('now','+8 hours'))
);

-- 負責招募必須是啟用中的招募專員
CREATE TRIGGER jobs_recruiter_role_ins BEFORE INSERT ON jobs
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.recruiter_id AND role = 'recruiter' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '負責招募必須是啟用中的招募專員'); END;

CREATE TRIGGER jobs_recruiter_role_upd BEFORE UPDATE OF recruiter_id ON jobs
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.recruiter_id AND role = 'recruiter' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '負責招募必須是啟用中的招募專員'); END;

-- 用人主管必須是啟用中的用人主管
CREATE TRIGGER jobs_hiring_manager_ins BEFORE INSERT ON jobs
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.hiring_manager_id AND role = 'manager' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '用人主管必須是啟用中的用人主管'); END;

CREATE TRIGGER jobs_hiring_manager_upd BEFORE UPDATE OF hiring_manager_id ON jobs
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.hiring_manager_id AND role = 'manager' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '用人主管必須是啟用中的用人主管'); END;

-- 職缺的部門必須啟用中
CREATE TRIGGER jobs_department_active_ins BEFORE INSERT ON jobs
WHEN NOT EXISTS (SELECT 1 FROM departments WHERE id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '部門不存在或已停用'); END;

CREATE TRIGGER jobs_department_active_upd BEFORE UPDATE OF department_id ON jobs
WHEN NOT EXISTS (SELECT 1 FROM departments WHERE id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '部門不存在或已停用'); END;

-- 職缺的組別必須屬於同一部門，且啟用中
CREATE TRIGGER jobs_team_matches_ins BEFORE INSERT ON jobs
WHEN NEW.team_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM teams WHERE id = NEW.team_id AND department_id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '組別不屬於所選部門或已停用'); END;

CREATE TRIGGER jobs_team_matches_upd BEFORE UPDATE OF team_id, department_id ON jobs
WHEN NEW.team_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM teams WHERE id = NEW.team_id AND department_id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '組別不屬於所選部門或已停用'); END;

-- 平台職缺名稱對照：同一組「來源＋原文」只能對到一個職缺；normalized_title 由程式產生（規則見 ARCHITECTURE.md 第 22.4 節）
CREATE TABLE job_aliases (
    id               INTEGER PRIMARY KEY,
    job_id           INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    source           TEXT NOT NULL CHECK (source IN ('A 人力銀行','B 人力銀行','C 打工平台','D 人才網','內推','自行投遞')),
    platform_title   TEXT NOT NULL CHECK (platform_title = trim(platform_title) AND platform_title <> ''),
    normalized_title TEXT NOT NULL,
    UNIQUE (source, platform_title)
);
CREATE INDEX idx_job_aliases_norm ON job_aliases (normalized_title);

-- ============================================================
-- 履歷（P03–P05）
-- job_id NULL = 待指派（找不到對應職缺，人資佇列處理）；解析欄位 NULL = 未解析
-- 負責招募與用人主管一律由 jobs 取得，更換後立即生效
-- ============================================================
CREATE TABLE resumes (
    id                 INTEGER PRIMARY KEY,
    job_id             INTEGER REFERENCES jobs(id),          -- NULL = 待指派
    suggested_job_id   INTEGER REFERENCES jobs(id),          -- 待指派時系統猜測的職缺（僅供人資參考）
    job_assigned_by    INTEGER REFERENCES users(id),         -- 人工指派者（NULL = 系統對應或尚未指派）
    job_assigned_at    TEXT,
    duplicate_of       INTEGER REFERENCES resumes(id) ON DELETE SET NULL,
    status             TEXT NOT NULL DEFAULT '待篩選'
                       CHECK (status IN ('待篩選','已轉寄主管','面試中','未錄取','已錄取')),
    -- 解析結果與標籤
    completeness       TEXT CHECK (completeness IN ('完整','部分')),   -- C 打工平台、D 人才網為「部分」
    parse_failed       INTEGER NOT NULL DEFAULT 0 CHECK (parse_failed IN (0,1)),
    needs_manual_fill  INTEGER NOT NULL DEFAULT 0 CHECK (needs_manual_fill IN (0,1)),  -- 自行投遞「待人工補填」
    is_read            INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0,1)),  -- 任一人開啟詳情即設為 1
    received_at        TEXT NOT NULL,                        -- 信件 Date 標頭（台北時間）
    -- 進件方式：兩欄皆 NULL = 自動收信
    imported_by        INTEGER REFERENCES users(id),
    imported_at        TEXT,
    -- 來源
    source             TEXT CHECK (source IN ('A 人力銀行','B 人力銀行','C 打工平台','D 人才網','內推','自行投遞')),
    platform_title     TEXT,                                 -- 原文（依來源保留，用於別名比對）
    applied_at         TEXT,
    platform_code      TEXT,
    referrer           TEXT,                                 -- 內推：姓名與部門；同事轉寄：轉寄人
    -- 基本資料（性別、年齡、出生日期、身高體重、婚姻、兵役一律不存）
    name               TEXT, english_name TEXT,
    email              TEXT CHECK (email IS NULL OR email = lower(email)),
    phone              TEXT CHECK (phone IS NULL OR (phone NOT GLOB '*[^0-9]*' AND substr(phone, 1, 1) = '0' AND length(phone) BETWEEN 9 AND 10)),  -- 只存數字，手機（09）或市話（0 開頭，9–10 碼）；國外號碼暫不支援
    residence          TEXT, nationality TEXT, employment_status TEXT,
    -- 求職條件
    work_type          TEXT CHECK (work_type IN ('全職','兼職','實習')),
    expected_salary    TEXT,                                 -- 原文
    salary_negotiable  INTEGER CHECK (salary_negotiable IN (0,1)),
    expected_salary_amount INTEGER CHECK (expected_salary_amount >= 0),   -- 月薪（元）
    available_date     TEXT, desired_location TEXT, available_shifts TEXT, contact_time TEXT,
    -- 學歷
    school             TEXT, major TEXT, degree TEXT, graduation_year INTEGER,
    other_education    TEXT,
    -- 經歷
    experience_range   TEXT,                                 -- 顯示用，如「3~4年」
    experience_min_years INTEGER CHECK (experience_min_years BETWEEN 0 AND 60),   -- 篩選用（只算正職）
    -- 能力
    certificates       TEXT, driving_license TEXT, links TEXT,
    -- 文字
    cover_letter       TEXT, autobiography TEXT,
    -- 封存（獨立旗標，不改 status；還原時狀態自然回到封存前）
    archived_at        TEXT,
    archive_reason     TEXT CHECK (archive_reason IN ('不符資格','已錄取','已婉拒','重複投遞','非應徵信','其他')),
    archived_by        INTEGER REFERENCES users(id),
    -- 最後一次修改此筆的使用者（NULL = 系統）；每次 UPDATE 都要一起 SET，觸發器據此寫入 status_history
    updated_by         INTEGER REFERENCES users(id),
    created_at         TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    CHECK ((archived_at IS NULL) = (archive_reason IS NULL)),
    CHECK ((archived_at IS NULL) = (archived_by IS NULL)),
    CHECK ((imported_by IS NULL) = (imported_at IS NULL)),
    CHECK ((job_assigned_by IS NULL) = (job_assigned_at IS NULL)),
    CHECK (parse_failed = 0 OR completeness IS NULL)
);
CREATE INDEX idx_resumes_list     ON resumes (archived_at, status, received_at);
CREATE INDEX idx_resumes_job      ON resumes (job_id);
CREATE INDEX idx_resumes_pending  ON resumes (received_at) WHERE job_id IS NULL;
CREATE INDEX idx_resumes_archived ON resumes (archived_at) WHERE archived_at IS NOT NULL;
CREATE INDEX idx_resumes_exp      ON resumes (experience_min_years);
CREATE INDEX idx_resumes_failed   ON resumes (parse_failed) WHERE parse_failed = 1;
-- 重複投遞比對：Email（已轉小寫）、手機、平台履歷代碼
CREATE INDEX idx_resumes_email    ON resumes (email);
CREATE INDEX idx_resumes_phone    ON resumes (phone);
CREATE INDEX idx_resumes_code     ON resumes (source, platform_code);

CREATE TABLE work_experiences (
    id           INTEGER PRIMARY KEY,
    resume_id    INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    company      TEXT, title TEXT,
    start_month  TEXT, end_month TEXT,                      -- YYYY-MM
    is_current   INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0,1)),
    industry     TEXT, company_size TEXT, description TEXT
);
CREATE INDEX idx_work_resume ON work_experiences (resume_id);

CREATE TABLE resume_skills (
    resume_id INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    skill     TEXT NOT NULL,
    PRIMARY KEY (resume_id, skill)
);
CREATE INDEX idx_skills_skill ON resume_skills (skill COLLATE NOCASE);

CREATE TABLE resume_languages (
    resume_id INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    language  TEXT NOT NULL,
    listening TEXT, speaking TEXT, reading TEXT, writing TEXT,
    PRIMARY KEY (resume_id, language)
);

-- ============================================================
-- 信件、附件、收信處理紀錄
-- ============================================================
-- 每封處理過的信都記一筆（含非應徵信），以 Message-ID 去重，並記錄重試
CREATE TABLE processed_messages (
    message_id   TEXT PRIMARY KEY,
    kind         TEXT NOT NULL CHECK (kind IN ('應徵','追問','非應徵信','處理失敗')),
    resume_id    INTEGER REFERENCES resumes(id) ON DELETE SET NULL,
    via          TEXT NOT NULL CHECK (via IN ('自動收信','匯入')),
    imported_by  INTEGER REFERENCES users(id),
    retry_count  INTEGER NOT NULL DEFAULT 0 CHECK (retry_count BETWEEN 0 AND 3),
    last_error   TEXT,
    processed_at TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    CHECK ((via = '匯入') = (imported_by IS NOT NULL))
);

-- 掛在履歷下的信件：原始應徵信 1 封，加上之後的 Re: 追問
CREATE TABLE emails (
    id          INTEGER PRIMARY KEY,
    resume_id   INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL DEFAULT '應徵' CHECK (kind IN ('應徵','追問')),
    message_id  TEXT UNIQUE,
    subject     TEXT,
    sender      TEXT NOT NULL,
    body_text   TEXT,
    body_html   TEXT,                                       -- 顯示前必須消毒，不載入外部資源
    raw_path    TEXT,                                       -- 原始 .eml 存放路徑（不可公開存取）
    received_at TEXT NOT NULL,                              -- 信件 Date 標頭（台北時間）
    ingested_at TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    is_read     INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0,1)),
    imported_by INTEGER REFERENCES users(id)
);
CREATE INDEX idx_emails_resume ON emails (resume_id, kind, ingested_at);

-- 新的追問信進來時，所屬履歷改回未讀
CREATE TRIGGER email_followup_unread AFTER INSERT ON emails
WHEN NEW.kind = '追問'
BEGIN UPDATE resumes SET is_read = 0 WHERE id = NEW.resume_id; END;

CREATE TABLE attachments (
    id        INTEGER PRIMARY KEY,
    email_id  INTEGER NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,                                -- 不可公開存取，經需登入的下載 API 讀取
    mime_type TEXT,
    file_size INTEGER CHECK (file_size <= 10485760),        -- 單檔上限 10 MB
    CHECK (lower(file_name) LIKE '%.pdf' OR lower(file_name) LIKE '%.docx')
);
CREATE INDEX idx_attachments_email ON attachments (email_id);

-- ============================================================
-- 備註、狀態紀錄、轉寄、欄位修改紀錄
-- ============================================================
CREATE TABLE notes (
    id         INTEGER PRIMARY KEY,
    resume_id  INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    author_id  INTEGER NOT NULL REFERENCES users(id),
    content    TEXT NOT NULL CHECK (length(trim(content)) BETWEEN 1 AND 500),
    created_at TEXT NOT NULL DEFAULT (datetime('now','+8 hours'))
);
CREATE INDEX idx_notes_resume ON notes (resume_id, created_at);

-- 履歷歷程：建立、狀態變更、封存、還原、指派職缺都寫在這裡，由觸發器產生
CREATE TABLE status_history (
    id          INTEGER PRIMARY KEY,
    resume_id   INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    event       TEXT NOT NULL CHECK (event IN ('建立','狀態變更','封存','還原','指派')),
    operator_id INTEGER REFERENCES users(id),               -- NULL = 系統
    old_status  TEXT,
    new_status  TEXT NOT NULL,
    note        TEXT,
    changed_at  TEXT NOT NULL DEFAULT (datetime('now','+8 hours'))
);
CREATE INDEX idx_history_resume ON status_history (resume_id, changed_at);

-- 轉寄：一位收件人一列；同一次送出的多位收件人共用 batch_id
CREATE TABLE forwards (
    id                 INTEGER PRIMARY KEY,
    batch_id           TEXT NOT NULL,
    resume_id          INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    sender_id          INTEGER NOT NULL REFERENCES users(id),
    recipient_id       INTEGER NOT NULL REFERENCES users(id),
    subject            TEXT NOT NULL,
    body               TEXT,
    include_attachment INTEGER NOT NULL DEFAULT 1 CHECK (include_attachment IN (0,1)),
    result             TEXT NOT NULL CHECK (result IN ('成功','失敗')),
    error_message      TEXT,
    sent_at            TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    CHECK (result = '成功' OR error_message IS NOT NULL)
);
CREATE INDEX idx_forwards_resume    ON forwards (resume_id, sent_at);
CREATE INDEX idx_forwards_recipient ON forwards (recipient_id, result);
CREATE INDEX idx_forwards_batch     ON forwards (batch_id);

-- 收件人必須是啟用中的用人主管（不開放手動輸入 Email）
CREATE TRIGGER forwards_recipient_role BEFORE INSERT ON forwards
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.recipient_id AND role = 'manager' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '收件人必須是啟用中的用人主管'); END;

-- 解析欄位修改紀錄（US-08，P1）
CREATE TABLE resume_field_edits (
    id         INTEGER PRIMARY KEY,
    resume_id  INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    field      TEXT NOT NULL,
    old_value  TEXT,
    new_value  TEXT,
    editor_id  INTEGER NOT NULL REFERENCES users(id),
    edited_at  TEXT NOT NULL DEFAULT (datetime('now','+8 hours'))
);
CREATE INDEX idx_field_edits_resume ON resume_field_edits (resume_id, edited_at);

-- ============================================================
-- 履歷狀態規則
-- ============================================================
-- 合法狀態轉換（已錄取、未錄取為結案）
CREATE TRIGGER resume_status_guard BEFORE UPDATE OF status ON resumes
WHEN OLD.status <> NEW.status AND NOT (
       (OLD.status = '待篩選'     AND NEW.status IN ('已轉寄主管','未錄取'))
    OR (OLD.status = '已轉寄主管' AND NEW.status IN ('面試中','未錄取'))
    OR (OLD.status = '面試中'     AND NEW.status IN ('已錄取','未錄取')))
BEGIN SELECT RAISE(ABORT, '不合法的狀態轉換'); END;

-- 已封存的履歷不可變更狀態（要先還原）
CREATE TRIGGER resume_archived_status_lock BEFORE UPDATE OF status ON resumes
WHEN OLD.status <> NEW.status AND OLD.archived_at IS NOT NULL AND NEW.archived_at IS NOT NULL
BEGIN SELECT RAISE(ABORT, '已封存的履歷不可變更狀態，請先還原'); END;

CREATE TRIGGER resume_created AFTER INSERT ON resumes
BEGIN
    INSERT INTO status_history (resume_id, event, operator_id, new_status)
    VALUES (NEW.id, '建立', NEW.imported_by, NEW.status);
END;

CREATE TRIGGER resume_status_changed AFTER UPDATE OF status ON resumes
WHEN OLD.status <> NEW.status
BEGIN
    INSERT INTO status_history (resume_id, event, operator_id, old_status, new_status)
    VALUES (NEW.id, '狀態變更', NEW.updated_by, OLD.status, NEW.status);
END;

CREATE TRIGGER resume_archived AFTER UPDATE OF archived_at ON resumes
WHEN OLD.archived_at IS NULL AND NEW.archived_at IS NOT NULL
BEGIN
    INSERT INTO status_history (resume_id, event, operator_id, old_status, new_status, note)
    VALUES (NEW.id, '封存', NEW.archived_by, NEW.status, NEW.status, NEW.archive_reason);
END;

CREATE TRIGGER resume_restored AFTER UPDATE OF archived_at ON resumes
WHEN OLD.archived_at IS NOT NULL AND NEW.archived_at IS NULL
BEGIN
    INSERT INTO status_history (resume_id, event, operator_id, old_status, new_status, note)
    VALUES (NEW.id, '還原', NEW.updated_by, NEW.status, NEW.status, OLD.archive_reason);
END;

-- 指派職缺（待指派 → 有職缺，或改派）寫入歷程
CREATE TRIGGER resume_job_assigned AFTER UPDATE OF job_id ON resumes
WHEN OLD.job_id IS NOT NEW.job_id
BEGIN
    INSERT INTO status_history (resume_id, event, operator_id, old_status, new_status, note)
    VALUES (NEW.id, '指派', NEW.job_assigned_by, NEW.status, NEW.status,
            '職缺 #' || COALESCE(CAST(NEW.job_id AS TEXT), '（待指派）'));
END;

-- ============================================================
-- 檢視表
-- ============================================================
-- 列表共用欄位（P03、P05）；job_title 為「待指派」時表示尚未對應職缺
CREATE VIEW v_resume_base AS
SELECT r.id, r.received_at, r.name, r.email, r.job_id,
       COALESCE(j.title, '待指派') AS job_title,
       j.department_id, j.team_id, j.hiring_manager_id,
       r.suggested_job_id, r.source,
       r.school, r.major, r.degree, r.experience_range, r.experience_min_years,
       r.status, j.recruiter_id, u.name AS recruiter,
       r.completeness, r.parse_failed, r.needs_manual_fill, r.is_read, r.duplicate_of,
       r.archived_at, r.archive_reason,
       (SELECT group_concat(s.skill, ' ') FROM resume_skills s WHERE s.resume_id = r.id) AS skills
FROM resumes r
LEFT JOIN jobs  j ON j.id = r.job_id
LEFT JOIN users u ON u.id = j.recruiter_id;

-- P03 履歷列表（未封存、已對應職缺；待指派另見 v_pending_assignment）
CREATE VIEW v_resume_list AS
SELECT * FROM v_resume_base WHERE archived_at IS NULL;

-- P05 已封存履歷（status 即封存前狀態）
CREATE VIEW v_archived_list AS
SELECT * FROM v_resume_base WHERE archived_at IS NOT NULL;

-- 待指派佇列（人資使用）：未封存、尚未對應職缺
CREATE VIEW v_pending_assignment AS
SELECT * FROM v_resume_base WHERE archived_at IS NULL AND job_id IS NULL;

-- 用人主管可見的履歷：只有成功轉寄給自己的
CREATE VIEW v_manager_resumes AS
SELECT DISTINCT recipient_id AS manager_id, resume_id
FROM forwards WHERE result = '成功';

-- 基準版本：之後的 migration 從 0004 開始
PRAGMA user_version = 3;
