-- 0011：resumes 重建（ARCHITECTURE.md 第 9 節，改版後）
--
-- 改動重點：
--   - 移除 status（改為配對結果 match_result、流程階段 stage 兩欄）與 archived_*（改為結案 closed_*）。
--   - 移除 nationality（會議與 CLAUDE.md 規則 5：不建立、不顯示；本欄由我們建立，故移除）。
--   - 新增 origin（應徵／轉介）、referred_from_id。同人判定不存欄位，於匯入時以 Email 或手機查詢。
--   - work_type 改為 正職／兼職／實習；source 改為 104／111／小雞上工／其他（待確認）。
--   - 結案前保存 pre_close_match_result、pre_close_stage，還原時寫回。
--
-- 資料對應（既有資料為測試資料，對應規則如下，僅供參考）：
--   待篩選      → 配對結果 待確認，流程 無
--   已轉寄主管  → 配對結果 符合，流程 待聯繫
--   面試中      → 配對結果 符合，流程 已安排面試
--   已錄取      → 配對結果 符合，流程 錄取
--   未錄取      → 配對結果 符合，流程 非錄取
--   已封存      → 結案（結案時間沿用 archived_at），結案前保存上述兩欄；原因對應見下方 CASE
--
-- 注意：與 0010 相同，先移除依賴 resumes 的視圖與觸發器，改名後再重新建立。

-- ------------------------------------------------------------
-- 1. 移除依賴 resumes 的視圖與觸發器
-- ------------------------------------------------------------
DROP VIEW IF EXISTS v_resume_list;
DROP VIEW IF EXISTS v_archived_list;
DROP VIEW IF EXISTS v_pending_assignment;
DROP VIEW IF EXISTS v_resume_base;
DROP TRIGGER IF EXISTS email_followup_unread;

