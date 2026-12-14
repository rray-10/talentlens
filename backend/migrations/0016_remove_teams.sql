-- 0016：移除「組別」（teams）。線框的設定只有權限設定與職缺設定，組別功能與資料表一併移除。
--
-- 做法：users、jobs 以重建資料表的方式移除 team_id（SQLite 不能刪除被外鍵參照的欄位），
--       並在此之前移除所有引用 users／jobs／teams 的觸發器與視圖，之後重新建立。
--       db.py 會在交易外關閉外鍵檢查。access_logs 中既有的組別動作保留在 CHECK 內（既有紀錄不可修改）。

-- ------------------------------------------------------------
-- 1. 移除依賴的視圖與觸發器
-- ------------------------------------------------------------
DROP VIEW IF EXISTS v_resume_list;
DROP VIEW IF EXISTS v_pending_assignment;
DROP VIEW IF EXISTS v_resume_base;

DROP TRIGGER IF EXISTS users_department_active_ins;
DROP TRIGGER IF EXISTS users_department_active_upd;
DROP TRIGGER IF EXISTS users_team_matches_ins;
DROP TRIGGER IF EXISTS users_team_matches_upd;
DROP TRIGGER IF EXISTS users_no_delete;
DROP TRIGGER IF EXISTS users_keep_one_admin;
DROP TRIGGER IF EXISTS users_recruiter_has_jobs;
DROP TRIGGER IF EXISTS users_manager_has_jobs;
DROP TRIGGER IF EXISTS users_deactivated_revoke;
DROP TRIGGER IF EXISTS users_password_reset_revoke;
DROP TRIGGER IF EXISTS jobs_recruiter_role_ins;
DROP TRIGGER IF EXISTS jobs_recruiter_role_upd;
DROP TRIGGER IF EXISTS jobs_hiring_manager_ins;
DROP TRIGGER IF EXISTS jobs_hiring_manager_upd;
DROP TRIGGER IF EXISTS jobs_department_active_ins;
DROP TRIGGER IF EXISTS jobs_department_active_upd;
DROP TRIGGER IF EXISTS jobs_team_matches_ins;
DROP TRIGGER IF EXISTS jobs_team_matches_upd;
DROP TRIGGER IF EXISTS forwards_recipient_role;

-- ------------------------------------------------------------
-- 2. users（不含 team_id）
-- ------------------------------------------------------------
CREATE TABLE users_new (
    id                 INTEGER PRIMARY KEY,
    name               TEXT NOT NULL,
    email              TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (email = lower(trim(email))),
    password_hash      TEXT NOT NULL,                       -- bcrypt
    role               TEXT NOT NULL CHECK (role IN ('admin','recruiter','manager')),
    department_id      INTEGER REFERENCES departments(id),  -- 僅用人主管，必填
    is_active          INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    last_login_at      TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    failed_login_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    locked_until       TEXT,
    CHECK (role = 'manager' OR department_id IS NULL),
    CHECK (role <> 'manager' OR department_id IS NOT NULL)
);

INSERT INTO users_new (id, name, email, password_hash, role, department_id, is_active, last_login_at,
                       created_at, failed_login_count, locked_until)
SELECT id, name, email, password_hash, role, department_id, is_active, last_login_at,
       created_at, failed_login_count, locked_until
FROM users;

DROP TABLE users;
ALTER TABLE users_new RENAME TO users;

-- ------------------------------------------------------------
-- 3. jobs（不含 team_id；保留 0013 新增的職缺欄位）
-- ------------------------------------------------------------
CREATE TABLE jobs_new (
    id                INTEGER PRIMARY KEY,
    title             TEXT NOT NULL UNIQUE CHECK (length(title) BETWEEN 1 AND 50),
    department_id     INTEGER NOT NULL REFERENCES departments(id),
    recruiter_id      INTEGER NOT NULL REFERENCES users(id), -- 負責招募（招募專員）
    hiring_manager_id INTEGER NOT NULL REFERENCES users(id), -- 用人主管
    is_open           INTEGER NOT NULL DEFAULT 1 CHECK (is_open IN (0,1)),
    created_at        TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    employment_type   TEXT CHECK (employment_type IN ('正職','兼職','實習')),
    headcount         INTEGER CHECK (headcount >= 1),
    opened_at         TEXT,
    work_location     TEXT,
    salary_min        INTEGER CHECK (salary_min >= 0),
    salary_max        INTEGER CHECK (salary_max >= 0),
    salary_unit       TEXT CHECK (salary_unit IN ('月','時'))
);

INSERT INTO jobs_new (id, title, department_id, recruiter_id, hiring_manager_id, is_open, created_at,
                      employment_type, headcount, opened_at, work_location, salary_min, salary_max, salary_unit)
