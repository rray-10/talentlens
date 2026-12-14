-- 0018：歷史比對（P04 僅人資可見）
--
-- 用途：依求職者的 Email 或手機（任一相符即同一人）撈出：
--   投遞過、面試過、任職過、黑名單。
-- 來源目前是外部或人工建立的紀錄，不來自本系統的履歷（履歷之間的同一人判定另見 importer）。
--
-- 注意：
--   - note 是內部備註（黑名單的原因等），API 不回傳，畫面只顯示「命中」或「無」。
--   - created_by 為 NULL 代表系統匯入或種子資料；種子清除只刪除這些列。
--   - 至少要有 email 或 phone 其中一個，否則無從比對。

CREATE TABLE candidate_history (
    id          INTEGER PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('投遞','面試','任職','黑名單')),
    email       TEXT CHECK (email IS NULL OR email = lower(email)),
    phone       TEXT CHECK (phone IS NULL OR (phone NOT GLOB '*[^0-9]*' AND length(phone) BETWEEN 9 AND 10)),
    name        TEXT,
    occurred_on TEXT,                 -- 投遞日、面試日、任職起日（YYYY-MM-DD）
    ended_on    TEXT,                 -- 任職迄日（YYYY-MM-DD）
    job_title   TEXT,                 -- 投遞、面試、任職的職稱（文字，不連到職缺）
    outcome     TEXT,                 -- 結果，例如 非錄取、離職
    note        TEXT,                 -- 內部備註，不回傳
    active      INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    CHECK (email IS NOT NULL OR phone IS NOT NULL)
);

CREATE INDEX idx_candidate_history_email ON candidate_history (email);
CREATE INDEX idx_candidate_history_phone ON candidate_history (phone);