-- ------------------------------------------------------------
-- 2. 新的 resumes 表
-- ------------------------------------------------------------
CREATE TABLE resumes_new (
    id                 INTEGER PRIMARY KEY,
    -- 一筆 = 一個人 × 一個職缺（同一人同一職缺的多次投遞記在 resume_deliveries）
    job_id             INTEGER REFERENCES jobs(id),          -- NULL = 待指派
    suggested_job_id   INTEGER REFERENCES jobs(id),          -- 待指派時系統猜測的職缺（僅供人資參考）
    job_assigned_by    INTEGER REFERENCES users(id),
    job_assigned_at    TEXT,
    origin             TEXT NOT NULL DEFAULT '應徵' CHECK (origin IN ('應徵','轉介')),
    referred_from_id   INTEGER REFERENCES resumes(id),       -- origin = 轉介時，指向原履歷
    -- 配對結果與流程階段（分開的兩欄，見 ARCHITECTURE.md 第 9 節）
    match_result       TEXT NOT NULL DEFAULT '待確認'
                       CHECK (match_result IN ('符合','待確認','不符合')),
    stage              TEXT CHECK (stage IN ('待聯繫','已聯繫','已安排面試','錄取','非錄取')),
    -- 結案（獨立旗標，不是狀態）
    closed_at          TEXT,
    close_reason       TEXT CHECK (close_reason IN (
                           '已錄取','非錄取','未回覆','求職者婉拒','不符資格','非應徵信','已轉介','其他')),
    closed_by          INTEGER REFERENCES users(id),
    pre_close_match_result TEXT CHECK (pre_close_match_result IN ('符合','待確認','不符合')),
    pre_close_stage    TEXT CHECK (pre_close_stage IN ('待聯繫','已聯繫','已安排面試','錄取','非錄取')),
    -- 解析結果與標籤
    completeness       TEXT CHECK (completeness IN ('完整','部分')),
    parse_failed       INTEGER NOT NULL DEFAULT 0 CHECK (parse_failed IN (0,1)),
    needs_manual_fill  INTEGER NOT NULL DEFAULT 0 CHECK (needs_manual_fill IN (0,1)),
    is_read            INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0,1)),
    received_at        TEXT NOT NULL,                        -- 最早一封信的收信時間（台北時間）
    -- 進件方式：兩欄皆 NULL = 自動收信
    imported_by        INTEGER REFERENCES users(id),
    imported_at        TEXT,
    -- 來源：平台（104、111、小雞上工）與進件管道（內推、自行投遞）同一層級；同事轉寄取原平台，寄件同事記在 referrer
    source             TEXT CHECK (source IN ('104','111','小雞上工','內推','自行投遞','其他（待確認）')),
    platform_title     TEXT,
    applied_at         TEXT,                                 -- 最近一次投遞時間（投遞紀錄的 applied_at 為準）
    platform_code      TEXT,
    referrer           TEXT,
    -- 基本資料（性別、年齡、出生日期、身高體重、婚姻、兵役、國籍一律不存）
    name               TEXT, english_name TEXT,
    email              TEXT CHECK (email IS NULL OR email = lower(email)),
    phone              TEXT CHECK (phone IS NULL OR (phone NOT GLOB '*[^0-9]*' AND substr(phone, 1, 1) = '0' AND length(phone) BETWEEN 9 AND 10)),
    residence          TEXT, employment_status TEXT,
    -- 求職條件
    work_type          TEXT CHECK (work_type IN ('正職','兼職','實習')),
    expected_salary    TEXT,
    salary_negotiable  INTEGER CHECK (salary_negotiable IN (0,1)),
    expected_salary_amount INTEGER CHECK (expected_salary_amount >= 0),
    available_date     TEXT, desired_location TEXT, available_shifts TEXT, contact_time TEXT,
    -- 學歷
    school             TEXT, major TEXT, degree TEXT, graduation_year INTEGER,
    other_education    TEXT,
    -- 經歷（顯示用原文；年資依履歷所述呈現，不另行計算）
    experience_range   TEXT,
    experience_min_years INTEGER CHECK (experience_min_years BETWEEN 0 AND 60),
    -- 能力
    certificates       TEXT, driving_license TEXT, links TEXT,
    -- 文字
    cover_letter       TEXT, autobiography TEXT,
    updated_by         INTEGER REFERENCES users(id),
    created_at         TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    -- 規則
    CHECK (stage IS NULL OR match_result = '符合'),           -- 不符合或待確認的履歷不進入流程
    CHECK ((closed_at IS NULL) = (close_reason IS NULL)),
    CHECK (stage NOT IN ('錄取','非錄取') OR closed_at IS NOT NULL),   -- 錄取、非錄取一律結案
    CHECK ((closed_at IS NULL) = (pre_close_match_result IS NULL)),
    CHECK ((origin = '轉介') = (referred_from_id IS NOT NULL)),
    CHECK ((imported_by IS NULL) = (imported_at IS NULL)),
    CHECK ((job_assigned_by IS NULL) = (job_assigned_at IS NULL)),
    CHECK (parse_failed = 0 OR completeness IS NULL)
);