SELECT id, title, department_id, recruiter_id, hiring_manager_id, is_open, created_at,
       employment_type, headcount, opened_at, work_location, salary_min, salary_max, salary_unit
FROM jobs;

DROP TABLE jobs;
ALTER TABLE jobs_new RENAME TO jobs;

-- ------------------------------------------------------------
-- 4. 組別表
-- ------------------------------------------------------------
DROP TABLE IF EXISTS teams;

-- ------------------------------------------------------------
-- 5. 重新建立觸發器
-- ------------------------------------------------------------
CREATE TRIGGER users_department_active_ins BEFORE INSERT ON users
WHEN NEW.department_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM departments WHERE id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '部門不存在或已停用'); END;

CREATE TRIGGER users_department_active_upd BEFORE UPDATE OF department_id ON users
WHEN NEW.department_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM departments WHERE id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '部門不存在或已停用'); END;

-- 帳號不提供刪除，只能停用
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
BEGIN SELECT RAISE(ABORT, '此帳號仍負責職缺，請先到「職缺設定」更換負責人'); END;

-- 仍是職缺用人主管的主管不可停用或改角色
CREATE TRIGGER users_manager_has_jobs BEFORE UPDATE OF role, is_active ON users
WHEN OLD.role = 'manager'
 AND (NEW.role <> 'manager' OR NEW.is_active = 0)
 AND EXISTS (SELECT 1 FROM jobs WHERE hiring_manager_id = OLD.id)
BEGIN SELECT RAISE(ABORT, '此主管仍是職缺的用人主管，請先到「職缺設定」更換用人主管'); END;

-- 停用與重設密碼會撤銷該帳號所有 Session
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

CREATE TRIGGER jobs_recruiter_role_ins BEFORE INSERT ON jobs
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.recruiter_id AND role = 'recruiter' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '負責招募必須是啟用中的招募專員'); END;

CREATE TRIGGER jobs_recruiter_role_upd BEFORE UPDATE OF recruiter_id ON jobs
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.recruiter_id AND role = 'recruiter' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '負責招募必須是啟用中的招募專員'); END;

CREATE TRIGGER jobs_hiring_manager_ins BEFORE INSERT ON jobs
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.hiring_manager_id AND role = 'manager' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '用人主管必須是啟用中的用人主管'); END;

CREATE TRIGGER jobs_hiring_manager_upd BEFORE UPDATE OF hiring_manager_id ON jobs
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.hiring_manager_id AND role = 'manager' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '用人主管必須是啟用中的用人主管'); END;

CREATE TRIGGER jobs_department_active_ins BEFORE INSERT ON jobs
WHEN NOT EXISTS (SELECT 1 FROM departments WHERE id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '部門不存在或已停用'); END;

CREATE TRIGGER jobs_department_active_upd BEFORE UPDATE OF department_id ON jobs
WHEN NOT EXISTS (SELECT 1 FROM departments WHERE id = NEW.department_id AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '部門不存在或已停用'); END;

-- 轉寄收件人必須是啟用中的用人主管（forwards 表仍保留，寄出功能不在本版）
CREATE TRIGGER forwards_recipient_role BEFORE INSERT ON forwards
WHEN NOT EXISTS (SELECT 1 FROM users WHERE id = NEW.recipient_id AND role = 'manager' AND is_active = 1)
BEGIN SELECT RAISE(ABORT, '收件人必須是啟用中的用人主管'); END;

-- ------------------------------------------------------------
-- 6. 重新建立視圖（與 0011 相同，jobs 不再有 team_id）
-- ------------------------------------------------------------
CREATE VIEW v_resume_base AS
SELECT r.id, r.received_at, r.name, r.email, r.job_id,
       COALESCE(j.title, '待指派') AS job_title,
       j.department_id, j.hiring_manager_id,
       r.suggested_job_id, r.source, r.origin, r.referred_from_id,
       r.school, r.major, r.degree, r.experience_range, r.experience_min_years,
       r.match_result, r.stage, r.closed_at, r.close_reason,
       j.recruiter_id, u.name AS recruiter,
       r.completeness, r.parse_failed, r.needs_manual_fill, r.is_read,
       (SELECT group_concat(s.skill, ' ') FROM resume_skills s WHERE s.resume_id = r.id) AS skills
FROM resumes r
LEFT JOIN jobs  j ON j.id = r.job_id
LEFT JOIN users u ON u.id = j.recruiter_id;

CREATE VIEW v_resume_list AS
SELECT * FROM v_resume_base WHERE closed_at IS NULL;

CREATE VIEW v_pending_assignment AS
SELECT * FROM v_resume_base WHERE closed_at IS NULL AND job_id IS NULL;
