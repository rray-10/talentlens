-- 0013：職缺欄位與職缺條件（ARCHITECTURE.md 第 22 節，改版後；條件以 Excel 匯入，見線框 P07）
--
-- jobs 新增欄位：來源為 104 職缺說明。既有資料為 NULL，新建立的職缺由 P07 匯入或表單必填。
-- job_condition_batches：每次 Excel 匯入的紀錄；有錯誤列時整批不匯入，因此只有成功的批次會寫入。
-- job_conditions：每列一條條件；修正條件時停用舊列（is_active = 0）而不刪除，保留判定歷史。

ALTER TABLE jobs ADD COLUMN employment_type TEXT CHECK (employment_type IN ('正職','兼職','實習'));
ALTER TABLE jobs ADD COLUMN headcount       INTEGER CHECK (headcount >= 1);
ALTER TABLE jobs ADD COLUMN opened_at       TEXT;                                   -- 開缺日（YYYY-MM-DD）
ALTER TABLE jobs ADD COLUMN work_location   TEXT;                                   -- 上班地點（區級）
ALTER TABLE jobs ADD COLUMN salary_min      INTEGER CHECK (salary_min >= 0);
ALTER TABLE jobs ADD COLUMN salary_max      INTEGER CHECK (salary_max >= 0);
ALTER TABLE jobs ADD COLUMN salary_unit     TEXT CHECK (salary_unit IN ('月','時'));

CREATE TABLE job_condition_batches (
    id          INTEGER PRIMARY KEY,
    file_name   TEXT NOT NULL,
    uploaded_by INTEGER NOT NULL REFERENCES users(id),
    uploaded_at TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    row_count   INTEGER NOT NULL CHECK (row_count >= 0)
);

CREATE TABLE job_conditions (
    id              INTEGER PRIMARY KEY,
    job_id          INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    type            TEXT NOT NULL CHECK (type IN ('必要','加分')),
    kind            TEXT NOT NULL CHECK (kind IN (
                        '學歷','技能關鍵字','語言','證照','工作年資','期望薪資','可配合排班','自由文字')),
    operator        TEXT CHECK (operator IN ('>=','<=','包含','等於','屬於','涵蓋')),   -- 自由文字為 NULL
    value           TEXT NOT NULL CHECK (length(trim(value)) > 0),
    unit            TEXT CHECK (unit IN ('月','年','元（月薪）')),
    raw_text        TEXT NOT NULL,                                                    -- Excel 原文（稽核與預覽用）
    import_batch_id INTEGER NOT NULL REFERENCES job_condition_batches(id),
    source_row      INTEGER NOT NULL CHECK (source_row >= 1),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
);
CREATE INDEX idx_job_conditions_job ON job_conditions (job_id, is_active);