-- ------------------------------------------------------------
-- 3. 搬移既有資料（對應規則見檔頭）
-- ------------------------------------------------------------
WITH m0 AS (
    SELECT r.*,
           CASE WHEN r.status = '待篩選' THEN '待確認' ELSE '符合' END AS mr,
           CASE r.status
                WHEN '已轉寄主管' THEN '待聯繫'
                WHEN '面試中'     THEN '已安排面試'
                WHEN '已錄取'     THEN '錄取'
                WHEN '未錄取'     THEN '非錄取'
           END AS st
    FROM resumes r
), m AS (
    SELECT m0.*,
           -- 已封存：沿用封存時間；狀態為已錄取／未錄取但未封存：結案時間不可得，以收信時間近似（測試資料）
           CASE WHEN archived_at IS NOT NULL THEN archived_at
                WHEN status IN ('已錄取','未錄取') THEN received_at END AS cat,
           CASE WHEN archived_at IS NOT NULL THEN
                    CASE archive_reason
                         WHEN '不符資格' THEN '不符資格'
                         WHEN '已錄取'   THEN '已錄取'
                         WHEN '已婉拒'   THEN '求職者婉拒'
                         WHEN '非應徵信' THEN '非應徵信'
                         ELSE '其他'     -- 「重複投遞」已不是結案原因
                    END
                WHEN status = '已錄取' THEN '已錄取'
                WHEN status = '未錄取' THEN '非錄取'
           END AS cr
    FROM m0
)
INSERT INTO resumes_new (
    id, job_id, suggested_job_id, job_assigned_by, job_assigned_at,
    origin, referred_from_id,
    match_result, stage, closed_at, close_reason, closed_by, pre_close_match_result, pre_close_stage,
    completeness, parse_failed, needs_manual_fill, is_read, received_at, imported_by, imported_at,
    source, platform_title, applied_at, platform_code, referrer,
    name, english_name, email, phone, residence, employment_status,
    work_type, expected_salary, salary_negotiable, expected_salary_amount,
    available_date, desired_location, available_shifts, contact_time,
    school, major, degree, graduation_year, other_education,
    experience_range, experience_min_years, certificates, driving_license, links,
    cover_letter, autobiography, updated_by, created_at
)
SELECT
    id, job_id, suggested_job_id, job_assigned_by, job_assigned_at,
    '應徵', NULL,
    mr, st,
    cat,
    cr,
    archived_by,                                   -- 非封存者為 NULL（系統結案）
    CASE WHEN cat IS NULL THEN NULL ELSE mr END,
    -- 結案前的流程：錄取／非錄取是結案後的結果，還原時回到其前一個開放階段（近似為已安排面試）
    CASE WHEN cat IS NULL THEN NULL
         WHEN st IN ('錄取','非錄取') THEN '已安排面試'
         ELSE st END,
    completeness, parse_failed, needs_manual_fill, is_read, received_at, imported_by, imported_at,
    CASE WHEN source IS NULL THEN NULL
         WHEN source = 'A 人力銀行' THEN '104'
         WHEN source = 'B 人力銀行' THEN '111'
         WHEN source = 'C 打工平台' THEN '小雞上工'
         WHEN source = '內推' THEN '內推'
         WHEN source = '自行投遞' THEN '自行投遞'
         ELSE '其他（待確認）'     -- D 人才網
    END,
    platform_title, applied_at, platform_code, referrer,
    name, english_name, email, phone, residence, employment_status,
    CASE work_type WHEN '全職' THEN '正職' ELSE work_type END,
    expected_salary, salary_negotiable, expected_salary_amount,
    available_date, desired_location, available_shifts, contact_time,
    school, major, degree, graduation_year, other_education,
    experience_range, experience_min_years, certificates, driving_license, links,
    cover_letter, autobiography, updated_by, created_at
FROM m;

-- ------------------------------------------------------------
-- 4. 以新表取代舊表（外鍵檢查已由 db.py 在交易外關閉）
-- ------------------------------------------------------------
DROP TABLE resumes;
ALTER TABLE resumes_new RENAME TO resumes;

-- ------------------------------------------------------------
-- 5. 索引
-- ------------------------------------------------------------
CREATE INDEX idx_resumes_list     ON resumes (closed_at, match_result, received_at);
CREATE INDEX idx_resumes_job      ON resumes (job_id);
CREATE INDEX idx_resumes_pending  ON resumes (received_at) WHERE job_id IS NULL;
CREATE INDEX idx_resumes_closed   ON resumes (closed_at) WHERE closed_at IS NOT NULL;
CREATE INDEX idx_resumes_exp      ON resumes (experience_min_years);
CREATE INDEX idx_resumes_failed   ON resumes (parse_failed) WHERE parse_failed = 1;
CREATE INDEX idx_resumes_email    ON resumes (email);
CREATE INDEX idx_resumes_phone    ON resumes (phone);
CREATE INDEX idx_resumes_code     ON resumes (source, platform_code);
CREATE INDEX idx_resumes_referred ON resumes (referred_from_id) WHERE referred_from_id IS NOT NULL;

-- ------------------------------------------------------------
-- 6. 觸發器
-- ------------------------------------------------------------
-- 新的追問信進來時，所屬履歷改回未讀（與 0004 之前相同）
CREATE TRIGGER email_followup_unread AFTER INSERT ON emails
WHEN NEW.kind = '追問'
BEGIN UPDATE resumes SET is_read = 0 WHERE id = NEW.resume_id; END;

-- 建立履歷時寫入歷程（來源依是否為匯入）
CREATE TRIGGER resume_created AFTER INSERT ON resumes
BEGIN
    INSERT INTO status_history (resume_id, event, source, operator_id, new_value)
    VALUES (NEW.id, '建立', CASE WHEN NEW.imported_by IS NULL THEN '系統' ELSE '手動' END,
            NEW.imported_by, NEW.match_result);
END;

-- 指派職缺（待指派 → 有職缺，或改派）寫入歷程
CREATE TRIGGER resume_job_assigned AFTER UPDATE OF job_id ON resumes
WHEN OLD.job_id IS NOT NEW.job_id
BEGIN
    INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, note)
    VALUES (NEW.id, '指派', CASE WHEN NEW.job_assigned_by IS NULL THEN '系統' ELSE '手動' END,
            NEW.job_assigned_by, CAST(OLD.job_id AS TEXT), CAST(NEW.job_id AS TEXT),
            '職缺 #' || COALESCE(CAST(NEW.job_id AS TEXT), '（待指派）'));
END;

-- 結案後不可改流程或配對結果（要先還原）；還原時 closed_at 會同時改為 NULL，因此不擋
CREATE TRIGGER resume_closed_guard BEFORE UPDATE OF stage, match_result ON resumes
WHEN OLD.closed_at IS NOT NULL AND NEW.closed_at IS NOT NULL
 AND (OLD.stage IS NOT NEW.stage OR OLD.match_result IS NOT NEW.match_result)
BEGIN SELECT RAISE(ABORT, '已結案的履歷不可改流程，請先還原'); END;

-- 流程：待聯繫、已聯繫、已安排面試之間可任意往返（往回的備註由服務層檢查）；
-- 錄取、非錄取是結果，會同時結案（見 CHECK）。已結案時不可改流程，要先還原（還原時 closed_at 同時改為 NULL，因此放行）。
CREATE TRIGGER resume_stage_guard BEFORE UPDATE OF stage ON resumes
WHEN OLD.stage IS NOT NEW.stage
 AND NOT (OLD.closed_at IS NOT NULL AND NEW.closed_at IS NULL)
 AND NOT (
       (OLD.stage IS NULL AND NEW.stage = '待聯繫')
    OR (OLD.stage IN ('待聯繫','已聯繫','已安排面試')
        AND NEW.stage IN ('待聯繫','已聯繫','已安排面試','錄取','非錄取')))
BEGIN SELECT RAISE(ABORT, '不合法的流程變更'); END;

-- ------------------------------------------------------------
-- 7. 視圖
-- ------------------------------------------------------------
-- 列表共用欄位；job_title 為「待指派」時表示尚未對應職缺
CREATE VIEW v_resume_base AS
SELECT r.id, r.received_at, r.name, r.email, r.job_id,
       COALESCE(j.title, '待指派') AS job_title,
       j.department_id, j.team_id, j.hiring_manager_id,
       r.suggested_job_id, r.source, r.origin, r.referred_from_id,
       r.school, r.major, r.degree, r.experience_range, r.experience_min_years,
       r.match_result, r.stage, r.closed_at, r.close_reason,
       j.recruiter_id, u.name AS recruiter,
       r.completeness, r.parse_failed, r.needs_manual_fill, r.is_read,
       (SELECT group_concat(s.skill, ' ') FROM resume_skills s WHERE s.resume_id = r.id) AS skills
FROM resumes r
LEFT JOIN jobs  j ON j.id = r.job_id
LEFT JOIN users u ON u.id = j.recruiter_id;

-- P03 履歷列表的預設範圍：未結案（「包含已結案」時改用 v_resume_base）
CREATE VIEW v_resume_list AS
SELECT * FROM v_resume_base WHERE closed_at IS NULL;

-- 待指派佇列（人資使用）：未結案、尚未對應職缺
CREATE VIEW v_pending_assignment AS
SELECT * FROM v_resume_base WHERE closed_at IS NULL AND job_id IS NULL;
